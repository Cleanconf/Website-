"""
Visual step: turns the Content generator's text drafts into real images/video.

- Carousel: renders one 1080x1350 JPEG per slide from drafts/<date>/slides.md,
  using the 5 approved illustration SVGs and the site's own brand colours/font.
- Reel: builds a 1080x1920 MP4 from drafts/<date>/reel-script.md, burning in
  the on-screen text over either an existing screen-recording clip or an
  approved static photo. No voiceover, no music, unless told otherwise.

Never calls any publishing API. Only ever writes into drafts/<date>/.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).parent.parent
FONT_PATH = Path(__file__).parent / "fonts" / "Outfit-Variable.ttf"
ILLUSTRATIONS_DIR = REPO / "docs" / "assets"
# Canonical source for all app-screenshot illustrations (confirmed by Lucy 04/11/2026).
SCREENS_DIR = REPO / "oso-screens-style-a-3x_5"
# "Old way" marketing illustrations (notebook, WhatsApp, texts, etc.) - approved by Lucy 04/11/2026.
MARKETING_DIR = REPO / "marketing images"
# Icon library (stock-style icons OK here for variety, confirmed by Lucy
# 18/11/2026) and founder photos. The bg-*.png / reel-bg-dark-01.png
# backgrounds in this folder are NOT approved (too busy for the Opt-Out Era
# rule) - don't pass those filenames into a slide spec.
LIBRARY_DIR = Path(__file__).parent / "library"

ILLUSTRATION_SEARCH_DIRS = [ILLUSTRATIONS_DIR, SCREENS_DIR, MARKETING_DIR, LIBRARY_DIR]

# Brand tokens, copied from docs/style.css :root - keep these two in sync by hand.
DARK_PURPLE = (16, 21, 133)
ORANGE = (254, 181, 85)
PINK = (202, 144, 175)
LIGHT_PURPLE = (160, 161, 206)
WHITE = (255, 255, 255)
LIGHT_GREY = (249, 249, 249)
OFF_WHITE = (241, 237, 237)
# Pale lilac caption-bubble fill (confirmed by Lucy 25/11/2026) - replaces the
# old rectangular navy box. Lighter than LIGHT_PURPLE so navy text reads
# clearly on it.
PALE_LILAC = (231, 227, 247)

SLIDE_W, SLIDE_H = 1080, 1350
REEL_W, REEL_H = 1080, 1920

# A phone mock-up in the illustrated style (see build_feature_reels.py) sits
# at PHONE_Y=244 on a 1080x1920 canvas - captions must stay above this.
PHONE_MOCKUP_TOP = 244
# Cover/first-beat headline safe band - clear of the top and bottom fifth, so
# the Instagram/Facebook grid's 3:4 centre crop of the 9:16 cover doesn't
# clip it (confirmed by Lucy 25/11/2026).
COVER_SAFE_TOP = REEL_H * 0.20
COVER_SAFE_BOTTOM = REEL_H * 0.80


def _visual_route() -> str:
    """'local' (Pillow + ffmpeg, the default) or 'canva'. Set VISUAL_ROUTE in automation/.env."""
    env = Path(__file__).parent / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.strip().startswith("VISUAL_ROUTE="):
                return line.split("=", 1)[1].strip().strip('"').strip("'").lower()
    return "local"


def _font(size: int, weight: int = 400) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONT_PATH), size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int):
    words = text.split()
    lines, current = [], ""
    for word in words:
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _rasterize_svg(svg_path: Path, max_px: int) -> Image.Image:
    """Rasterize an approved illustration SVG to a transparent-background PNG."""
    import cairosvg

    png_bytes = cairosvg.svg2png(url=str(svg_path), output_width=max_px)
    from io import BytesIO

    return Image.open(BytesIO(png_bytes)).convert("RGBA")


def _find_asset(filename: str) -> Path:
    for d in ILLUSTRATION_SEARCH_DIRS:
        candidate = d / filename
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        f"'{filename}' not found in any approved asset folder: "
        + ", ".join(str(d) for d in ILLUSTRATION_SEARCH_DIRS)
    )


def _load_illustration(filename: str, max_px: int) -> Image.Image:
    """Loads an approved asset by filename - a hand-drawn SVG illustration,
    a real app screenshot, or a "marketing images" graphic - searching all
    approved folders. SVGs are rasterized; everything else is opened directly."""
    path = _find_asset(filename)
    # Rasterize SVGs at a fixed high resolution, independent of max_px - the
    # content gets cropped out of its padded canvas below, then scaled down
    # to max_px, so rasterizing small first would lose quality.
    img = _rasterize_svg(path, 1600) if path.suffix.lower() == ".svg" else Image.open(path).convert("RGBA")
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    img.thumbnail((max_px, max_px * 3))
    return img


def _compose_row(filenames, cell_max_px: int, gap: int = 24, arc: bool = False) -> Image.Image:
    """Combines several approved images side by side into one row, each
    scaled to the same height, for a slide that needs more than one icon.
    With arc=True, they're arranged along a gentle crescent (ends higher,
    middle lower) instead of a straight line."""
    imgs = [_load_illustration(f, cell_max_px) for f in filenames]
    target_h = min(im.height for im in imgs)
    resized = []
    for im in imgs:
        ratio = target_h / im.height
        resized.append(im.resize((max(1, int(im.width * ratio)), target_h)))
    total_w = sum(im.width for im in resized) + gap * (len(resized) - 1)

    n = len(resized)
    amplitude = int(target_h * 0.3) if arc else 0
    offsets = []
    for i in range(n):
        if arc and n > 1:
            t = (i - (n - 1) / 2) / ((n - 1) / 2)  # -1 .. 1 across the row
            offsets.append(int(amplitude * (1 - t * t)))  # 0 at ends, amplitude at centre
        else:
            offsets.append(0)

    row = Image.new("RGBA", (total_w, target_h + amplitude), (0, 0, 0, 0))
    x = 0
    for im, offset in zip(resized, offsets):
        row.paste(im, (x, offset), im)
        x += im.width + gap
    return row


def render_carousel(date: str, slide_illustrations=None, default_illustration: str = "illustration-hero.svg"):
    """Reads drafts/<date>/slides.md (one slide per line starting with '- ')
    and writes drafts/<date>/slides/01.jpg, 02.jpg, ...

    slide_illustrations: optional list, one entry per slide, each either:
      - None (no illustration - CTA slides default to this anyway)
      - a filename string, e.g. "illustration-calendar.svg"
      - a dict {"file": "...", "overlay": "?"} to draw a large glyph over it
    If omitted, every non-CTA slide uses default_illustration with no overlay.
    """
    if _visual_route() == "canva":
        from canva_visual import render_carousel_canva

        return render_carousel_canva(date, slide_illustrations, default_illustration)

    draft_dir = REPO / "drafts" / date
    slides_md = draft_dir / "slides.md"
    if not slides_md.exists():
        raise SystemExit(f"No slides.md at {slides_md}")

    lines = [l.strip("- ").strip() for l in slides_md.read_text().splitlines() if l.strip().startswith("-")]
    if not lines:
        raise SystemExit("slides.md has no '- ' bulleted lines to render")

    out_dir = draft_dir / "slides"
    out_dir.mkdir(exist_ok=True)

    if slide_illustrations is None:
        slide_illustrations = [default_illustration] * (len(lines) - 1) + [None]

    for i, text in enumerate(lines, start=1):
        is_hook = i == 1
        is_cta = i == len(lines)

        bg = DARK_PURPLE if (is_hook or is_cta) else WHITE
        text_color = WHITE if (is_hook or is_cta) else DARK_PURPLE

        img = Image.new("RGB", (SLIDE_W, SLIDE_H), bg)
        draw = ImageDraw.Draw(img)

        font = _font(64, 600 if not is_hook else 700)
        max_w = SLIDE_W - 160
        wrapped = _wrap_text(draw, text, font, max_w)
        line_h = font.size + 16
        total_h = line_h * len(wrapped)
        footer_clearance = 120

        spec = slide_illustrations[i - 1] if i - 1 < len(slide_illustrations) else None
        if isinstance(spec, str):
            spec = {"file": spec}

        if spec:
            if "files" in spec:
                ill = _compose_row(spec["files"], cell_max_px=420, arc=spec.get("arc", False))
                ill.thumbnail((980, 620))
            else:
                ill = _load_illustration(spec["file"], max_px=720)
                ill.thumbnail((720, 500))

            # Notes App Chic (2026 design trend, see canva-trends-brief.md):
            # a slight tilt on illustrations/phone mockups, alternating left
            # and right slide to slide, rather than sitting dead straight.
            tilt_deg = 3 if i % 2 == 1 else -3
            ill = ill.rotate(tilt_deg, expand=True, resample=Image.BICUBIC)

            x = (SLIDE_W - ill.width) // 2
            img.paste(ill, (x, 60), ill)

            if spec.get("overlay"):
                overlay_font = _font(220, 700)
                glyph = spec["overlay"]
                gw = draw.textlength(glyph, font=overlay_font)
                gx = x + (ill.width - gw) / 2
                gy = 60 + (ill.height - 220) / 2 - 20
                draw.text((gx, gy), glyph, font=overlay_font, fill=ORANGE)

            region_top = 60 + ill.height + 60
            region_bottom = SLIDE_H - footer_clearance
            y = region_top + max(0, (region_bottom - region_top - total_h) // 2)
        else:
            y = (SLIDE_H - total_h) // 2

        for line in wrapped:
            w = draw.textlength(line, font=font)
            draw.text(((SLIDE_W - w) // 2, y), line, font=font, fill=text_color)
            y += line_h

        footer_font = _font(28, 500)
        draw.text((60, SLIDE_H - 70), f"{i}/{len(lines)}", font=footer_font, fill=text_color)

        out_path = out_dir / f"{i:02d}.jpg"
        img.convert("RGB").save(out_path, quality=90)
        print(f"wrote {out_path}")


BUBBLE_LINE_OVERLAP = 0.78  # consecutive pills start this fraction of a line_h apart


def _bubble_height(line_h: float, n_lines: int) -> float:
    """The real total height _organic_bubble() will occupy for n_lines of
    text at this line height - pills overlap by BUBBLE_LINE_OVERLAP, so
    this is noticeably shorter than a naive line_h * n_lines. Callers that
    need to reserve space or decide a font size before actually drawing
    the bubble (_render_caption_card, _render_photo_caption_frame) must use
    this, not line_h * n_lines + padding - using the wrong, larger figure
    was leaving a visible gap between the bubble and whatever sits below
    it, and shrinking the font more than the text actually needed
    (Lucy, 02/12/2026)."""
    return line_h + BUBBLE_LINE_OVERLAP * line_h * (n_lines - 1)


def _organic_bubble(draw: ImageDraw.ImageDraw, lines, font, line_h: float, center_x: float, top_y: float, fill, pad_x: float = 44):
    """A smooth speech-bubble that hugs each line of text individually
    (replaces the old single rounded-rectangle sized to the longest line,
    which Lucy flagged as wrong - 01/12/2026: the bubble should follow the
    actual text shape, not float around it with a lot of spare padding).
    No scalloped/bumpy edge (tried once, Lucy said smooth - 01/12/2026) -
    just one rounded-rect "pill" per line, each sized to that line's own
    width, with consecutive pills overlapping vertically so the union
    reads as one continuous smooth blob even when line widths differ.

    Returns (bbox, text_positions): bbox is the (x0, y0, x1, y1) the bubble
    actually occupies, and text_positions is a list of (x, y) top-left draw
    coordinates, one per line, already centred on center_x and vertically
    centred inside that line's own pill - callers should draw each line at
    its matching position rather than recomputing it independently, so the
    text never drifts from the shape drawn around it."""
    overlap_step = line_h * BUBBLE_LINE_OVERLAP
    boxes = []
    y = top_y
    for line in lines:
        w = draw.textlength(line, font=font)
        bw = w + pad_x * 2
        bx = center_x - bw / 2
        boxes.append((bx, y, bx + bw, y + line_h))
        y += overlap_step

    for (x0, y0, x1, y1) in boxes:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=(y1 - y0) / 2, fill=fill)

    bbox = (min(b[0] for b in boxes), boxes[0][1], max(b[2] for b in boxes), boxes[-1][3])
    text_positions = [
        (center_x - draw.textlength(line, font=font) / 2, boxes[i][1] + (line_h - font.size) / 2 - 4)
        for i, line in enumerate(lines)
    ]
    return bbox, text_positions


def _render_caption_card(text: str, out_path: Path, is_cover: bool = False):
    """Renders one beat's on-screen text as a transparent PNG the same size
    as the Reel, in the standard pale-lilac organic speech bubble (navy
    text) - overlaid onto the video with ffmpeg rather than using ffmpeg's
    own drawtext (this build of ffmpeg has no libfreetype, so drawtext isn't
    available - this also gives pixel-exact control over the Outfit font).

    is_cover=True is for the first beat only - that frame is also the Reel's
    cover/paused thumbnail, so the bubble is kept in the safe middle band,
    clear of the top/bottom fifth the grid's 3:4 crop would clip. Every
    other beat sits in the upper band, above the phone mock-up."""
    img = Image.new("RGBA", (REEL_W, REEL_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    max_w = REEL_W - 240

    font_size = 64
    while True:
        font = _font(font_size, 600)
        lines = _wrap_text(draw, text, font, max_w)
        line_h = font.size + 18
        box_h = _bubble_height(line_h, len(lines))
        if is_cover or box_h <= PHONE_MOCKUP_TOP - 20 or font_size <= 36:
            break
        font_size -= 4  # shrink rather than grow down into the phone mock-up

    if is_cover:
        box_y = min(
            max(COVER_SAFE_TOP, (REEL_H - box_h) / 2),
            COVER_SAFE_BOTTOM - box_h,
        )
    else:
        # Anchor to the phone mock-up's top, not the frame's top - the
        # bubble should sit close above the mock-up (Lucy, 02/12/2026: the
        # old "whichever is smaller" logic anchored near the top of the
        # frame instead once box_h was correctly a bit smaller, leaving a
        # large gap above the mock-up).
        box_y = max(20, PHONE_MOCKUP_TOP - 20 - box_h)

    _, text_positions = _organic_bubble(draw, lines, font, line_h, REEL_W / 2, box_y, PALE_LILAC + (235,))
    for (x, y), line in zip(text_positions, lines):
        draw.text((x, y), line, font=font, fill=DARK_PURPLE + (255,))

    img.save(out_path)


def _render_center_card(text: str, out_path: Path):
    """Text-only layout: big white text, centred on the frame, no box.
    Use over a plain brand-colour background."""
    img = Image.new("RGBA", (REEL_W, REEL_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = _font(88, 700)
    lines = _wrap_text(draw, text, font, REEL_W - 200)
    line_h = font.size + 24
    y = (REEL_H - line_h * len(lines)) / 2
    for line in lines:
        w = draw.textlength(line, font=font)
        draw.text(((REEL_W - w) / 2, y), line, font=font, fill=(255, 255, 255, 255))
        y += line_h
    img.save(out_path)


def _render_bubble_card(text: str, out_path: Path):
    """Message-exchange layout (new format, confirmed by Lucy 25/11/2026):
    simple, eye-catching chat bubbles stacked in the centre of a plain
    off-white background - replaces the old single label-plus-bubble
    design. 'text' holds one message per line (split on '\\n'); a single
    line still works as one bubble. Write original OSO wording for every
    message - never real message text reused verbatim. Bubbles are plain
    rounded shapes alternating white/pale-lilac fill, with no messaging
    app's branding (no WhatsApp green, no iMessage blue-and-grey, no logos).
    This paints its own full opaque background, so it doesn't need - and
    will fully cover - whatever source_media the Reel otherwise uses."""
    messages = [m.strip().strip('"').strip("\u201c\u201d") for m in text.split("\n") if m.strip()]
    if not messages:
        messages = [text.strip()]

    img = Image.new("RGB", (REEL_W, REEL_H), OFF_WHITE)
    draw = ImageDraw.Draw(img)
    font = _font(52, 500)
    pad_x, pad_y, gap = 48, 36, 40
    max_bubble_w = REEL_W - 280

    bubbles = []
    for msg in messages:
        lines = _wrap_text(draw, msg, font, max_bubble_w - pad_x * 2)
        line_h = font.size + 14
        bw = max(draw.textlength(l, font=font) for l in lines) + pad_x * 2
        bh = line_h * len(lines) + pad_y * 2
        bubbles.append((lines, line_h, bw, bh))

    total_h = sum(b[3] for b in bubbles) + gap * (len(bubbles) - 1)
    y = (REEL_H - total_h) / 2
    fills = [WHITE, PALE_LILAC]
    for i, (lines, line_h, bw, bh) in enumerate(bubbles):
        bx = (REEL_W - bw) / 2
        draw.rounded_rectangle(
            [bx, y, bx + bw, y + bh], radius=min(bw, bh) * 0.28, fill=fills[i % 2]
        )
        ty = y + pad_y
        for line in lines:
            lw = draw.textlength(line, font=font)
            draw.text(((REEL_W - lw) / 2, ty), line, font=font, fill=DARK_PURPLE)
            ty += line_h
        y += bh + gap

    img.save(out_path)


def make_solid_background(color=DARK_PURPLE, path: Path | None = None) -> Path:
    """A plain 1080x1920 brand-colour image, for text-only Reels."""
    path = path or (Path(__file__).parent / "_solid_bg.png")
    Image.new("RGB", (REEL_W, REEL_H), color).save(path)
    return path


def _render_photo_caption_frame(text: str, photo_path, out_path: Path):
    """Founder-intro layout: the caption in a lilac speech bubble near the
    top of the frame, with the photo contained (not cropped) in a box
    below it, on the plain navy background - wording up, photo down (Lucy,
    02/12/2026, swapped from the original photo-above/caption-below layout
    after the first cut of 01/12's Reel). For Reels built from a founder
    photo rather than an app screen recording (01/12, 06/12, 04/01). Paints
    its own opaque navy background, so it works as a per-beat overlay the
    same way every other renderer does, with no separate backdrop clip
    needed."""
    img = Image.new("RGBA", (REEL_W, REEL_H), DARK_PURPLE + (255,))
    draw = ImageDraw.Draw(img)

    max_w = REEL_W - 240
    font_size = 56
    max_bubble_h = REEL_H * 0.4
    while True:
        font = _font(font_size, 600)
        lines = _wrap_text(draw, text, font, max_w)
        line_h = font.size + 18
        bubble_h = _bubble_height(line_h, len(lines))
        if bubble_h <= max_bubble_h or font_size <= 36:
            break
        font_size -= 4

    bubble_y = 80
    bbox, text_positions = _organic_bubble(draw, lines, font, line_h, REEL_W / 2, bubble_y, PALE_LILAC + (235,))
    for (x, y), line in zip(text_positions, lines):
        draw.text((x, y), line, font=font, fill=DARK_PURPLE + (255,))
    bubble_bottom = bbox[3]

    photo = Image.open(photo_path).convert("RGB")
    box_x, box_y = 80, int(bubble_bottom + 40)
    box_w, box_h = REEL_W - 160, REEL_H - 80 - box_y
    scale = min(box_w / photo.width, box_h / photo.height)
    new_w, new_h = int(photo.width * scale), int(photo.height * scale)
    photo = photo.resize((new_w, new_h), Image.LANCZOS)
    px = box_x + (box_w - new_w) // 2
    py = box_y + (box_h - new_h) // 2
    mask = Image.new("L", (new_w, new_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, new_w, new_h], radius=40, fill=255)
    img.paste(photo, (px, py), mask)

    img.save(out_path)


def build_founder_reel(date: str, cover_text: str, photo_path, beats_after_cover):
    """A navy-background Reel with no clip and no screen recording at all -
    opens on plain text (the cover, same safe-band styling as every other
    Reel's hook), then from the next beat shows each beat's own caption in
    a bubble near the top with the founder photo contained below it.
    Built for 01/12, 06/12 and 04/01 - any future founder-intro post with
    this same "navy card, then caption-plus-photo" structure can reuse it.

    beats_after_cover: (start, end, text) tuples for every beat after the
    cover - the cover itself runs from 0 to beats_after_cover[0][0].
    """
    draft_dir = REPO / "drafts" / date
    out_path = draft_dir / "reel.mp4"
    cover_end = beats_after_cover[0][0]
    duration = beats_after_cover[-1][1]

    bg_path = make_solid_background(DARK_PURPLE, draft_dir / "_solid_bg.png")

    overlay_dir = draft_dir / "_tmp_overlays"
    overlay_dir.mkdir(exist_ok=True)
    cover_png = overlay_dir / "beat_00.png"
    _render_caption_card(cover_text, cover_png, is_cover=True)
    overlay_paths = [(0, cover_end, cover_png)]
    for i, (start, end, text) in enumerate(beats_after_cover, start=1):
        p = overlay_dir / f"beat_{i:02d}.png"
        _render_photo_caption_frame(text, photo_path, p)
        overlay_paths.append((start, end, p))

    inputs = ["-loop", "1", "-i", str(bg_path)]
    for _, _, p in overlay_paths:
        inputs += ["-loop", "1", "-i", str(p)]

    filters = [f"[0:v]scale={REEL_W}:{REEL_H},fps=25[bg]"]
    last_label = "bg"
    for idx, (start, end, _) in enumerate(overlay_paths):
        input_idx = idx + 1
        next_label = f"v{idx}"
        filters.append(f"[{last_label}][{input_idx}:v]overlay=enable='between(t,{start},{end})'[{next_label}]")
        last_label = next_label

    cmd = [
        "ffmpeg", "-y", *inputs,
        "-t", str(duration),
        "-filter_complex", ";".join(filters),
        "-map", f"[{last_label}]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)

    for p in overlay_dir.glob("*.png"):
        p.unlink()
    overlay_dir.rmdir()
    print(f"wrote {out_path}")


def render_story_from_slide(date: str, slide_path: Path | None = None) -> Path:
    """Stories are 1080x1920 (9:16) - a carousel slide is 1080x1350 (4:5), so
    it doesn't fill the canvas. Pads the hook slide onto a brand-colour
    1080x1920 canvas, centred, rather than cropping or stretching it."""
    draft_dir = REPO / "drafts" / date
    slide_path = slide_path or (draft_dir / "slides" / "01.jpg")
    slide = Image.open(slide_path).convert("RGB")
    # Crop off the carousel's own "1/7" page-count footer - meaningless
    # (and visually orphaned) on a Story, which isn't part of a carousel.
    slide = slide.crop((0, 0, slide.width, slide.height - 100))

    canvas = Image.new("RGB", (REEL_W, REEL_H), DARK_PURPLE)
    scale = REEL_W / slide.width
    resized = slide.resize((REEL_W, int(slide.height * scale)))
    y = (REEL_H - resized.height) // 2
    canvas.paste(resized, (0, y))

    out_path = draft_dir / "story.jpg"
    canvas.save(out_path, quality=90)
    print(f"wrote {out_path}")
    return out_path


TASK_DONE_REVEAL_CLIP = Path(__file__).parent / "library" / "task-done-reveal-1080x1920.mp4"


def build_reel(date: str, source_media: str, beats, layouts=None, clip=None, task_done_clip=None, cover_over_content=False):
    """
    beats: list of (start_seconds, end_seconds, text) tuples, matching
    reel-script.md's timing table.
    source_media: path to an existing clip (mp4) OR a static image (jpg/heic)
    to use as the backdrop. If it's an image, it's held for the full duration
    with a slow zoom (Ken Burns effect).
    task_done_clip: optional dict {"from": seconds} (and optionally "path",
    defaulting to TASK_DONE_REVEAL_CLIP / automation/library/manifest.json's
    task-done-reveal asset) - splices in the standard "task marked done"
    pulse-then-reveal animation at that point in the Reel, full quality,
    1080x1920, replacing whatever's behind it (the main clip or background)
    for its own duration. Only pass this for the specific beat that shows a
    task/job being marked done or paid - never as a default for every Reel.
    cover_over_content: the cover-beat positioning (`is_cover=True`, centred
    in the safe middle band) assumes a plain-colour or not-yet-revealed
    backdrop behind beat 0, same as a text-only Reel's hook frame. Pass True
    when source_media itself already shows the phone mock-up from frame 0
    (an existing clip used as the whole Reel's backdrop, for example) so
    beat 0 instead sits above the mock-up like every other beat, rather than
    overlapping it.
    """
    draft_dir = REPO / "drafts" / date
    draft_dir.mkdir(parents=True, exist_ok=True)
    out_path = draft_dir / "reel.mp4"
    duration = beats[-1][1]

    overlay_dir = draft_dir / "_tmp_overlays"
    overlay_dir.mkdir(exist_ok=True)
    overlay_paths = []
    renderers = {"top": _render_caption_card, "center": _render_center_card, "bubble": _render_bubble_card}
    for i, (start, end, text) in enumerate(beats):
        if not text.strip():
            continue  # no caption this beat - e.g. while a self-explanatory
            # animation like the task-done reveal is playing and there's no
            # safe space above it for a bubble that wouldn't overlap it
        p = overlay_dir / f"beat_{i:02d}.png"
        renderer = renderers[(layouts[i] if layouts else "top")]
        if renderer is _render_caption_card:
            renderer(text, p, is_cover=(i == 0 and not cover_over_content))
        else:
            renderer(text, p)
        overlay_paths.append((start, end, p))

    src = Path(source_media)
    is_image = src.suffix.lower() in {".jpg", ".jpeg", ".png", ".heic"}

    inputs = []
    if is_image:
        inputs += ["-loop", "1", "-i", str(src)]
        # Static - no zoom/pan. Fill the 1080x1920 frame, cropping any excess.
        bg_filter = (
            f"[0:v]scale={REEL_W}:{REEL_H}:force_original_aspect_ratio=increase,"
            f"crop={REEL_W}:{REEL_H},fps=25[bg]"
        )
    else:
        inputs += ["-i", str(src)]
        src_duration = float(
            subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", str(src)],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
        )
        # If the clip is shorter than the script needs, freeze its last frame
        # for the remainder rather than silently truncating the Reel (ffmpeg
        # would otherwise end the whole filtergraph when this input runs out).
        pad = f",tpad=stop_mode=clone:stop_duration={duration - src_duration:.3f}" if src_duration < duration else ""
        bg_filter = (
            f"[0:v]scale={REEL_W}:{REEL_H}:force_original_aspect_ratio=increase,"
            f"crop={REEL_W}:{REEL_H},fps=25{pad}[bg]"
        )

    first_overlay_input = 1
    clip_filters = []
    if clip:
        inputs += ["-ss", str(clip.get("skip", 0)), "-i", str(clip["path"])]
        first_overlay_input += 1
        t0 = clip["from"]
        clip_filters.append(
            f"[1:v]scale={REEL_W}:{REEL_H}:force_original_aspect_ratio=increase,"
            f"crop={REEL_W}:{REEL_H},fps=25,setpts=PTS-STARTPTS+{t0}/TB[clipv]"
        )

    task_done_input_idx = None
    if task_done_clip:
        task_done_path = Path(task_done_clip.get("path", TASK_DONE_REVEAL_CLIP))
        task_done_dur = float(
            subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", str(task_done_path)],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
        )
        task_done_input_idx = first_overlay_input
        inputs += ["-i", str(task_done_path)]
        first_overlay_input += 1
        t0 = task_done_clip["from"]
        clip_filters.append(
            f"[{task_done_input_idx}:v]scale={REEL_W}:{REEL_H}:force_original_aspect_ratio=increase,"
            f"crop={REEL_W}:{REEL_H},fps=25,setpts=PTS-STARTPTS+{t0}/TB[taskdonev]"
        )

    for _, _, p in overlay_paths:
        inputs += ["-loop", "1", "-i", str(p)]

    filters = [bg_filter] + clip_filters
    last_label = "bg"
    if clip:
        filters.append(f"[{last_label}][clipv]overlay=enable='gte(t,{clip['from']})'[withclip]")
        last_label = "withclip"
    if task_done_clip:
        t0 = task_done_clip["from"]
        t1 = t0 + task_done_dur
        filters.append(
            f"[{last_label}][taskdonev]overlay=enable='between(t,{t0},{t1})'[withtaskdone]"
        )
        last_label = "withtaskdone"
    for idx, (start, end, _) in enumerate(overlay_paths):
        input_idx = idx + first_overlay_input
        next_label = f"v{idx}"
        filters.append(
            f"[{last_label}][{input_idx}:v]overlay=enable='between(t,{start},{end})'[{next_label}]"
        )
        last_label = next_label

    cmd = [
        "ffmpeg", "-y", *inputs,
        "-t", str(duration),
        "-filter_complex", ";".join(filters),
        "-map", f"[{last_label}]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an",
        str(out_path),
    ]

    print("Running:", " ".join(cmd))
    subprocess.run(cmd, check=True)

    for p in overlay_dir.glob("*.png"):
        p.unlink()
    overlay_dir.rmdir()

    print(f"wrote {out_path}")


if __name__ == "__main__":
    print("Import this module and call render_carousel()/build_reel() - no CLI yet.")
