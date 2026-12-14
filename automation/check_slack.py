"""
Checks Slack for reactions (approvals) and thread replies (change requests)
on tracked draft messages, and archives+cleans up anything that's actually
been published.

Three things this does, each independent:
1. check_reactions() - a white_check_mark (checkmark) reaction on a tracked
   message flips that item's .status to "approved". Purely mechanical.
2. list_new_replies() - returns any new thread replies (excluding the bot's
   own) since the last check, for a Claude-run task to read and act on -
   this script only detects and surfaces them, it doesn't interpret them
   (that needs judgement, not a fixed rule).
3. archive_published_items() - for any tracked item whose .status is now
   "published", deletes its Slack message and copies the relevant files
   into "OSO published marketing content/<date>/<item>/", then stops
   tracking it. Never acts on anything not already published.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import publisher as p
import slack_review as sr

APPROVE_EMOJI = "white_check_mark"
ARCHIVE_DIR = p.REPO / "OSO published marketing content"


def check_reactions():
    tracking = sr._load_tracking()
    changed = False
    for date, items in tracking.items():
        for item, info in items.items():
            status = p.read_status(date, item)
            if status != "draft":
                continue  # already approved/published/failed/blocked - nothing to check
            result = sr._slack_call("reactions.get", {"channel": info["channel"], "timestamp": info["ts"]})
            emoji_names = [r["name"] for r in result.get("message", {}).get("reactions", [])]
            if APPROVE_EMOJI in emoji_names:
                p.write_status(date, item, "approved")
                p.log(date, f"[slack] {item} approved via Slack reaction")
                changed = True
    return changed


def list_new_replies():
    """Returns [(date, item, reply_text), ...] for replies since the last
    check, and advances the tracked last_reply_ts so they aren't returned
    again. Does NOT act on them - a Claude-run task reads the result."""
    tracking = sr._load_tracking()
    new_replies = []
    bot_user_id = sr._slack_call("auth.test", {})["user_id"]

    for date, items in tracking.items():
        for item, info in items.items():
            result = sr._slack_call("conversations.replies", {"channel": info["channel"], "ts": info["ts"]})
            messages = result.get("messages", [])[1:]  # [0] is the parent message itself
            last_seen = info.get("last_reply_ts")
            newest_ts = last_seen
            for msg in messages:
                if msg.get("user") == bot_user_id:
                    continue
                if last_seen and float(msg["ts"]) <= float(last_seen):
                    continue
                new_replies.append((date, item, msg.get("text", "")))
                if not newest_ts or float(msg["ts"]) > float(newest_ts):
                    newest_ts = msg["ts"]
            if newest_ts != last_seen:
                info["last_reply_ts"] = newest_ts

    sr._save_tracking(tracking)
    return new_replies


def archive_published_items():
    tracking = sr._load_tracking()
    any_archived = False
    for date in list(tracking.keys()):
        for item in list(tracking[date].keys()):
            status = p.read_status(date, item)
            if status != "published":
                continue
            info = tracking[date][item]
            _archive_one(date, item)
            try:
                sr._slack_call("chat.delete", {"channel": info["channel"], "ts": info["ts"]})
            except RuntimeError as e:
                p.log(date, f"[slack] couldn't delete message for {item} (may already be gone): {e}")
            del tracking[date][item]
            any_archived = True
            p.log(date, f"[slack] {item} archived to '{ARCHIVE_DIR.name}' and removed from Slack")
        if not tracking[date]:
            del tracking[date]
    if any_archived:
        sr._save_tracking(tracking)
    return any_archived


def _archive_one(date: str, item: str):
    draft_dir = p.DRAFTS / date
    dest = ARCHIVE_DIR / date / item
    dest.mkdir(parents=True, exist_ok=True)

    if item in ("reel", "caption"):
        for name in ("reel.mp4", "reel-script.md", "reel-caption.txt", "slides.md", "caption.txt",
                     "question-compare.jpg", "question-compare.md", "image.jpg"):
            f = draft_dir / name
            if f.exists():
                shutil.copy2(f, dest / name)
        slides_dir = draft_dir / "slides"
        if slides_dir.exists():
            shutil.copytree(slides_dir, dest / "slides", dirs_exist_ok=True)
        stock_dir = draft_dir / "stock"
        if stock_dir.exists():
            shutil.copytree(stock_dir, dest / "stock", dirs_exist_ok=True)
    elif item == "fb":
        f = draft_dir / "fb-caption.txt"
        if f.exists():
            shutil.copy2(f, dest / "fb-caption.txt")
    elif item in ("fb_status", "fb_image"):
        for name in ("fb-status.txt", "fb-image.jpg"):
            f = draft_dir / name
            if f.exists():
                shutil.copy2(f, dest / name)
    elif item in ("story", "fb_story"):
        for name in ("story.mp4", "story.jpg"):
            f = draft_dir / name
            if f.exists():
                shutil.copy2(f, dest / name)
    elif item == "article":
        f = draft_dir / "article.md"
        if f.exists():
            shutil.copy2(f, dest / "article.md")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--reactions", action="store_true")
    parser.add_argument("--replies", action="store_true")
    parser.add_argument("--archive", action="store_true")
    args = parser.parse_args()

    if args.reactions:
        changed = check_reactions()
        print("Approved something new." if changed else "No new approvals.")
    if args.replies:
        replies = list_new_replies()
        print(json.dumps(replies, indent=2))
    if args.archive:
        archived = archive_published_items()
        print("Archived something." if archived else "Nothing to archive.")
