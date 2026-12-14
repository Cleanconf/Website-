"""
Posts drafts to Slack for review, one message PER approvable item (not one
big message per day) - a reaction on a specific message can only mean one
thing if each message is exactly one item (Instagram post, Facebook post,
or article).

Uses the Bot Token (SLACK_BOT_TOKEN), not the Incoming Webhook - the bot
token is what lets us read reactions/replies back and delete messages
later, none of which a plain webhook can do.

Tracking: automation/slack_tracking.json maps date -> item -> Slack message
details, so the approval-checker (check_slack.py) knows which message
corresponds to which .status file.
"""

from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import datetime
import publisher as p
import plan_reader

STAGING_LABEL = "review"
TRACKING_PATH = Path(__file__).parent / "slack_tracking.json"
SLACK_API = "https://slack.com/api"


READ_METHODS = {"reactions.get", "conversations.replies", "auth.test", "conversations.list"}


def _slack_call(method: str, payload: dict) -> dict:
    token = p.ENV["SLACK_BOT_TOKEN"]
    headers = {"Authorization": f"Bearer {token}"}
    if method in READ_METHODS:
        # These methods are unreliable with a JSON POST body - use query
        # params instead, which works consistently across all methods.
        query = urllib.parse.urlencode(payload)
        url = f"{SLACK_API}/{method}" + (f"?{query}" if query else "")
        req = urllib.request.Request(url, headers=headers, method="GET")
    else:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"{SLACK_API}/{method}", data=data, headers=headers, method="POST")

    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read().decode())
    if not result.get("ok"):
        raise RuntimeError(f"Slack {method} failed: {result}")
    return result


def _load_tracking() -> dict:
    return json.loads(TRACKING_PATH.read_text()) if TRACKING_PATH.exists() else {}


def _save_tracking(tracking: dict):
    TRACKING_PATH.write_text(json.dumps(tracking, indent=2))


def _stage_batch(files: list[Path], date: str) -> dict:
    # Must use the dedicated `main` worktree, not REPO directly - REPO can be
    # checked out on any human feature branch (per CLAUDE.md, publishing
    # commits must always land on `main` regardless of what's checked out
    # for manual work).
    p._ensure_main_worktree()
    urls = {}
    for f in files:
        staged_rel = f"media-staging/{STAGING_LABEL}/{date}/{f.name}"
        dest = p.PUBLISH_REPO / staged_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(f.read_bytes())
        urls[str(f)] = f"https://raw.githubusercontent.com/{p.GITHUB_OWNER_REPO}/main/{staged_rel}"

    subprocess.run(["git", "add", f"media-staging/{STAGING_LABEL}/{date}"], check=True, cwd=p.PUBLISH_REPO)
    staged = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=p.PUBLISH_REPO).returncode != 0
    if staged:
        subprocess.run(["git", "commit", "-m", f"Stage media for Slack review: {date}"], check=True, cwd=p.PUBLISH_REPO)
        p._git_push()
    return urls


def _reel_thumbnail(reel_path: Path) -> Path:
    thumb = reel_path.parent / "_review_thumb.jpg"
    subprocess.run(["ffmpeg", "-y", "-ss", "1", "-i", str(reel_path), "-frames:v", "1", str(thumb)], check=True, capture_output=True)
    return thumb


REACTION_FOOTER = {"type": "context", "elements": [{"type": "mrkdwn", "text": "React ✅ to approve. Reply in this thread to request changes."}]}


def post_instagram_item(date: str, brief: dict) -> str | None:
    draft_dir = p.DRAFTS / date
    is_reel = (draft_dir / "reel.mp4").exists()
    has_slides = (draft_dir / "slides").exists() and any((draft_dir / "slides").glob("*.jpg"))
    is_question_compare = (draft_dir / "question-compare.jpg").exists()
    is_image = (draft_dir / "image.jpg").exists()
    if not is_reel and not has_slides and not is_question_compare and not is_image:
        return None

    if is_reel:
        files = [draft_dir / "reel.mp4", _reel_thumbnail(draft_dir / "reel.mp4")]
        caption_file = "reel-caption.txt"
        kind = "Reel"
    elif has_slides:
        files = sorted((draft_dir / "slides").glob("*.jpg"))
        caption_file = "caption.txt"
        kind = "Carousel"
    elif is_question_compare:
        files = [draft_dir / "question-compare.jpg"]
        caption_file = "caption.txt"
        kind = "Question/Compare"
    else:
        files = [draft_dir / "image.jpg"]
        caption_file = "caption.txt"
        kind = "Image"
    urls = _stage_batch(files, date)
    caption = (draft_dir / caption_file).read_text().strip()

    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"Day {brief.get('day_number', '?')} — Instagram {kind}"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*{date}* · {brief.get('pillar', '')}\n*Hook:* {brief.get('hook', '')}"}},
    ]
    if is_reel:
        thumb = draft_dir / "_review_thumb.jpg"
        blocks.append({"type": "image", "image_url": urls[str(thumb)], "alt_text": "Reel preview"})
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": f"<{urls[str(draft_dir / 'reel.mp4')]}|View full Reel>"}]})
    elif has_slides:
        for f in sorted((draft_dir / "slides").glob("*.jpg")):
            blocks.append({"type": "image", "image_url": urls[str(f)], "alt_text": f.stem})
    elif is_question_compare:
        blocks.append({"type": "image", "image_url": urls[str(draft_dir / "question-compare.jpg")], "alt_text": "Question/Compare post"})
    else:
        blocks.append({"type": "image", "image_url": urls[str(draft_dir / "image.jpg")], "alt_text": "Image post"})
    blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"*Caption:*\n>{caption}"}})
    blocks.append(REACTION_FOOTER)

    result = _slack_call("chat.postMessage", {"channel": p.ENV["SLACK_CHANNEL_ID"], "blocks": blocks, "text": f"Day {brief.get('day_number')} Instagram post"})
    return result["ts"]


def post_facebook_item(date: str, brief: dict) -> str | None:
    draft_dir = p.DRAFTS / date
    fb_caption_file = draft_dir / "fb-caption.txt"
    if not fb_caption_file.exists():
        return None
    is_reel = (draft_dir / "reel.mp4").exists()
    has_slides = (draft_dir / "slides").exists() and any((draft_dir / "slides").glob("*.jpg"))
    is_question_compare = (draft_dir / "question-compare.jpg").exists()
    is_image = (draft_dir / "image.jpg").exists()
    if not is_reel and not has_slides and not is_question_compare and not is_image:
        return None  # text-only draft, visual not built yet: nothing to review on Slack
    if is_reel:
        files = [draft_dir / "reel.mp4", draft_dir / "_review_thumb.jpg"]
    elif has_slides:
        files = sorted((draft_dir / "slides").glob("*.jpg"))
    elif is_question_compare:
        files = [draft_dir / "question-compare.jpg"]
    else:
        files = [draft_dir / "image.jpg"]
    urls = _stage_batch([f for f in files if f.exists()], date)

    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"Day {brief.get('day_number', '?')} — Facebook Page"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*{date}* · same creative as the Instagram post above"}},
    ]
    if is_reel and str(draft_dir / "_review_thumb.jpg") in urls:
        blocks.append({"type": "image", "image_url": urls[str(draft_dir / "_review_thumb.jpg")], "alt_text": "Reel preview"})
    elif has_slides:
        first_slide = sorted((draft_dir / "slides").glob("*.jpg"))[0]
        blocks.append({"type": "image", "image_url": urls[str(first_slide)], "alt_text": "First slide"})
    elif is_question_compare:
        blocks.append({"type": "image", "image_url": urls[str(draft_dir / "question-compare.jpg")], "alt_text": "Question/Compare post"})
    elif is_image:
        blocks.append({"type": "image", "image_url": urls[str(draft_dir / "image.jpg")], "alt_text": "Image post"})
    blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"*Caption:*\n>{fb_caption_file.read_text().strip()}"}})
    blocks.append(REACTION_FOOTER)

    result = _slack_call("chat.postMessage", {"channel": p.ENV["SLACK_CHANNEL_ID"], "blocks": blocks, "text": f"Day {brief.get('day_number')} Facebook post"})
    return result["ts"]


def post_story_item(date: str, brief: dict) -> str | None:
    """Instagram Story. No caption field in the API, so nothing to show
    beyond the asset itself."""
    draft_dir = p.DRAFTS / date
    is_video = (draft_dir / "story.mp4").exists()
    story_path = draft_dir / ("story.mp4" if is_video else "story.jpg")
    if not story_path.exists():
        return None

    files = [story_path, _reel_thumbnail(story_path)] if is_video else [story_path]
    urls = _stage_batch(files, date)

    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"Day {brief.get('day_number', '?')} — Instagram Story"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*{date}* · same creative as the main post, reposted to Stories"}},
    ]
    if is_video:
        thumb = draft_dir / "_review_thumb.jpg"
        blocks.append({"type": "image", "image_url": urls[str(thumb)], "alt_text": "Story preview"})
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": f"<{urls[str(story_path)]}|View full Story video>"}]})
    else:
        blocks.append({"type": "image", "image_url": urls[str(story_path)], "alt_text": "Story preview"})
    blocks.append(REACTION_FOOTER)

    result = _slack_call("chat.postMessage", {"channel": p.ENV["SLACK_CHANNEL_ID"], "blocks": blocks, "text": f"Day {brief.get('day_number')} Instagram Story"})
    return result["ts"]


def post_fb_story_item(date: str, brief: dict) -> str | None:
    """Facebook Page Story. Same asset as the Instagram Story, posted to a
    different platform via a different API, so tracked and approved
    separately."""
    draft_dir = p.DRAFTS / date
    is_video = (draft_dir / "story.mp4").exists()
    story_path = draft_dir / ("story.mp4" if is_video else "story.jpg")
    if not story_path.exists():
        return None

    files = [story_path, _reel_thumbnail(story_path)] if is_video else [story_path]
    urls = _stage_batch([f for f in files if f.exists()], date)

    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"Day {brief.get('day_number', '?')} — Facebook Story"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*{date}* · same creative as the Instagram Story above"}},
    ]
    if is_video and str(draft_dir / "_review_thumb.jpg") in urls:
        blocks.append({"type": "image", "image_url": urls[str(draft_dir / "_review_thumb.jpg")], "alt_text": "Story preview"})
    elif not is_video:
        blocks.append({"type": "image", "image_url": urls[str(story_path)], "alt_text": "Story preview"})
    blocks.append(REACTION_FOOTER)

    result = _slack_call("chat.postMessage", {"channel": p.ENV["SLACK_CHANNEL_ID"], "blocks": blocks, "text": f"Day {brief.get('day_number')} Facebook Story"})
    return result["ts"]


def post_article_item(date: str, brief: dict) -> str | None:
    draft_dir = p.DRAFTS / date
    article_md = draft_dir / "article.md"
    if not article_md.exists():
        return None
    title, meta_description, teaser, body_md = p._parse_article_md(article_md.read_text())
    word_count = len(body_md.split())

    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"Day {brief.get('day_number', '?')} — Article"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*{title}*\n{teaser}\n\n_{word_count} words_"}},
        {"type": "context", "elements": [{"type": "mrkdwn", "text": f"Full text: `drafts/{date}/article.md`"}]},
        REACTION_FOOTER,
    ]
    result = _slack_call("chat.postMessage", {"channel": p.ENV["SLACK_CHANNEL_ID"], "blocks": blocks, "text": f"Day {brief.get('day_number')} article: {title}"})
    return result["ts"]


def post_facebook_only_item(date: str, brief: dict) -> str | None:
    """Facebook-only post, no Instagram counterpart - either "Facebook
    image" (fb-image.jpg + fb-status.txt as its caption) or "Facebook
    status" (fb-status.txt alone, no image). Mutually exclusive per day;
    check the image first since its caption file is the same fb-status.txt
    a text-only post also uses."""
    draft_dir = p.DRAFTS / date
    fb_status_file = draft_dir / "fb-status.txt"
    if not fb_status_file.exists():
        return None
    is_image = (draft_dir / "fb-image.jpg").exists()

    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"Day {brief.get('day_number', '?')} — Facebook only ({'image' if is_image else 'status'})"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*{date}* · Facebook Page only, no Instagram post"}},
    ]
    if is_image:
        urls = _stage_batch([draft_dir / "fb-image.jpg"], date)
        blocks.append({"type": "image", "image_url": urls[str(draft_dir / "fb-image.jpg")], "alt_text": "Facebook image post"})
    blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"*Caption:*\n>{fb_status_file.read_text().strip()}"}})
    blocks.append(REACTION_FOOTER)

    result = _slack_call("chat.postMessage", {"channel": p.ENV["SLACK_CHANNEL_ID"], "blocks": blocks, "text": f"Day {brief.get('day_number')} Facebook-only post"})
    return result["ts"]


def post_day_for_review(date: str):
    draft_dir = p.DRAFTS / date
    brief_path = draft_dir / "brief.json"
    brief = json.loads(brief_path.read_text()) if brief_path.exists() else plan_reader.build_day_brief(datetime.date.fromisoformat(date))

    tracking = _load_tracking()
    day_tracking = tracking.setdefault(date, {})

    ig_ts = post_instagram_item(date, brief)
    ig_item_key = "reel" if (draft_dir / "reel.mp4").exists() else "caption"
    if ig_ts:
        day_tracking[ig_item_key] = {"ts": ig_ts, "channel": p.ENV["SLACK_CHANNEL_ID"], "last_reply_ts": None}

    fb_ts = post_facebook_item(date, brief)
    if fb_ts:
        day_tracking["fb"] = {"ts": fb_ts, "channel": p.ENV["SLACK_CHANNEL_ID"], "last_reply_ts": None}

    story_ts = post_story_item(date, brief)
    if story_ts:
        day_tracking["story"] = {"ts": story_ts, "channel": p.ENV["SLACK_CHANNEL_ID"], "last_reply_ts": None}

    fb_story_ts = post_fb_story_item(date, brief)
    if fb_story_ts:
        day_tracking["fb_story"] = {"ts": fb_story_ts, "channel": p.ENV["SLACK_CHANNEL_ID"], "last_reply_ts": None}

    article_ts = post_article_item(date, brief)
    if article_ts:
        day_tracking["article"] = {"ts": article_ts, "channel": p.ENV["SLACK_CHANNEL_ID"], "last_reply_ts": None}

    fb_only_ts = post_facebook_only_item(date, brief)
    if fb_only_ts:
        fb_only_key = "fb_image" if (draft_dir / "fb-image.jpg").exists() else "fb_status"
        day_tracking[fb_only_key] = {"ts": fb_only_ts, "channel": p.ENV["SLACK_CHANNEL_ID"], "last_reply_ts": None}

    _save_tracking(tracking)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--dates", nargs="+", required=True)
    args = parser.parse_args()
    for d in args.dates:
        post_day_for_review(d)
        print(f"Posted {d}")
