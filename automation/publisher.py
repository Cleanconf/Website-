"""
Publisher: the only piece of this system that talks to the outside world.

Hard rules (from Lucy's brief - do not relax these):
- Only ever acts on an item whose .status file says exactly "approved".
- If any step fails, log it, mark that item's status "failed", and STOP -
  never retry silently, never publish a partial result.
- Checks the Instagram publishing limit before posting.
- Every credential comes from automation/.env (gitignored) - never hardcoded.
- Dry-run mode (the default) makes no network call that changes anything -
  it only logs what it WOULD do.

Media hosting for Meta: Meta's Content Publishing API fetches media from a
public URL. Rather than pay for separate hosting, approved files are pushed
to a `media-staging/<date>/` folder at the REPO ROOT (not inside docs/, so
it's never part of the live site or its navigation) and served instantly via
raw.githubusercontent.com. Once Meta confirms it fetched the file, the
staging commit is reverted.
"""

from __future__ import annotations

import base64
import datetime
import json
import mimetypes
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).parent.parent
DRAFTS = REPO / "drafts"
LOGS = Path(__file__).parent / "logs"
GRAPH = "https://graph.facebook.com/v26.0"
GITHUB_OWNER_REPO = "Cleanconf/Website-"

# All publishing writes (media staging, articles) must land on `main` and
# nowhere else, regardless of which branch a human has checked out in REPO
# (this repo's workflow keeps that on a feature branch - see CLAUDE.md). A
# dedicated worktree keeps `main` checked out on the side so publish commits
# can never land on someone's in-progress branch.
PUBLISH_REPO = REPO / ".main-worktree"


def _load_env():
    env_path = Path(__file__).parent / ".env"
    env = {}
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
    return env


ENV = _load_env()


def log(date: str, message: str):
    LOGS.mkdir(exist_ok=True)
    line = f"{datetime.datetime.now().isoformat(timespec='seconds')}  {message}"
    with open(LOGS / f"{date}.log", "a") as f:
        f.write(line + "\n")
    print(line)


def read_status(date: str, item: str) -> str:
    p = DRAFTS / date / f"{item}.status"
    return p.read_text().strip() if p.exists() else "missing"


def write_status(date: str, item: str, value: str):
    (DRAFTS / date / f"{item}.status").write_text(value + "\n")


class PublishError(Exception):
    pass


def _http(method: str, url: str, token: str = None, json_body=None, headers=None) -> dict:
    headers = dict(headers or {})
    if token and "Authorization" not in headers:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if json_body is not None:
        data = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        raise PublishError(f"{method} {url} -> {e.code}: {body}")


# ---------------------------------------------------------------------------
# Token expiry warning (GitHub only - the Meta token never expires)
# ---------------------------------------------------------------------------

def check_github_token_expiry(warn_within_days: int = 30) -> str | None:
    """Returns a warning string if the GitHub token expires within
    `warn_within_days`, or None if there's nothing to warn about yet.
    Checked weekly (see the 'OSO daily content draft' scheduled task) -
    this token is the only credential in the system that isn't permanent."""
    expires_str = ENV.get("GITHUB_TOKEN_EXPIRES_ON")
    if not expires_str:
        return "GITHUB_TOKEN_EXPIRES_ON is missing from .env - can't check the GitHub token's expiry at all."

    expires = datetime.date.fromisoformat(expires_str)
    days_left = (expires - datetime.date.today()).days

    if days_left < 0:
        return (
            f"The GitHub token EXPIRED on {expires.strftime('%d/%m/%Y')} ({-days_left} days ago). "
            "Article publishing will fail until a new fine-grained token is generated - "
            "see automation/README.md's GitHub setup section."
        )
    if days_left <= warn_within_days:
        urgency = "URGENT: " if days_left <= 7 else ""
        return (
            f"{urgency}The GitHub token expires in {days_left} days ({expires.strftime('%d/%m/%Y')}). "
            "Generate a new fine-grained token (same steps as the original setup - "
            "Website- repo only, Contents: Read and write) and give it to Claude to "
            "store in automation/.env before it expires."
        )
    return None


# ---------------------------------------------------------------------------
# Instagram publishing limit
# ---------------------------------------------------------------------------

def check_instagram_publishing_limit():
    ig_id = ENV["META_IG_USER_ID"]
    token = ENV["META_IG_ACCESS_TOKEN"]
    result = _http("GET", f"{GRAPH}/{ig_id}/content_publishing_limit?fields=config,quota_usage&access_token={token}", token)
    data = result.get("data", [{}])[0]
    usage = data.get("quota_usage", 0)
    cap = data.get("config", {}).get("quota_total", 50)
    if usage >= cap:
        raise PublishError(f"Instagram publishing limit reached: {usage}/{cap} in the last 24h")
    return usage, cap


# ---------------------------------------------------------------------------
# Media staging (GitHub, outside /docs, instant via raw.githubusercontent.com)
# ---------------------------------------------------------------------------

def _git_authed(args: list[str], cwd: Path):
    token = ENV["GITHUB_TOKEN"]
    header = f"AUTHORIZATION: basic {base64.b64encode(f'x-access-token:{token}'.encode()).decode()}"
    result = subprocess.run(
        # http.postBuffer raised from git's small default - a binary file
        # (a Reel) push failed against the default with "RPC failed; HTTP
        # 400 ... unexpected disconnect" the first time this ran for real.
        ["git", "-c", f"http.extraheader={header}", "-c", "http.postBuffer=157286400", *args],
        cwd=cwd, capture_output=True, text=True,
    )
    if result.returncode != 0:
        # Never let subprocess.CalledProcessError's default str() reach a
        # log line or a .status file - it includes the full argv, and that
        # argv contains the auth header with the live token in it (found
        # 04/12/2026: a failed push wrote the token in cleartext into both
        # the day's log and story.status). Raise with only the plain git
        # args and git's own stderr - which also means the real failure
        # reason is visible for the first time, instead of being silently
        # inherited straight to the console and lost.
        stderr = result.stderr.strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {stderr or f'exit status {result.returncode}'}")


def _ensure_main_worktree():
    """Make sure PUBLISH_REPO exists and is reset to the tip of origin/main,
    so every publish starts from a clean, up-to-date `main` no matter what
    was left over from a previous run or what's checked out in REPO."""
    if not PUBLISH_REPO.exists():
        subprocess.run(["git", "worktree", "add", str(PUBLISH_REPO), "main"], check=True, cwd=REPO)
    _git_authed(["fetch", "origin", "main"], cwd=PUBLISH_REPO)
    subprocess.run(["git", "checkout", "-B", "main", "origin/main"], check=True, cwd=PUBLISH_REPO)


def stage_media(date: str, local_path: Path, dry_run: bool) -> str:
    staged_path = f"media-staging/{date}/{local_path.name}"
    raw_url = f"https://raw.githubusercontent.com/{GITHUB_OWNER_REPO}/main/{staged_path}"
    if dry_run:
        log(date, f"[dry run] would stage {local_path.name} to {staged_path} and use {raw_url}")
        return raw_url

    _ensure_main_worktree()
    dest = PUBLISH_REPO / staged_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(local_path.read_bytes())
    subprocess.run(["git", "add", staged_path], check=True, cwd=PUBLISH_REPO)
    # Idempotent: a retry after a push-only failure (file already committed
    # locally, just not pushed yet) must not fail on "nothing to commit".
    staged = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=PUBLISH_REPO).returncode != 0
    if staged:
        subprocess.run(["git", "commit", "-m", f"Stage media for publishing: {staged_path}"], check=True, cwd=PUBLISH_REPO)
    _git_push()
    # GitHub needs a moment to make a freshly pushed raw file available.
    time.sleep(5)
    return raw_url


def unstage_media(date: str, dry_run: bool):
    staged_dir = PUBLISH_REPO / "media-staging" / date
    if dry_run:
        log(date, f"[dry run] would remove {staged_dir} and push cleanup commit")
        return
    if staged_dir.exists():
        subprocess.run(["git", "rm", "-r", str(staged_dir.relative_to(PUBLISH_REPO))], check=True, cwd=PUBLISH_REPO)
        subprocess.run(["git", "commit", "-m", f"Remove staged media for {date} (published)"], check=True, cwd=PUBLISH_REPO)
        _git_push()


def _git_push():
    _git_authed(["push", "origin", "main"], cwd=PUBLISH_REPO)


# ---------------------------------------------------------------------------
# Instagram publish (carousel or Reel)
# ---------------------------------------------------------------------------

def _wait_for_container(container_id: str, token: str, date: str, timeout=180) -> None:
    waited = 0
    while waited < timeout:
        result = _http("GET", f"{GRAPH}/{container_id}?fields=status_code&access_token={token}", token)
        status = result.get("status_code")
        if status == "FINISHED":
            return
        if status == "ERROR":
            raise PublishError(f"Media container {container_id} failed processing")
        time.sleep(5)
        waited += 5
    raise PublishError(f"Media container {container_id} timed out after {timeout}s")


def publish_instagram(date: str, dry_run: bool):
    draft_dir = DRAFTS / date
    ig_id = ENV["META_IG_USER_ID"]
    token = ENV["META_IG_ACCESS_TOKEN"]

    usage, cap = check_instagram_publishing_limit()
    log(date, f"Instagram publishing limit: {usage}/{cap} used in last 24h - proceeding")

    is_reel = (draft_dir / "reel.mp4").exists()
    is_question_compare = (draft_dir / "question-compare.jpg").exists()
    is_image = (draft_dir / "image.jpg").exists()
    single_image_file = draft_dir / ("question-compare.jpg" if is_question_compare else "image.jpg")
    caption = (draft_dir / ("reel-caption.txt" if is_reel else "caption.txt")).read_text().strip()

    if is_reel:
        media_url = stage_media(date, draft_dir / "reel.mp4", dry_run)
        if dry_run:
            log(date, f"[dry run] would create IG REELS container with video_url={media_url}")
            log(date, "[dry run] would poll container until FINISHED, then publish")
            return
        container = _http("POST", f"{GRAPH}/{ig_id}/media", token, json_body={
            "media_type": "REELS", "video_url": media_url, "caption": caption, "access_token": token,
        })
        _wait_for_container(container["id"], token, date)
        _http("POST", f"{GRAPH}/{ig_id}/media_publish", token, json_body={
            "creation_id": container["id"], "access_token": token,
        })
        unstage_media(date, dry_run)
        log(date, "Published Instagram Reel")
    elif is_question_compare or is_image:
        # A single square image, not a carousel - one plain IMAGE container,
        # no is_carousel_item/media_type needed (that's the API's default).
        # Covers both Question/Compare and the plain cross-posted "Image"
        # format - same publish mechanics either way.
        media_url = stage_media(date, single_image_file, dry_run)
        if dry_run:
            log(date, f"[dry run] would create IG image container with image_url={media_url}, then publish")
            return
        container = _http("POST", f"{GRAPH}/{ig_id}/media", token, json_body={
            "image_url": media_url, "caption": caption, "access_token": token,
        })
        _wait_for_container(container["id"], token, date)
        _http("POST", f"{GRAPH}/{ig_id}/media_publish", token, json_body={
            "creation_id": container["id"], "access_token": token,
        })
        unstage_media(date, dry_run)
        log(date, f"Published Instagram {'Question/Compare' if is_question_compare else 'Image'} post")
    else:
        slide_files = sorted((draft_dir / "slides").glob("*.jpg"))
        if not slide_files:
            raise PublishError("No carousel slides found to publish")
        media_urls = [stage_media(date, f, dry_run) for f in slide_files]
        if dry_run:
            log(date, f"[dry run] would create {len(media_urls)} IG image containers, a carousel container, then publish")
            return
        child_ids = []
        for url in media_urls:
            child = _http("POST", f"{GRAPH}/{ig_id}/media", token, json_body={
                "image_url": url, "is_carousel_item": True, "access_token": token,
            })
            child_ids.append(child["id"])
        carousel = _http("POST", f"{GRAPH}/{ig_id}/media", token, json_body={
            "media_type": "CAROUSEL", "children": child_ids, "caption": caption, "access_token": token,
        })
        _wait_for_container(carousel["id"], token, date)
        _http("POST", f"{GRAPH}/{ig_id}/media_publish", token, json_body={
            "creation_id": carousel["id"], "access_token": token,
        })
        unstage_media(date, dry_run)
        log(date, "Published Instagram carousel")


# ---------------------------------------------------------------------------
# Facebook Page publish (same creative as Instagram, different caption)
# ---------------------------------------------------------------------------

def publish_facebook_page(date: str, dry_run: bool):
    draft_dir = DRAFTS / date
    page_id = ENV["META_PAGE_ID"]
    token = ENV["META_PAGE_ACCESS_TOKEN"]
    caption = (draft_dir / "fb-caption.txt").read_text().strip()

    is_reel = (draft_dir / "reel.mp4").exists()
    is_question_compare = (draft_dir / "question-compare.jpg").exists()
    is_image = (draft_dir / "image.jpg").exists()
    single_image_file = draft_dir / ("question-compare.jpg" if is_question_compare else "image.jpg")
    if is_reel:
        media_url = stage_media(date, draft_dir / "reel.mp4", dry_run)
        if dry_run:
            log(date, f"[dry run] would POST {page_id}/videos with file_url={media_url}")
            return
        _http("POST", f"{GRAPH}/{page_id}/videos", token, json_body={
            "file_url": media_url, "description": caption, "access_token": token,
        })
        unstage_media(date, dry_run)
        log(date, "Published to Facebook Page (video)")
    elif is_question_compare or is_image:
        # A single photo post, published directly - not the unpublished-
        # photos-then-feed-post combo the carousel needs for multiple images.
        # Covers both Question/Compare and the plain cross-posted "Image"
        # format - same publish mechanics either way.
        media_url = stage_media(date, single_image_file, dry_run)
        if dry_run:
            log(date, f"[dry run] would POST {page_id}/photos with url={media_url}, published=true")
            return
        _http("POST", f"{GRAPH}/{page_id}/photos", token, json_body={
            "url": media_url, "caption": caption, "published": True, "access_token": token,
        })
        unstage_media(date, dry_run)
        log(date, f"Published to Facebook Page ({'Question/Compare' if is_question_compare else 'Image'} photo)")
    else:
        slide_files = sorted((draft_dir / "slides").glob("*.jpg"))
        media_urls = [stage_media(date, f, dry_run) for f in slide_files]
        if dry_run:
            log(date, f"[dry run] would upload {len(media_urls)} unpublished photos, then one feed post with {caption!r}")
            return
        photo_ids = []
        for url in media_urls:
            photo = _http("POST", f"{GRAPH}/{page_id}/photos", token, json_body={
                "url": url, "published": False, "access_token": token,
            })
            photo_ids.append({"media_fbid": photo["id"]})
        _http("POST", f"{GRAPH}/{page_id}/feed", token, json_body={
            "message": caption, "attached_media": photo_ids, "access_token": token,
        })
        unstage_media(date, dry_run)
        log(date, "Published to Facebook Page (carousel)")


# ---------------------------------------------------------------------------
# Facebook-only posts ("Facebook status", "Facebook image") - no Instagram
# counterpart, so these never touch the IG API.
# ---------------------------------------------------------------------------

def publish_facebook_status(date: str, dry_run: bool):
    draft_dir = DRAFTS / date
    page_id = ENV["META_PAGE_ID"]
    token = ENV["META_PAGE_ACCESS_TOKEN"]
    message = (draft_dir / "fb-status.txt").read_text().strip()

    if dry_run:
        log(date, f"[dry run] would POST {page_id}/feed with message={message!r}, no media")
        return
    _http("POST", f"{GRAPH}/{page_id}/feed", token, json_body={
        "message": message, "access_token": token,
    })
    log(date, "Published to Facebook Page (status, no image)")


def publish_facebook_image(date: str, dry_run: bool):
    draft_dir = DRAFTS / date
    page_id = ENV["META_PAGE_ID"]
    token = ENV["META_PAGE_ACCESS_TOKEN"]
    caption = (draft_dir / "fb-status.txt").read_text().strip()

    media_url = stage_media(date, draft_dir / "fb-image.jpg", dry_run)
    if dry_run:
        log(date, f"[dry run] would POST {page_id}/photos with url={media_url}, published=true")
        return
    _http("POST", f"{GRAPH}/{page_id}/photos", token, json_body={
        "url": media_url, "caption": caption, "published": True, "access_token": token,
    })
    unstage_media(date, dry_run)
    log(date, "Published to Facebook Page (image, no Instagram counterpart)")


# ---------------------------------------------------------------------------
# Stories (Instagram + Facebook Page). Neither API takes a caption - a story
# is just the image/video itself, reusing the day's main asset (story.mp4
# for a Reel day, story.jpg - the hook slide padded to 9:16 - for a
# Carousel day). Tracked and approved separately from the feed post, same
# as "fb" is separate from "reel"/"caption".
# ---------------------------------------------------------------------------

def publish_instagram_story(date: str, dry_run: bool):
    draft_dir = DRAFTS / date
    ig_id = ENV["META_IG_USER_ID"]
    token = ENV["META_IG_ACCESS_TOKEN"]

    is_video = (draft_dir / "story.mp4").exists()
    story_path = draft_dir / ("story.mp4" if is_video else "story.jpg")
    media_url = stage_media(date, story_path, dry_run)
    if dry_run:
        log(date, f"[dry run] would create IG STORIES container with {'video_url' if is_video else 'image_url'}={media_url}")
        return

    body = {"media_type": "STORIES", "access_token": token}
    body["video_url" if is_video else "image_url"] = media_url
    container = _http("POST", f"{GRAPH}/{ig_id}/media", token, json_body=body)
    if is_video:
        _wait_for_container(container["id"], token, date)
    _http("POST", f"{GRAPH}/{ig_id}/media_publish", token, json_body={
        "creation_id": container["id"], "access_token": token,
    })
    unstage_media(date, dry_run)
    log(date, "Published Instagram Story")


def publish_facebook_story(date: str, dry_run: bool):
    """Facebook's Stories API is not a media_type variant like Instagram's -
    it's two separate endpoints. A photo story: upload as an unpublished
    photo, then POST its photo_id to /page_id/photo_stories. A video story:
    a 3-phase start/upload/finish sequence against /page_id/video_stories -
    NOT the same single-call flow as a normal Page video post. This is a
    new, unverified-in-production path (built from Meta's docs, not yet
    exercised against a real video story) - if it fails, it fails cleanly
    (status becomes "failed: <reason>", nothing else touched)."""
    draft_dir = DRAFTS / date
    page_id = ENV["META_PAGE_ID"]
    token = ENV["META_PAGE_ACCESS_TOKEN"]

    is_video = (draft_dir / "story.mp4").exists()
    story_path = draft_dir / ("story.mp4" if is_video else "story.jpg")
    media_url = stage_media(date, story_path, dry_run)

    if is_video:
        if dry_run:
            log(date, f"[dry run] would run the 3-phase video_stories upload for {media_url}")
            return
        start = _http("POST", f"{GRAPH}/{page_id}/video_stories", token, json_body={
            "upload_phase": "start", "access_token": token,
        })
        video_id, upload_url = start["video_id"], start["upload_url"]
        _http("POST", upload_url, token=None, headers={
            "Authorization": f"OAuth {token}", "file_url": media_url,
        })
        _http("POST", f"{GRAPH}/{page_id}/video_stories", token, json_body={
            "upload_phase": "finish", "video_id": video_id, "access_token": token,
        })
        unstage_media(date, dry_run)
        log(date, "Published Facebook Story (video)")
    else:
        if dry_run:
            log(date, f"[dry run] would upload {media_url} as an unpublished photo, then POST to photo_stories")
            return
        photo = _http("POST", f"{GRAPH}/{page_id}/photos", token, json_body={
            "url": media_url, "published": False, "access_token": token,
        })
        _http("POST", f"{GRAPH}/{page_id}/photo_stories", token, json_body={
            "photo_id": photo["id"], "access_token": token,
        })
        unstage_media(date, dry_run)
        log(date, "Published Facebook Story (photo)")


# ---------------------------------------------------------------------------
# Article publish (new page in docs/content-hub/, sitemap + index update, push)
# ---------------------------------------------------------------------------
#
# Expected article.md format (the oso-daily-content skill writes this):
#
#   # <Title>
#
#   Meta description: <one sentence, ~150-160 characters>
#   Teaser: <one sentence for the Tips & Guides index card>
#
#   <body in plain markdown - ## headings, paragraphs, - lists, > quotes,
#    [text](/path/) links. No H1 in the body - the title above is the H1.>

SITE_URL = "https://osoorganised.co.uk"
PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en-GB">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} | OSO Organised</title>
<meta name="description" content="{meta_description}">
<link rel="canonical" href="{canonical}">
<meta name="theme-color" content="#101585">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">

<meta property="og:type" content="article">
<meta property="og:site_name" content="OSO Organised">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{meta_description}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{site_url}/assets/social-card.svg">
<meta name="twitter:card" content="summary_large_image">
<meta property="article:published_time" content="{iso_date}">

<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;600;700&display=swap">
<link rel="stylesheet" href="/style.css">

<script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@graph": [
    {{
      "@type": "Organization",
      "@id": "{site_url}/#organisation",
      "name": "OSO Organised",
      "url": "{site_url}/",
      "logo": "{site_url}/assets/logo.svg"
    }},
    {{
      "@type": "BlogPosting",
      "headline": "{title}",
      "description": "{meta_description}",
      "image": "{site_url}/assets/social-card.svg",
      "datePublished": "{iso_date}",
      "dateModified": "{iso_date}",
      "author": {{ "@id": "{site_url}/#organisation" }},
      "publisher": {{ "@id": "{site_url}/#organisation" }},
      "mainEntityOfPage": "{canonical}",
      "inLanguage": "en-GB"
    }}
  ]
}}
</script>
</head>
<body>
<a class="skip-link" href="#main">Skip to content</a>

<header class="site-header">
  <div class="container site-header__inner">
    <a href="/" class="brand" aria-label="OSO Organised home">
      <img src="/assets/logo.svg" alt="OSO Organised" width="205" height="97">
    </a>
    <nav class="site-nav" aria-label="Main">
      <button class="nav-toggle" aria-expanded="false" aria-controls="nav-menu">Menu</button>
      <ul id="nav-menu" class="nav-menu">
        <li><a href="/">Home</a></li>
        <li><a href="/features/">Features</a></li>
        <li><a href="/pricing/">Pricing</a></li>
        <li><a href="/content-hub/" aria-current="page">Tips &amp; Guides</a></li>
        <li><a href="/about/">About &amp; Contact</a></li>
        <li><a href="[TRIAL SIGN-UP URL]" class="btn btn--accent nav-cta">Try OSO Free</a></li>
      </ul>
    </nav>
  </div>
</header>

<main id="main">
  <article class="section">
    <div class="container">
      <div class="article">
        <h1>{title}</h1>
        <p class="article__meta">Published {display_date} &middot; {read_time} min read &middot; by the OSO Organised team</p>

{body_html}
      </div>
    </div>
  </article>

  <section class="section section--callout" aria-labelledby="more-heading">
    <div class="container">
      <div class="section__head"><h2 id="more-heading">Read next</h2></div>
      <ul class="stack">
        <li><a class="card__link" href="/content-hub/">More tips and guides</a></li>
      </ul>
    </div>
  </section>
</main>

<section class="cta-banner" aria-labelledby="cta-heading">
  <div class="container">
    <h2 id="cta-heading">Take the hassle out with OSO</h2>
    <p>One simple app for your clients, bookings and payments.</p>
    <div class="btn-row" style="justify-content:center">
      <a href="[TRIAL SIGN-UP URL]" class="btn btn--accent">Start Your Free Trial</a>
    </div>
  </div>
</section>

<footer class="site-footer">
  <div class="container">
    <div class="site-footer__inner">
      <div>
        <img src="/assets/logo.svg" alt="OSO Organised" width="205" height="97">
        <p>One simple app for solo cleaners. Made by two working mums in the UK. 💜</p>
      </div>
      <nav aria-label="Product">
        <h2>Product</h2>
        <ul>
          <li><a href="/features/">Features overview</a></li>
          <li><a href="/features/manage-clients/">Manage clients</a></li>
          <li><a href="/features/fill-your-calendar/">Fill your calendar</a></li>
          <li><a href="/features/get-paid/">Get paid</a></li>
          <li><a href="/features/understand-your-business/">Understand your business</a></li>
          <li><a href="/features/hello-lina/">Hello Lina</a></li>
          <li><a href="/features/your-services/">Your services</a></li>
          <li><a href="/pricing/">Pricing</a></li>
        </ul>
      </nav>
      <nav aria-label="Company">
        <h2>Company</h2>
        <ul>
          <li><a href="/about/">About &amp; Contact</a></li>
          <li><a href="/content-hub/">Tips &amp; Guides</a></li>
          <li><a href="/privacy/">Privacy Policy</a></li>
          <li><a href="/terms/">Terms of Service</a></li>
          <li><a href="/dpa/">Data Processing Agreement</a></li>
        </ul>
      </nav>
      <div>
        <h2>Follow</h2>
        <ul>
          <li><a href="[INSTAGRAM URL]">Instagram</a></li>
          <li><a href="[FACEBOOK URL]">Facebook</a></li>
        </ul>
      </div>
    </div>
    <p class="copyright">&copy; 2026 OSO Organised. All rights reserved.</p>
  </div>
</footer>

<div class="cta-bar">
  <p>Take the hassle out with OSO</p>
  <a href="[TRIAL SIGN-UP URL]" class="btn btn--accent">Try OSO Free</a>
</div>

<script src="/script.js" defer></script>
</body>
</html>
"""


def _slugify(title: str) -> str:
    import re
    s = title.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def _parse_article_md(text: str):
    lines = text.splitlines()
    if not lines or not lines[0].startswith("# "):
        raise PublishError("article.md must start with a '# Title' line")
    title = lines[0][2:].strip()

    meta_description, teaser = None, None
    body_start = 1
    for i, line in enumerate(lines[1:], start=1):
        if line.strip().startswith("Meta description:"):
            meta_description = line.split(":", 1)[1].strip()
            body_start = i + 1
        elif line.strip().startswith("Teaser:"):
            teaser = line.split(":", 1)[1].strip()
            body_start = i + 1
        elif line.strip() and not line.strip().startswith(("Meta description:", "Teaser:")):
            break

    body_md = "\n".join(lines[body_start:]).strip()

    if not meta_description:
        meta_description = _derive_meta_description(body_md)
    if not teaser:
        teaser = meta_description

    return title, meta_description, teaser, body_md


def _derive_meta_description(body_md: str, max_len: int = 160) -> str:
    """No 'Meta description:' line was given - take the opening sentence(s)
    of the article body instead, stripped of markdown link syntax, cut to a
    clean length."""
    import re
    first_para = next((p for p in body_md.split("\n\n") if p.strip() and not p.strip().startswith("#")), "")
    plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", first_para).strip()
    plain = " ".join(plain.split())
    if len(plain) <= max_len:
        return plain
    cut = plain[:max_len].rsplit(" ", 1)[0]
    return cut.rstrip(".,;:") + "..."


def _build_body_html(body_md: str) -> str:
    import markdown as md
    html = md.markdown(body_md, extensions=["sane_lists"])
    # Indent to match the template's existing style and wrap blockquote
    # content consistently with the site's existing pages.
    indented = "\n".join(("        " + line if line.strip() else "") for line in html.splitlines())
    return indented


def publish_article(date: str, dry_run: bool):
    draft_dir = DRAFTS / date
    article_md = draft_dir / "article.md"
    if not article_md.exists():
        raise PublishError("No article.md found")

    title, meta_description, teaser, body_md = _parse_article_md(article_md.read_text())
    slug = _slugify(title)
    canonical = f"{SITE_URL}/content-hub/{slug}/"

    word_count = len(body_md.split())
    read_time = max(1, round(word_count / 200))
    display_date = datetime.date.today().strftime("%-d %B %Y")
    iso_date = datetime.date.today().isoformat()

    if dry_run:
        log(date, f"[dry run] would write docs/content-hub/{slug}/index.html ({word_count} words, ~{read_time} min read)")
        log(date, f"[dry run] would add a teaser card to docs/content-hub/index.html: '{title}' - {teaser!r}")
        log(date, "[dry run] would add an entry to docs/sitemap.xml")
        log(date, "[dry run] would commit and push to main (triggers a live GitHub Pages redeploy)")
        return

    _ensure_main_worktree()
    target_dir = PUBLISH_REPO / "docs" / "content-hub" / slug
    target_file = target_dir / "index.html"
    if target_file.exists():
        raise PublishError(f"{target_file} already exists - not overwriting")

    body_html = _build_body_html(body_md)
    page_html = PAGE_TEMPLATE.format(
        title=title, meta_description=meta_description, canonical=canonical,
        site_url=SITE_URL, iso_date=iso_date, display_date=display_date,
        read_time=read_time, body_html=body_html,
    )
    target_dir.mkdir(parents=True, exist_ok=True)
    target_file.write_text(page_html)

    _add_to_content_hub_index(title, teaser, slug, iso_date, display_date)
    _add_to_sitemap(canonical, iso_date)

    subprocess.run(["git", "add", "docs/content-hub", "docs/sitemap.xml"], check=True, cwd=PUBLISH_REPO)
    subprocess.run(["git", "commit", "-m", f"Add article: {title}"], check=True, cwd=PUBLISH_REPO)
    _git_push()
    log(date, f"Published article at {canonical}")


def _add_to_content_hub_index(title: str, teaser: str, slug: str, iso_date: str, display_date: str):
    index_path = PUBLISH_REPO / "docs" / "content-hub" / "index.html"
    html = index_path.read_text()

    card = (
        f'        <article>\n'
        f'          <a href="/content-hub/{slug}/">\n'
        f'            <h3>{title}</h3>\n'
        f'          </a>\n'
        f'          <time datetime="{iso_date}">{display_date}</time>\n'
        f'          <p>{teaser}</p>\n'
        f'          <a class="card__link" href="/content-hub/{slug}/">Read the guide</a>\n'
        f'        </article>\n'
    )
    marker = '      <div class="post-list">\n'
    if marker not in html:
        raise PublishError("Could not find the post-list container in content-hub/index.html")
    html = html.replace(marker, marker + card, 1)

    json_ld_entry = f'        {{ "@type": "Article", "headline": "{title}", "url": "{SITE_URL}/content-hub/{slug}/" }}'
    ld_marker = '"hasPart": [\n'
    if ld_marker not in html:
        raise PublishError("Could not find the hasPart JSON-LD list in content-hub/index.html")
    html = html.replace(ld_marker, ld_marker + json_ld_entry + ",\n", 1)

    index_path.write_text(html)


def _add_to_sitemap(canonical: str, iso_date: str):
    sitemap_path = PUBLISH_REPO / "docs" / "sitemap.xml"
    xml = sitemap_path.read_text()
    entry = (
        f"  <url>\n"
        f"    <loc>{canonical}</loc>\n"
        f"    <lastmod>{iso_date}</lastmod>\n"
        f"    <changefreq>monthly</changefreq>\n"
        f"    <priority>0.6</priority>\n"
        f"  </url>\n"
    )
    if "</urlset>" not in xml:
        raise PublishError("sitemap.xml is missing its closing </urlset> tag")
    xml = xml.replace("</urlset>", entry + "</urlset>")
    sitemap_path.write_text(xml)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def run(date: str, dry_run: bool = True):
    log(date, f"=== Publisher run for {date} (dry_run={dry_run}) ===")
    draft_dir = DRAFTS / date
    if not draft_dir.exists():
        log(date, "No drafts folder for this date - nothing to do")
        return

    jobs = [
        ("reel" if (draft_dir / "reel.status").exists() else "caption", "Instagram", publish_instagram),
        ("fb", "Facebook Page", publish_facebook_page),
        ("story", "Instagram Story", publish_instagram_story),
        ("fb_story", "Facebook Story", publish_facebook_story),
        ("article", "Article", publish_article),
    ]

    # Facebook-only posts ("Facebook image" / "Facebook status") have no
    # Instagram counterpart and are mutually exclusive per day - check the
    # image first, since its caption file is the same fb-status.txt a
    # text-only post also uses.
    if (draft_dir / "fb-image.jpg").exists():
        jobs.append(("fb_image", "Facebook image (no Instagram)", publish_facebook_image))
    elif (draft_dir / "fb-status.txt").exists():
        jobs.append(("fb_status", "Facebook status (no Instagram)", publish_facebook_status))

    for status_key, label, fn in jobs:
        status = read_status(date, status_key)
        if status != "approved":
            log(date, f"{label}: status is '{status}', not 'approved' - skipping")
            continue
        try:
            fn(date, dry_run)
            if not dry_run:
                write_status(date, status_key, "published")
        except Exception as e:
            log(date, f"{label}: FAILED - {e}")
            if not dry_run:
                write_status(date, status_key, f"failed: {e}")
            # Per Lucy's rule: stop on failure, don't retry, don't continue
            # to a partial result for THIS item - but other independent
            # items (e.g. the article) still get their own attempt.
            continue


def catch_up_stale_approved(today: datetime.date):
    """Safety net for every poll: find any drafts/<x>/ folder holding an
    'approved' item that the day-based check below will never revisit on
    its own - a folder dated before today (e.g. a Sunday catch-up day, or
    any date the plan's rest-day/out-of-range rule skips forever), or a
    one-off folder with a non-date name (e.g. a standalone campaign post).
    A future-dated folder is left alone so it still waits for its own
    scheduled day. Found because an approved carousel for 2026-11-15 (a
    Sunday, and before the new plan's START_DATE) sat approved for 5 days
    with no path that would ever publish it."""
    if not DRAFTS.exists():
        return
    for draft_dir in sorted(DRAFTS.iterdir()):
        if not draft_dir.is_dir():
            continue
        try:
            folder_date = datetime.date.fromisoformat(draft_dir.name)
            if folder_date >= today:
                continue  # today is handled below; future days wait their turn
        except ValueError:
            pass  # not a dated folder (e.g. a one-off campaign) - still eligible
        if any(f.read_text().strip() == "approved" for f in draft_dir.glob("*.status")):
            log(draft_dir.name, "[catch-up] approved item sitting outside the normal day-based check - publishing now")
            run(draft_dir.name, dry_run=False)


def auto_publish():
    """Called by the recurring scheduled task (every 15 min). Checks today's
    plan day against publish_schedule.json's time rotation - if that time
    has passed, runs the normal approval-gated publish for today. Safe to
    call repeatedly: run() only ever acts on items still 'approved', so
    once today's items are published/failed, later calls this same day
    just no-op."""
    import plan_reader

    today = datetime.date.today()
    date_str = today.isoformat()

    catch_up_stale_approved(today)

    day_n = plan_reader.day_number_for_date(today)
    if day_n is None:
        log(date_str, "[auto] No plan day today (Sunday, or before/after the plan) - nothing to check")
        return

    schedule = json.loads((Path(__file__).parent / "publish_schedule.json").read_text())
    rotation = schedule["rotation"]
    target_time_str = rotation[(day_n - 1) % len(rotation)]
    target_time = datetime.datetime.strptime(target_time_str, "%H:%M").time()
    now = datetime.datetime.now().time()

    if now < target_time:
        log(date_str, f"[auto] Day {day_n}'s target time is {target_time_str}, it's {now.strftime('%H:%M')} now - not yet")
        return

    log(date_str, f"[auto] Day {day_n}'s target time {target_time_str} has passed (now {now.strftime('%H:%M')}) - checking for approved items")
    run(date_str, dry_run=False)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", help="Date to run against (YYYY-MM-DD)")
    parser.add_argument("--live", action="store_true", help="Actually publish (default is dry-run)")
    parser.add_argument("--auto", action="store_true", help="Scheduled mode: check today's rotation time and publish approved items if it's passed")
    args = parser.parse_args()
    if args.auto:
        auto_publish()
    else:
        if not args.date:
            parser.error("--date is required unless --auto is used")
        run(args.date, dry_run=not args.live)
