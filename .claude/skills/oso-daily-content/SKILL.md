---
name: oso-daily-content
description: Generate OSO Organised's daily content drafts (Instagram carousel or Reel, Facebook Page cross-post, website article) from today's step in the 2-week plan. Use when asked to run the daily content generator, or by the scheduled daily content task.
---

# OSO daily content generator

Produces draft content only. Never publishes, never touches `/docs`, never calls
any external API, never commits or pushes. Everything lands in `/drafts/<date>/`
for Lucy to review and approve by hand.

## 1. Get today's brief

```bash
cd "/Users/lucy/Website-/automation" && python3 plan_reader.py --date <YYYY-MM-DD>
```

Omit `--date` to default to today. For any date from 01/12/2026 on, the brief
comes from the **Posts** tab of `OSO_Content_Plan_Dec2026_Jan2027.xlsx`,
matched by that tab's own `Date` column - every day of the week can carry a
post now, including Sunday (27/12 is simply a deliberate gap day with no
row, not a rule about Sundays). For any date before 01/12/2026, `plan_reader.py`
still reads the old `OSO_2_Week_Plan.xlsx` (Day 1 to Day 14, Sunday a rest
day) so old drafts keep resolving - you don't need to do anything differently,
the reader picks the right file itself.

**More than one row can share a date.** The brief's `posts` field is the full
list for that date (normally one Instagram post plus zero or more
Facebook-only posts); the brief's own top-level fields mirror the first
Instagram-platform row, so anything only expecting a single post still
works. Check each row's `platforms`/`facebook_use` field: `"Facebook Page
only"` means a Facebook-only item (see the Facebook-only formats below),
not the day's main cross-posted asset.

Its fields are: `format`, `pillar`, `hook`, `length`, `source`, `status`,
`draft`, `call_to_action`, `claim_check`, `platforms`, `facebook_use`,
plus any Blog tab row for the day. If `day_number` is `null`, or there's a
`note` saying the plan has run out or the day has no row, write one line to
`drafts/<date>/generation-log.md` explaining why nothing was generated, and
stop. Do not invent a post for a day the plan doesn't cover.

**The plan's `draft` column is the starting point, not a suggestion.** Keep
its idea, order and claims. Only fix things that break the tone of voice or
the hard rules below, and list every change you made in the generation log.
If `status` is "Final draft ready" and the draft says "Use the final draft",
the text lives in the 30-day drafts file named in `source` (for example
"Post 13"). Find it in `OSO published marketing content/`. If you cannot find
it, mark the post **blocked** and say so. Never rebuild it from memory.

## 2. Re-read the brand rules fresh, every run

Never rely on a cached summary of these — they are the single source of
truth and may have changed since the last run:

- `/Users/lucy/Website-/CONTENT-GUIDELINES.md` — read directly (it's markdown).
- `/Users/lucy/TONE_OF_VOICE.docx` — convert first: `textutil -convert txt -stdout "/Users/lucy/TONE_OF_VOICE.docx"`.
- `/Users/lucy/Website-/Social Media research /social-research-brief-nov-dec-2026.md` — Section 6 for
  posting cadence (3 to 4 Reels a week, one carousel a week), Section 4D for
  the Instagram grid rules (added 30/11/2026 - both now exist in that file).

**Five more sources of truth** (added 30/11/2026), all in
`/Users/lucy/Website-/Social Media research /`. Each is real research Lucy
compiled from a cleaners' Facebook group, or an HMRC-sourced guide — factual
fuel for posts, not something to lift wholesale into a caption:

- `Making Tax Digital Guide PDF.pdf` — HMRC/GOV.UK-sourced, checked
  13/11/2026, already written for publication (income thresholds and start
  dates for the three MTD waves, quarterly update deadlines, penalties,
  software options). The strongest, most citable source here — safe to draw
  on directly for tax posts, same as any gov.uk figure under the tax rule
  above. Still carries its own "general information, not tax or legal
  advice" line and its own check-date; re-check gov.uk if this guide is more
  than a few months old by the time a post goes out, the same as any other
  tax figure.
- `Cleaning Pricing Guide.docx` — **may be published as a guide figure**
  (Lucy, 30/11/2026 - overrides the general no-price-figure rule, for this
  source only). Its £ figures come from one cleaner's rate in one Facebook
  thread, not a market rate, so frame anything drawn from it as a rough
  guide/estimate ("as a guide, a 2-bed regular clean is often quoted around
  X"), never as OSO's own rate or the one correct price — keep the guide's
  own hedge ("budget extra until you know your own speed") rather than
  stating a figure as settled fact.
- `Little Touches.docx` — Christmas client-gift ideas and typical spends.
  The HMRC gift-claim rule it notes (claimable only if it carries the
  business's name/logo, costs £50 or less per client per year, and isn't
  food/drink/tobacco/a voucher — GOV.UK, HMRC BIM45070) is citable under the
  tax rule above the same way a mileage rate is. Fine to draw the general
  gift-idea trend from ("most solo cleaners give a card, or a small tin of
  biscuits around £2").
- `Christmas_Time_Off_Research.xlsx` — survey of how long solo cleaners take
  off at Christmas (median 13 calendar days; 23 Dec and 18 Dec are the most
  common last working days; 4 Jan the most common return). Use the aggregate
  numbers, not individual stories.
- `Hoover Guide.docx` — ranked, sourced recommendations on which hoover solo
  cleaners rate best for professional daily use. **Use only the top 4
  ranked hoovers** (Lucy, 30/11/2026): Shark Lift-Away, Miele, Sebo, and
  Numatic lightweight (James/Henry Quick/cordless) - never Vax (ranked 5th,
  "rising") or anything from the unranked "other hoovers mentioned" table.
  Miele is the best all-round compromise, Shark lightest/cheapest but with
  durability concerns, Sebo most durable but heavy. Fine for a "kit" or
  "what we use" style post.

**One rule covers all four Facebook-sourced documents above** (Pricing
Guide, Little Touches, Christmas Time Off, Hoover Guide): they're built from
named people's comments in a Facebook group, kept here for Lucy's own
reference. **Never name or quote an individual commenter in a public post or
caption** — those people didn't consent to being featured in OSO's
marketing. Use the aggregate pattern or a generic "some cleaners say..."
framing instead, the same way a statistic needs a named *published* source
(gov.uk, a report) rather than a private individual's words.

**Which file is read:** for any date from 01/12/2026 on, `plan_reader.py`
reads `OSO_Content_Plan_Dec2026_Jan2027.xlsx`; for anything before that, it
reads the old `OSO_2_Week_Plan.xlsx` (see step 1 above). Both live inside
this repo (`/Users/lucy/Website-/`). If Lucy says she's edited the plan and
nothing changed, check she edited the right one of those two copies. The
older `OSO_Content_Plan_Prioritised.xlsx` is no longer the source for posts.

## 3. Hard rules (non-negotiable, from Lucy's brief and the guidelines)

- UK English. Never use an em dash — use a comma or two sentences instead.
- No competitor names, no "#1" claims, no made-up urgency ("only 3 spots left").
- No invented statistics, quotes, or personal stories. A statistic is allowed
  only if the plan's draft already contains it with a named source. Keep it
  exactly as written, keep the source on the slide, and keep any label such as
  "not cleaner-specific". If the brief says evidence is missing (e.g. "depends
  on beta feedback", "no invented proof"), do not write around it — mark that
  item **blocked** instead of drafting (see step 5).
- On-screen text and slide text carry no emojis, because the Outfit font cannot
  draw them. Emojis belong in captions only (2 to 4 on Facebook).
- Obey the plan's `claim_check` for the day. Always: reminders are **sent by the
  user**, never say Lina sends anything "automatically". Never publish a going
  rate or any price figure for cleaners, **except pricing guidance sourced
  from `Cleaning Pricing Guide.docx`** (Lucy, 30/11/2026 - see that guide's
  entry below for how to frame it).
- **Tax claims (replaces the old "no tax advice beyond keep records tidy"
  line):**
  - Never say or imply that OSO calculates tax, tracks mileage, or keeps
    receipts. OSO only records the amount paid for each task — nothing more.
  - You may state what cleaners can claim back from HMRC, such as the
    approved mileage rate per mile and other allowable expenses, provided you
    check the current figures on gov.uk when writing the draft and cite them
    (as a source note in the generation log, and on the slide/caption itself
    if the plan's draft already states a figure — see the "no invented
    statistics" rule above, which still applies: don't introduce a new figure
    the plan didn't ask for without flagging it).
  - Every such post still carries the existing "general tips, not tax or
    legal advice" line in the caption.
- **Time savings are always framed per week, never per year.** ("save a few
  hours a week", not "save X hours a year" — a year-scale number invites
  scrutiny a week-scale one doesn't, and the real app only has week-by-week
  usage to point to.)
- **Cleaner-specific only.** Only use angles and examples specific to
  cleaners. Never write a line like "that is not cleaner-specific, but it
  will feel familiar", and never highlight anything that isn't cleaner-specific
  — if an angle needs that caveat to justify using it, drop the angle instead.
- Never draft Facebook group posts or comments (the G1 to G5 rows). Helen's
  group bans AI text, and the group posts are Lucy's own words. If a group row
  is due, only mention it in the generation log.
- No income promises, no "guaranteed" claims.
- Website and article button copy is always exactly **"Try OSO Free"** or
  **"Start Your Free Trial"** per the CONTENT-GUIDELINES.md CTA table — never
  paraphrase it.
- Social posts use the plan's `call_to_action` exactly. The beta offer line is
  **"Free for life for beta testers, link in bio"** (confirmed unchanged by
  Lucy 18/11/2026 and again 25/11/2026 - the `/beta/` founding-cohort page's
  own wording is a separate, longer-form post, not a replacement for this
  short tagline). On screen it stays plain text, no emoji (the font can't
  draw one); in the caption it may close with an emoji such as 💜 or ✨ (e.g.
  "...link in bio ✨"), matching existing posts like Day 8's.
  Posts whose CTA is "Save, then beta" end with that beta line - the lead-in
  before it is **not** fixed to "Save this.", vary it to fit what the post is
  actually asking the reader to do with the slide/tip (see Lucy's note,
  18/11/2026 - she flagged "Save this" on Day 20 as wrong for that post).
  Posts whose CTA is "Comment and tag" ask a question and invite a tag. Never
  add urgency ("only 3 spots left").
- **"Like, save and share"** is a narrow, specific swap, not a general-purpose
  CTA (corrected by Lucy 25/11/2026, after an earlier pass over-applied it
  everywhere). Use it only in place of the old "Save this and send it to a
  cleaner who's still chasing payments…" line — i.e. only on the kind of post
  that would otherwise have named a cleaner to send it to because of a
  payments-chasing angle (see Day 8's reel for that pattern). It can sit
  alongside the beta line in the same caption, same as that line used to
  (e.g. "...Like, save and share 💜 Free for life for beta testers, link in
  bio ✨"). Every other post keeps whatever CTA the plan's `call_to_action`
  already called for (the beta line alone, "Comment and tag", etc.) — do not
  add "Like, save and share" to those.
- The Facebook Page has no "link in bio". Use the same wording without those
  three words, because the Page's Sign up button carries the link.
- Use the terminology glossary exactly (Manage clients, Fill your calendar,
  Get paid, Understand your business, Hello Lina, Your services, Tips & Guides,
  solo cleaners, Lucy and Joanna).
- Say **"task"**, never "job" (a clean on the calendar, ticked off when done
  is a task) - confirmed by Lucy 25/11/2026.
- Sentence length: aim 15-20 words, hard cap 25. One idea per sentence.
  No idioms ("low-hanging fruit", "bee's knees", etc. — if it wouldn't
  translate literally, don't use it).
- Follow the channel matrix in CONTENT-GUIDELINES.md for length/structure/CTA
  per channel (website short and benefit-led; social short and punchy;
  blog 400-800 words, narrative intro allowed there only).
- Any highlight box drawn on a screen (the orange/yellow rounded box used in
  illustrated feature reels, or an equivalent emphasis on a real-recording
  reel) must wrap only the single specific element that beat is about - one
  client's row inside a multi-client card, one button, one stat panel - never
  a whole multi-item card and never two states at once. A payment beat
  highlights the **Owed** box only while the amount is still owed, then
  switches to highlighting the **Paid** box only once it's marked paid -
  never both boxes together. This is the technique already used in
  `oso-lina-nudge-1080x1920.mp4` (it highlights just the "Hannah Reid owes
  you £30" row inside the Payment Insight card, not the whole card) -
  confirmed by Lucy 25/11/2026 as the standard for every reel, illustrated or
  real-recording.
- When a beat means "tap this control" (not just "look at this value"), add a
  small fading ring that pulses on the exact tap point, on top of the steady
  highlight box - this is the flashing circle on `oso-lina-nudge-1080x1920.mp4`'s
  Send Nudge button.
- **When a Reel shows a task being marked done, use the standard "task done"
  reveal asset — don't re-animate it by hand.** The asset is
  `automation/library/task-done-reveal-1080x1920.mp4` (catalogued in
  `automation/library/manifest.json`): a task card pulses with an orange
  ring on its circle, then the circle grows into a circular reveal that
  turns the card pale lilac with a ticked circle. It plays inside the phone
  mock-up, replacing the task card on the calendar screen, at full quality,
  1080x1920. `visual_step.py`'s `build_reel()` takes it as the `task_done_clip`
  argument (see the Reel section below) — splice it in at the beat that shows
  the task being marked done, rather than building a new highlight-box/pulse
  sequence from scratch. The underlying effect is a genuine growing circle
  (not a straight edge — an earlier guess, corrected) built with
  `with_pulse()` and `circular_wipe()` in `build_feature_reels.py` and
  `build_contacts_illustrated.py`; only touch those functions if the asset
  itself needs to change, which should be rare. Only use this for the
  specific beat that shows a task/job being marked done or paid — it is not
  an automatic add-on to every Reel, and never apply it to a beat Lucy hasn't
  asked for it on (e.g. she's asked for it on a calendar row before and
  explicitly said not on a client-profile job card in the same Reel).
- **When a Reel shows a task moving from Owed to Paid, use the standard
  "Owed to Paid" reveal — never a plain crossfade between the two screens.**
  Confirmed by Lucy 26/11/2026 after the first cut of the workflow Reel
  jumped straight from Owed to Paid with no transition. The technique: the
  row's circle pulses then reveals green (ticked) on the Owed screen itself
  — same `with_pulse()`/`circular_wipe()` mechanics as the calendar done
  reveal — then the Reel lands on the Paid screen with that same row still
  highlighted, but in the darker purple "just arrived here" card colour
  (`PURPLE_BG`), not its normal row colour, so the viewer can see which row
  moved. Built as `owed_to_paid_reveal()` in
  `automation/build_contacts_illustrated.py` (wraps `tick_done()` + a
  highlighted-row crossfade into the Paid screen) — reuse that function for
  any Reel showing this transition, don't re-animate it by hand. See
  `automation/build_workflow_illustrated.py`'s `main()` for a worked
  example (the Owed→Paid beat in the Notebook/workflow Reel).
- Only use approved visual assets: our own app screens and clips in
  `"Screen illustrations, reels, templates and captions"` for product-demo content, the icons in
  `automation/library/` (confirmed by Lucy 18/11/2026 - stock-style icons are
  fine there for variety, e.g. `icon-payments-01.png`, `icon-notebook-01.png`),
  and plain brand colour (dark purple `#101585`) for text-only content. Do NOT
  use the `automation/library/bg-*.png` or `reel-bg-dark-01.png` backgrounds -
  their scattered multi-colour "confetti" style breaks the Opt-Out Era rule
  above (two colours per slide, no busy backgrounds); `reel-bg-split-01.png`
  is calm enough to use. Still no stock or AI-generated images of *people* -
  that line hasn't moved, only object/icon-style stock art is approved, and
  only from `automation/library/`. No recycled or templated clips. Founder
  photos are never picked automatically — flag that a founder photo is needed
  and stop short of choosing one.

### 3.1 Layout (confirmed by Lucy 25/11/2026)

- **First frame / cover.** The first frame of every Reel, and the cover
  Instagram/Facebook pause on, must show finished-looking content — a
  headline, an app screen, or a face — never a blank or faded-in screen.
  Keep the cover headline centred vertically in the middle 60% of the frame
  (roughly y = 20% to 80% of 1920px), clear of the top and bottom fifth,
  because the profile grid shows a 3:4 centre crop of the 9:16 cover and
  would otherwise clip the headline. This applies to the cover/first beat
  specifically — later beats, once a phone mock-up is on screen, follow the
  caption-placement rule below instead.
- **Captions.** On-screen captions sit above the phone mock-up and never
  overlap it. The standard caption style is an organic speech bubble: pale
  lilac fill, navy text, in OSO's own font and brand colours. This replaces
  the old rectangular navy box with white text.
  **The bubble must stay smooth and hug the actual text (confirmed by
  Lucy 02/12/2026)** - one rounded pill per line, each sized to that
  line's own width (so a short line reads narrower than a long one, not
  padded out to match it), with consecutive lines overlapping just enough
  to read as one continuous shape. No scalloped, bumpy or stamp-like edge
  - that was tried once and explicitly rejected the same day. Built as
  `_organic_bubble()` in `automation/visual_step.py` (and its own copy in
  `automation/build_question_compare_template.py`, which has no shared
  import with that module) - reuse that function rather than drawing a
  bubble by hand.
- **Founder-photo Reels (one photo, changing wording per beat - 01/12,
  06/12, 04/01) put the caption above the photo, not below it** (swapped
  02/12/2026 after the first cut had it the other way round) - wording up,
  photo down, same as every other Reel's caption-above-content rule. Built
  as `build_founder_reel()` / `_render_photo_caption_frame()` in
  `automation/visual_step.py`.
- **Text and images never overlap.** Leave clear space between on-screen
  text and any picture, phone mock-up or illustration — if the layout would
  need the caption to sit on top of one, shrink or reposition the image
  instead of covering it.
- **Text-only slides/frames** have their text centred both horizontally and
  vertically on the frame.
- **Message-exchange posts** use a dedicated format: simple, eye-catching
  chat bubbles stacked in the centre of a plain off-white background. Write
  original OSO wording for every bubble — never reuse real message text
  verbatim from elsewhere — and use generic bubble shapes with no messaging
  app's branding (no WhatsApp green, no iMessage blue-and-grey, no logos).

### 3.2 Instagram grid (see `social-research-brief-nov-dec-2026.md`, Sections
4D and 6)

Plan every post with the Instagram profile grid in mind:

- Tiles are 1080x1440 (3:4) once Instagram crops the cover.
- Keep a consistent colour thread across the grid, not a one-off palette per
  post.
- Write Reel covers as the cleaner's problem (the hook, not the resolution).
- Carousel covers must look visibly different from Reel covers, so the grid
  reads as a mix of formats at a glance, not a wall of near-identical tiles.

## 4. What to generate, per the day's `format`

**If `format` is "Carousel":**
Write `drafts/<date>/slides.md`, one slide per line starting with `- `. The
number of slides is whatever the plan's `length` says (6, 7 or 8). It is not
fixed at 5. If the draft's slide count and the `length` disagree, follow the
draft, and say so in the generation log. Slide 1 is the hook, the middle slides
are the steps, and the last slide carries the day's CTA. Keep each slide under
140 characters unless the Visual step's template says otherwise. Carousels are
text only, so no illustration notes are needed.
Write headlines in the **Notes App Chic** / **Opt-Out Era** style (2026 design
trends, see `canva-trends-brief.md`): short, plain, practical - write like a
note to a colleague, not an ad. Behind-the-scenes framing is welcome ("what
we're building", "what testers told us"). Keep it calm: one idea per slide,
no urgency, no hype language. The Visual step (below) handles the layout and
tilt - don't describe visuals here, just keep the copy itself plain and calm.
Remember the per-slide colour and centring rules in 3.1/3.2 above — a
text-only slide centres its text both ways, and the carousel's cover must
look distinct from any Reel cover running that week.
Write `drafts/<date>/caption.txt` (Instagram, from the plan's caption, with
the "general tips, not advice" line where the plan has one) and
`drafts/<date>/fb-caption.txt` (the Facebook Page version, no "link in bio").

**If `format` is "Reel":**
On-screen text only. No voiceover and no music. If the plan's draft mentions a
voiceover (for example Day 8), ignore that part and say so in the log. If it
says "add a trending sound in the app" (Day 3), leave the video silent. Lucy
adds the sound by hand when she posts.
Write `drafts/<date>/reel-script.md` as a table of `start`, `end`, `text`,
taking the timings from the draft ("0 to 3s", "3 to 10s" and so on). The last
`end` must match the plan's `length`. Lengths vary from about 9 to 45 seconds.
Keep each beat to about 90 characters so the local builder wraps it to four
lines at most. Give a beat at least a second for every 5 words, so people can
read it. If the plan's timings are too fast, lengthen the Reel a little and
say so in the log.
Open the first beat in the **Drama Club** style (2026 design trends, see
`canva-trends-brief.md`): a bold, spotlight-style line before the practical
tip lands - e.g. "Nobody tells solo cleaners this." then the tip. This is for
Reel hooks only - never write a carousel's slide 1 this way, keep carousels
calm per the rule above. Make sure the hook beat's headline sits in the safe
middle band per 3.1 above, since it's also the cover.
Suggest which existing clip fits (`oso-workflow-1080x1920.mp4` for
calendar/booking/general-app topics, `oso-lina-nudge-1080x1920.mp4` for
payments and reminders). If no clip fits (a payments list or client profile
screen we have not recorded, for example), say so plainly and list the screen
recording Lucy needs to make. Do not force a mismatched clip. For text-only
Reels (Day 3, Day 13), say "text only, dark purple background".
If a beat shows a task/job being marked done, say so in the script and note
that the Visual step splices in `task-done-reveal-1080x1920.mp4` there (see
the hard rule above) rather than describing a new highlight animation.
Write `drafts/<date>/reel-caption.txt` and `drafts/<date>/fb-caption.txt` the
same way as the carousel case. Every Reel caption invites a send or a tag.

**Platforms:** Instagram and the Facebook Page are drafted here. TikTok is
posted by hand. Say so in the generation log when the plan lists it (a
carousel is a photo post by hand on TikTok).

**If `format` is "Question/Compare":**
An engagement post, not a product demo - the goal is comments and reactions
from solo cleaners, not a feature explainer. The plan gives a **topic only**
(in the day's `draft`/`hook` field) - from it:
- Write a question relevant to solo cleaners (not a generic poll question -
  it should only make sense to someone who cleans for a living, same rule as
  everywhere else in this skill).
- Decide how many options it needs, 1 to 4 - most "which is worse" or
  "pick one" questions want 2 to 4; a single-option post is more of a "react
  if this is you" statement than a comparison, which is fine too.
- Each option gets one image and one of exactly four reactions - like, love,
  care, haha (never more than four, never the same reaction twice in one
  post - see `REACTIONS` in `automation/build_question_compare_template.py`).
  Assign reactions by what they'd actually mean for that option (👍 for a
  mild/practical one, ❤️ for a clear favourite, 🤗 for something that needs
  sympathy, 😆 for something absurd/relatable) - don't just assign them in
  order.

**Sourcing images** (every option needs one):
- Free stock only, from a library whose licence allows free commercial use
  (Unsplash, Pexels, or similar) - never AI-generated, never anything behind
  a paid licence or subscription.
- No identifiable real people's faces, no competitor branding/logos/app
  screens - the same rule the illustrated screens already follow for their
  own imagery.
- Download each image locally to `drafts/<date>/stock/<option-letter>.jpg`
  (don't reference a remote URL from the render step) and record the exact
  source page URL and photographer/site credit for every image in the
  generation log, against the option it illustrates.
- If nothing suitable can be found for an option, don't force a weak or
  off-topic image in - mark that item **blocked** in the generation log and
  say which option/topic needs a human to find a photo, same as any other
  blocked item.

**Rendering:** call `render_question_compare()` in
`automation/build_question_compare_template.py` with the question and a list
of `{"image": <local stock path>, "reaction": <like|love|care|haha>}` dicts
(1 to 4 of them), writing `drafts/<date>/question-compare.jpg`. Square
(1080x1080) by design - this is a deliberately different shape from the
4:5 carousel, not a mistake.

**Caption:** write `drafts/<date>/caption.txt` and `drafts/<date>/fb-caption.txt`
with: the question again (captions get read separately from the image),
a plain-English reaction key naming the four emoji in use and what each one
means for this post (e.g. "👍 if you'd rather do A, ❤️ if B wins every
time..." - never the brief's old example wording, which predates the
reactions-only rule), 2 to 4 relevant hashtags, and a call to action -
default to the existing beta line, **"Free for life for beta testers, link
in bio"** (`fb-caption.txt` drops "link in bio" per the usual Facebook Page
rule), or a "Comment and tag" style line if that fits the question better.
Every option's image needs its emoji legible at caption-reading size too -
the caption's reaction key is there precisely so it still makes sense if
someone can't make out a small badge on their screen.

Status file: `drafts/<date>/question-compare.status`, default `draft`, same
as every deliverable (see section 5). Note this mirrors how Carousel works:
the file that actually gates Slack approval and publishing is
`caption.status` (checked via `caption.txt`, which every non-Reel IG post
already needs) - `question-compare.status`/`slides.status` are this step's
own record that the asset was drafted, not the operative approval switch.
Don't be thrown by that - it's existing pipeline behaviour, not new.

**Platforms:** Instagram and the Facebook Page only (same visual, same rule
as every other format - no separate Facebook asset). Not a TikTok format.

**If `format` is "Facebook status":** (added 30/11/2026, new plan - confirmed
examples: 04/01/2027, 11/01/2027, both a question with no image, Facebook
Page only, and no other row that day) A Facebook-only text post, no image -
sometimes the only post that day, sometimes alongside a separate main
Instagram post on the same date; check `posts` for the day, don't assume.
Write `drafts/<date>/fb-status.txt` (plain text, 2 to 4 emoji, UK English,
no em dash, same hard rules as everywhere else) and
`drafts/<date>/fb-status.status`, default `draft`. No caption file, no
slides, no reel - this format has no Instagram counterpart, so don't write
`caption.txt`/`fb-caption.txt` for it. Flat in `drafts/<date>/`, not a
subfolder - matches how the Week 1 drafts actually shipped.

**If `format` is "Facebook image":** (added 30/11/2026, new plan - confirmed
example: 01/12/2026's second row) A Facebook-only single-image post, no
Instagram counterpart. The image is whatever the day's `draft` column
specifies - often a real founder/app photo, not a generated graphic - follow
it exactly the same way every other format follows its own draft/visual
notes, no default style to fall back on. Write `drafts/<date>/fb-image.jpg`,
`drafts/<date>/fb-status.txt` for its caption text, and
`drafts/<date>/fb-image.status`, default `draft`.

**If `format` is "Image":** (added 30/11/2026, new plan - confirmed examples:
20/12/2026, 25/12/2026) A single image, but cross-posted to **both**
Instagram and the Facebook Page like every other format - not Facebook-only,
despite the name overlap with "Facebook image" above. The image is whatever
the day's `draft` column specifies (both confirmed examples use a real
founder photo named in `Founder Photos/`, with a short caption - "no pitch,
no link" on 25/12, for example). Write `drafts/<date>/image.jpg`,
`drafts/<date>/caption.txt` and `drafts/<date>/fb-caption.txt` (same pattern
as Carousel/Question-Compare), and `drafts/<date>/image.status`, default
`draft`.

**Always, regardless of format:**
Facebook Page cross-post uses the *same* visual as Instagram that day — only
the caption differs (real link vs "link in bio"). Don't generate separate
Facebook visuals.

Also produce a Story asset, for both Instagram and the Facebook Page
(built 23/11/2026 - no caption field exists in either Stories API, so this
is the day's visual only, nothing extra to write):
- Reel day: copy `reel.mp4` to `story.mp4` (Stories are 1080x1920, the same
  canvas as a Reel, so it's an exact fit - no reprocessing).
- Carousel day: run `automation/visual_step.py`'s `render_story_from_slide(date)`
  on the hook slide (`slides/01.jpg`) - it pads the 4:5 slide onto a
  1080x1920 brand-colour canvas, writing `drafts/<date>/story.jpg`.
- Question/Compare day: run `build_question_compare_template.py`'s
  `render_question_compare_story(date)` on `question-compare.jpg` - it pads
  the square onto the same 1080x1920 brand-colour canvas, writing
  `drafts/<date>/story.jpg`.
Write `drafts/<date>/story.status`, default `draft`, same as every other
deliverable.

**Article** (only if the day has a row in the Blog tab of the plan):
If the Blog tab says the article is a draft awaiting Lucy's review (for
example the pricing article on Day 2), do not write a new one. Link to it and
say so in the log. Never rewrite a live article.
Check the Blog tab row's "What to do" field. If they describe evidence that doesn't
exist yet (unconfirmed real-world facts, missing permissions, a pending
product feature), do not draft around it with placeholder-sounding prose —
write `drafts/<date>/article.status` as `blocked: <short reason>` and explain
in the generation log, instead of `article.md`. Otherwise, draft
`drafts/<date>/article.md`, 400-800 words, answer-first for any FAQ-style
section, following the "Technical-to-benefit glossary" in
CONTENT-GUIDELINES.md for any feature mentioned, and linking to the
page named in the Blog tab row.

`article.md` must follow this exact format - the Publisher parses it
literally, this isn't just a style suggestion:

```
# <Title, used as the page H1 and browser title>

Meta description: <optional - one sentence, ~150-160 characters. If
omitted, the Publisher derives it from the body's opening sentence(s)
automatically, so only write one if the opening line doesn't already work
as a search-result description on its own.>
Teaser: <optional - one sentence for the Tips & Guides index card. If
omitted, falls back to the meta description.>

<body in plain markdown from here - ## for headings (never #, that's the
title), plain paragraphs, - for bullet lists, [link text](/features/x/) for
links. No front matter.

End with exactly one CTA line, as raw HTML so it matches the site's own
`card__link` style exactly - the page template no longer adds its own, per
the "one CTA per article" rule in CONTENT-GUIDELINES.md's channel matrix:

<p><a class="card__link" href="[TRIAL SIGN-UP URL]">Try OSO Free</a> and
<the rest of the sentence>.</p>

Vary the link text to fit the piece (e.g. "Sign up for the free beta" for a
beta-stage CTA) - just keep it to the one line, one CTA.>
```

## 5. Status files and the log

For every deliverable you produce or skip, write a one-word (or
`blocked: reason`) status file: `slides.status`, `reel.status`,
`caption.status`, `fb.status`, `story.status`, `fb_story.status`,
`article.status`. Default to `draft`. The Instagram Story and the Facebook
Story are approved and published separately from each other and from the
feed post, same as `fb` already is from `reel`/`caption`.

Write `drafts/<date>/generation-log.md` summarising: what was generated,
what was skipped and why, every assumption you made, every flag raised. This
is the file Lucy should read first.

## 6. Hard stops

- Never write into `/docs`, `/automation`, or anywhere outside `/drafts/<date>/`.
  (The one standing exception is this skill-and-builder update itself, done as
  a direct, explicitly-requested engineering task, not by the skill running
  autonomously — see the handover notes for what changed in `/automation`.)
- Never run any `git` command.
- Never call any external API (Meta, Canva, Slack included) — that's the
  Publisher's (and the review step's) job, and only after Lucy marks a status
  file `approved`, or after she's happy for a draft to go to Slack for review.
- If `plan_reader.py` errors or returns an `error` key, stop and report it —
  don't guess at what today's content should be.
