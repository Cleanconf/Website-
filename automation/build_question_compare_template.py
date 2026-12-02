"""Reusable template for the new "question/compare" Instagram post type -
an engagement post that asks solo cleaners to react to a panel with one of
Facebook/Instagram's own four main reactions, built from a simple data
input (question, 1-4 options, one image + one reaction per option). Square
(1080x1080), matching the illustrated style already used by the feature
reels (lilac bg, navy frame, orange accent, organic speech bubble,
Baloo/Quicksand fonts) - see automation/build_contacts_illustrated.py for
the source of that style.

Three deliberate departures from the existing pipeline, all flagged to
Lucy when this template was built (26/11/2026 brief):

- Format is a literal 1x1 square, unlike the existing carousel slides
  (1080x1350, 4:5) - this is a new, distinct post type, not a carousel
  variant.
- Real colour emoji ARE drawn on-screen here, via macOS's own Apple Color
  Emoji font. The main Reels/carousel pipeline (visual_step.py) never puts
  emoji on screen because its body font (Outfit-Variable) can't render them
  - that rule doesn't apply to this template, which uses a different font
  specifically so the reaction key is visible on the image itself, as the
  brief asked for. Apple Color Emoji only renders at fixed bitmap sizes
  (20/32/40/48/64/96/160px, confirmed by testing, not arbitrary sizes) -
  render at the nearest supported size then resize the glyph, don't ask
  the font for an arbitrary size directly.
- Only Facebook/Instagram's own four reactions are offered as panel
  labels - Like, Love, Care, Haha (Lucy, 26/11/2026, after an earlier pass
  used arbitrary topic emoji like a sponge/broom). Each panel must use a
  different one of the four; this is not a free emoji picker. The badges
  are standard Unicode emoji chosen to read as the same four reactions
  (👍 ❤️ 🤗 😆), not Meta's own reaction artwork - reproducing Facebook's
  actual branded icon graphics inside OSO's own marketing image would be
  using another company's proprietary assets, the same reason the stock
  photo rules ban competitor branding/logos. Flagged rather than assumed
  acceptable to copy their icons pixel-for-pixel.

Data input shape (the only thing that changes per post):

    {
        "question": "Which job do you dread the most?",
        "options": [
            {"image": "/path/to/image.jpg", "reaction": "like"},
            ...  # 1 to 4 of these, reaction one of: like, love, care, haha,
            # each used at most once per post
        ],
    }

Call render_question_compare(data, out_path) to produce one square JPEG.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from build_contacts_illustrated import (  # noqa: E402
    NAVY, CARD_BG, PURPLE_BG, ORANGE, font as _sized_font,
)

REPO = Path(__file__).parent.parent
TEMPLATES_DIR = REPO / "Screen illustrations, reels, templates and captions" / "templates"
TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

CANVAS = 1080
PALE_LILAC = (231, 227, 247)
WORDMARK_GOLD = (240, 169, 46)  # sampled from the phone mock-ups' own "OSO" wordmark

BORDER_WIDTH = 24
BORDER_RADIUS = 48
BORDER_INSET = 20  # the stroked rect sits this far in from the canvas edge

LOGO_CY = 100

HEADLINE_BOX = (100, 150, CANVAS - 100, 300)
PANEL_AREA = (80, 330, CANVAS - 80, CANVAS - 70)
PANEL_GAP = 22

# The only four labels a panel can carry - Facebook/Instagram's own four
# main reactions, read via the closest standard Unicode emoji rather than
# Meta's own branded reaction artwork (Lucy, 26/11/2026). Keys are the
# only valid values for an option's "reaction" field.
REACTIONS = {
    "like": "\U0001F44D",   # thumbs up
    "love": "❤️",  # red heart
    "care": "\U0001F917",   # hugging face
    "haha": "\U0001F606",   # grinning squinting (laughing) face
}

EMOJI_FONT_PATH = "/System/Library/Fonts/Apple Color Emoji.ttc"
_EMOJI_NATIVE_SIZES = [20, 32, 40, 48, 64, 96, 160]
_emoji_cache: dict[int, Image.Image] = {}


def _emoji_glyph(emoji: str, target_px: int) -> Image.Image:
    """Renders one emoji as its own small RGBA image at (as close as
    possible to) target_px, since Apple Color Emoji only has bitmap
    strikes at fixed sizes - we render at the nearest supported size and
    resize the result, rather than asking the font for an arbitrary one."""
    native = min(_EMOJI_NATIVE_SIZES, key=lambda s: abs(s - target_px))
    key = (emoji, native)
    cached = _emoji_cache.get(key)
    if cached is not None:
        return cached
    f = ImageFont.truetype(EMOJI_FONT_PATH, native)
    pad = native // 4
    im = Image.new("RGBA", (native + pad * 2, native + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((im.width // 2, im.height // 2), emoji, font=f, embedded_color=True, anchor="mm")
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    if target_px != native:
        scale = target_px / max(im.width, im.height)
        im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
    _emoji_cache[key] = im
    return im


def _rrect(d: ImageDraw.ImageDraw, box, fill=None, outline=None, width=1, radius=28):
    d.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


BUBBLE_LINE_OVERLAP = 0.78  # consecutive pills start this fraction of a line_h apart - matches visual_step.py


def _organic_bubble(d: ImageDraw.ImageDraw, lines, font, line_h: float, center_x: float, top_y: float, fill, pad_x: float = 44):
    """Same technique as visual_step.py's caption bubble (kept as its own
    copy here since this template has no shared import with that module):
    a smooth bubble that hugs each line of text individually - one
    rounded-rect pill per line, sized to that line's own width, with
    consecutive pills overlapping vertically so the union reads as one
    continuous smooth blob - rather than one rectangle stretched to fill a
    fixed header area regardless of how long the question is (Lucy flagged
    the old loose-rectangle version as wrong, 01/12/2026 - the bubble
    should follow the actual text shape - and a scalloped/bumpy edge was
    tried and rejected too, same day: smooth only).

    Returns (bbox, text_positions) the same way visual_step.py's version
    does - text_positions is a list of (x, y) top-left draw coordinates,
    one per line, already centred on center_x."""
    overlap_step = line_h * BUBBLE_LINE_OVERLAP
    boxes = []
    y = top_y
    for line in lines:
        w = d.textlength(line, font=font)
        bw = w + pad_x * 2
        bx = center_x - bw / 2
        boxes.append((bx, y, bx + bw, y + line_h))
        y += overlap_step

    for (x0, y0, x1, y1) in boxes:
        _rrect(d, [x0, y0, x1, y1], fill=fill, radius=(y1 - y0) / 2)

    bbox = (min(b[0] for b in boxes), boxes[0][1], max(b[2] for b in boxes), boxes[-1][3])
    text_positions = [
        (center_x - d.textlength(line, font=font) / 2, boxes[i][1] + (line_h - font.size) / 2 - 4)
        for i, line in enumerate(lines)
    ]
    return bbox, text_positions


def _bubble_height(line_h: float, n_lines: int) -> float:
    """Same formula as visual_step.py's helper of the same name (no shared
    import between the two modules) - the real height _organic_bubble()
    occupies for n_lines, given its pills overlap by BUBBLE_LINE_OVERLAP
    rather than stacking at the full line_h. Using a naive line_h * n_lines
    here overestimates the height, which both shrinks the question font
    more than it needs to and mis-centres the bubble vertically."""
    return line_h + BUBBLE_LINE_OVERLAP * line_h * (n_lines - 1)


def _fit_question_font(draw, text, box, start_size=46, min_size=28):
    w = box[2] - box[0] - 80
    size = start_size
    while size > min_size:
        f = _sized_font(_BALOO, size)
        lines = _wrap(draw, text, f, w)
        line_h = size * 1.25
        if _bubble_height(line_h, len(lines)) <= (box[3] - box[1]) - 50:
            return f, lines
        size -= 2
    f = _sized_font(_BALOO, min_size)
    return f, _wrap(draw, text, f, w)


def _wrap(draw, text, f, max_w):
    words = text.split()
    lines, current = [], ""
    for word in words:
        trial = (current + " " + word).strip()
        if draw.textlength(trial, font=f) <= max_w:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


from build_contacts_illustrated import BALOO as _BALOO  # noqa: E402


def _panel_boxes(n: int, area):
    x0, y0, x1, y1 = area
    w, h = x1 - x0, y1 - y0
    if n == 1:
        return [(x0, y0, x1, y1)]
    if n == 2:
        pw = (w - PANEL_GAP) / 2
        return [(x0, y0, x0 + pw, y1), (x0 + pw + PANEL_GAP, y0, x1, y1)]
    if n == 3:
        pw = (w - 2 * PANEL_GAP) / 3
        return [
            (x0, y0, x0 + pw, y1),
            (x0 + pw + PANEL_GAP, y0, x0 + 2 * pw + PANEL_GAP, y1),
            (x0 + 2 * (pw + PANEL_GAP), y0, x1, y1),
        ]
    if n == 4:
        pw = (w - PANEL_GAP) / 2
        ph = (h - PANEL_GAP) / 2
        return [
            (x0, y0, x0 + pw, y0 + ph),
            (x0 + pw + PANEL_GAP, y0, x1, y0 + ph),
            (x0, y0 + ph + PANEL_GAP, x0 + pw, y1),
            (x0 + pw + PANEL_GAP, y0 + ph + PANEL_GAP, x1, y1),
        ]
    raise ValueError(f"question/compare supports 1-4 panels, got {n}")


def _paste_cover(canvas: Image.Image, image_path: str, box, radius=24):
    x0, y0, x1, y1 = (round(v) for v in box)
    w, h = x1 - x0, y1 - y0
    img = Image.open(image_path).convert("RGB")
    src_w, src_h = img.size
    scale = max(w / src_w, h / src_h)
    new_w, new_h = round(src_w * scale), round(src_h * scale)
    img = img.resize((new_w, new_h), Image.LANCZOS)
    left = (new_w - w) // 2
    top = (new_h - h) // 2
    img = img.crop((left, top, left + w, top + h))

    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w, h), radius=radius, fill=255)
    canvas.paste(img, (x0, y0), mask)


def _draw_emoji_badge(canvas: Image.Image, reaction: str, panel_box):
    x0, y0, x1, y1 = panel_box
    pw, ph = x1 - x0, y1 - y0
    badge_r = max(28, min(56, 0.20 * min(pw, ph)))
    cx, cy = x1 - badge_r - 14, y1 - badge_r - 14
    d = ImageDraw.Draw(canvas)
    d.ellipse((cx - badge_r, cy - badge_r, cx + badge_r, cy + badge_r),
              fill=(255, 255, 255, 255), outline=ORANGE, width=4)
    glyph = _emoji_glyph(REACTIONS[reaction], round(badge_r * 1.25))
    canvas.alpha_composite(glyph, (round(cx - glyph.width / 2), round(cy - glyph.height / 2)))


def render_question_compare(data: dict, out_path: str | Path):
    options = data["options"]
    n = len(options)
    if not (1 <= n <= 4):
        raise ValueError(f"question/compare supports 1-4 options, got {n}")
    reactions_used = [opt["reaction"] for opt in options]
    bad = [r for r in reactions_used if r not in REACTIONS]
    if bad:
        raise ValueError(f"Unknown reaction(s) {bad} - must be one of {list(REACTIONS)}")
    if len(set(reactions_used)) != len(reactions_used):
        raise ValueError(f"Each panel must use a different reaction, got {reactions_used}")

    canvas = Image.new("RGBA", (CANVAS, CANVAS), PURPLE_BG + (255,))
    d = ImageDraw.Draw(canvas)

    # Illustrated border: navy frame, orange accent line just inside it -
    # the same two accent colours every reel uses, just reused as a frame
    # instead of a phone mock-up.
    border_box = (BORDER_INSET, BORDER_INSET, CANVAS - BORDER_INSET, CANVAS - BORDER_INSET)
    _rrect(d, border_box, outline=NAVY, width=BORDER_WIDTH, radius=BORDER_RADIUS)
    accent_box = (BORDER_INSET + BORDER_WIDTH + 10, BORDER_INSET + BORDER_WIDTH + 10,
                  CANVAS - BORDER_INSET - BORDER_WIDTH - 10, CANVAS - BORDER_INSET - BORDER_WIDTH - 10)
    _rrect(d, accent_box, outline=ORANGE, width=4, radius=BORDER_RADIUS - 16)

    # Logo row: wordmark only (Lucy, 26/11/2026 - dropped the two flanking
    # circles, sized the wordmark up since it now carries the row alone).
    d.text((CANVAS / 2, LOGO_CY), "OSO", font=_sized_font(_BALOO, 56), fill=WORDMARK_GOLD, anchor="mm")

    # Headline: organic speech-bubble holding the question, hugging the
    # actual wrapped lines (same construction as the Reel caption bubble)
    # rather than stretched to fill the whole fixed header area regardless
    # of how long the question is.
    f, lines = _fit_question_font(d, data["question"], HEADLINE_BOX)
    line_h = f.size * 1.25
    top_y = (HEADLINE_BOX[1] + HEADLINE_BOX[3]) / 2 - _bubble_height(line_h, len(lines)) / 2
    _, text_positions = _organic_bubble(d, lines, f, line_h, CANVAS / 2, top_y, PALE_LILAC)
    for (x, y), line in zip(text_positions, lines):
        d.text((x, y), line, font=f, fill=NAVY)

    # Panels.
    canvas_rgb_layer = canvas  # keep RGBA throughout; _paste_cover pastes onto it via mask
    boxes = _panel_boxes(n, PANEL_AREA)
    for box, opt in zip(boxes, options):
        _rrect(d, box, fill=CARD_BG, radius=24)
        _paste_cover(canvas, opt["image"], box, radius=24)
        _draw_emoji_badge(canvas, opt["reaction"], box)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, quality=92)
    print(f"wrote {out_path}")


# ---------------------------------------------------------------------
# Placeholder test images (abstract colour blocks, not stock photos - only
# used to render the four layouts for approval before this template is fed
# real sourced images).
# ---------------------------------------------------------------------

def _make_placeholder(path: Path, label: str, color):
    im = Image.new("RGB", (800, 800), color)
    d = ImageDraw.Draw(im)
    f = _sized_font(_BALOO, 120)
    d.text((400, 400), label, font=f, fill=(255, 255, 255), anchor="mm")
    im.save(path)


def _build_test_renders():
    placeholder_dir = REPO / "drafts" / "question-compare-test" / "_placeholders"
    placeholder_dir.mkdir(parents=True, exist_ok=True)
    palette = [(181, 138, 201), (144, 194, 139), (90, 170, 170), (199, 127, 171)]
    labels = ["A", "B", "C", "D"]
    paths = []
    for i in range(4):
        p = placeholder_dir / f"placeholder_{labels[i]}.jpg"
        _make_placeholder(p, labels[i], palette[i])
        paths.append(p)

    out_dir = REPO / "drafts" / "question-compare-test"
    reaction_order = ["like", "love", "care", "haha"]
    questions = [
        "Which cleaning job would you rather skip?",
        "Window cleaning or oven cleaning?",
        "Pick your least favourite room to clean.",
        "Which clutter wins every time?",
    ]
    for n in (1, 2, 3, 4):
        data = {
            "question": questions[n - 1],
            "options": [{"image": str(paths[i]), "reaction": reaction_order[i]} for i in range(n)],
        }
        render_question_compare(data, out_dir / f"test_{n}_panel.jpg")


DARK_PURPLE = (16, 21, 133)  # matches visual_step.py's Story background


def render_question_compare_story(date: str) -> Path:
    """Pads the day's question-compare.jpg onto a 1080x1920 Story canvas,
    centred, on the same dark-purple background visual_step.py's
    render_story_from_slide uses for a Carousel day's Story - same idea,
    simpler (no carousel page-count footer to crop, since this format has
    none). Matches that function's (date) -> writes drafts/<date>/story.jpg
    calling convention."""
    draft_dir = REPO / "drafts" / date
    square = Image.open(draft_dir / "question-compare.jpg").convert("RGB")
    canvas = Image.new("RGB", (1080, 1920), DARK_PURPLE)
    y = (1920 - square.height) // 2
    canvas.paste(square, ((1080 - square.width) // 2, y))
    out_path = draft_dir / "story.jpg"
    canvas.save(out_path, quality=90)
    print(f"wrote {out_path}")
    return out_path


if __name__ == "__main__":
    _build_test_renders()
