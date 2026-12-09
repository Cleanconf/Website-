"""
Plan reader: works out "today's step(s)" from the content plan.

Two plans are supported side by side, so old drafts still resolve:

- The old plan (`OSO_2_Week_Plan.xlsx`): Day 1 = Monday 16/11/2026, every
  calendar day after that is the next Day number, Sundays (Day 7, Day 14)
  are rest days with no post. Used for any date before NEW_PLAN_START.
- The new plan (`OSO_Content_Plan_Dec2026_Jan2027.xlsx`, from 01/12/2026):
  has a real `Date` column per row, several rows can share a date (an
  Instagram post plus one or more Facebook-only posts), and Sundays are
  ordinary post days - a date just has no row at all on a deliberate gap
  day (e.g. 27/12/2026), the same as any other skipped day.

Reads, per plan, the same tabs: Posts, Blog, Groups and community. Groups
and community is informational only - this script never drafts or
publishes group posts.

Usage:
    python3 plan_reader.py                   # today's brief
    python3 plan_reader.py --date 2026-11-17 # a specific date, for testing
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

import openpyxl

REPO = Path(__file__).parent.parent

OLD_START_DATE = datetime.date(2026, 11, 16)  # Day 1 (Monday), confirmed by Lucy 12/11/2026
OLD_PLAN_LENGTH_DAYS = 14
OLD_PLAN_PATH = REPO / "OSO_2_Week_Plan.xlsx"

NEW_PLAN_START = datetime.date(2026, 12, 1)  # Day 1 (Tue) of the new plan
NEW_PLAN_PATH = REPO / "OSO_Content_Plan_Dec2026_Jan2027.xlsx"


def _day_index(target: datetime.date) -> int | None:
    """Day N for a calendar date in the OLD plan (Sundays included), or
    None if outside its 14 days."""
    n = (target - OLD_START_DATE).days + 1
    return n if 1 <= n <= OLD_PLAN_LENGTH_DAYS else None


def day_number_for_date(target: datetime.date) -> int | None:
    """Day N for a posting day, or None on an old-plan Sunday (rest day)
    or outside either plan. The Publisher uses this to decide whether
    there is anything to post."""
    if target >= NEW_PLAN_START:
        return None if _day_of_new(target) is None else _day_of_new(target)
    if target.weekday() == 6:
        return None
    return _day_index(target)


def _load_sheet_rows(ws):
    headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if all(v is None for v in row):
            continue
        rows.append(dict(zip(headers, row)))
    return rows


def _day_of(label) -> int | None:
    """'Day 4 (Thu)' -> 4. Anything else (notes, 'Before Day 1') -> None."""
    m = re.match(r"^\s*Day\s+(\d+)\b", str(label or ""))
    return int(m.group(1)) if m else None


def _parse_plan_date(value) -> datetime.date | None:
    """The new plan's `Date` columns come back from openpyxl as either a
    real datetime (most rows) or occasionally a 'DD/MM/YYYY' string -
    handle both rather than assuming one."""
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", str(value).strip())
    if m:
        d, mo, y = (int(x) for x in m.groups())
        return datetime.date(y, mo, d)
    return None


def _day_of_new(target: datetime.date) -> int | None:
    """Day N (from the 'Day' label, e.g. 'Day 1 (Tue)') for a date in the
    new plan, found by matching the Posts tab's own Date column - cheap
    enough to re-read; callers are one-shot CLI/script invocations, not a
    hot loop."""
    if not NEW_PLAN_PATH.exists():
        return None
    wb = openpyxl.load_workbook(NEW_PLAN_PATH, data_only=True)
    for row in _load_sheet_rows(wb["Posts"]):
        if _parse_plan_date(row.get("Date")) == target:
            return _day_of(row.get("Day"))
    return None


def _normalise_post(row: dict) -> dict:
    return {
        "day_label": row.get("Day"),
        "format": row.get("Format"),
        "pillar": row.get("Pillar"),
        "hook": row.get("Hook"),
        "length": row.get("Length"),
        "source": row.get("Source"),
        "status": row.get("Status"),
        "draft": row.get("Draft"),
        "call_to_action": row.get("Call to action"),
        "claim_check": row.get("Claim check"),
        "platforms": row.get("Platforms"),
        "facebook_use": row.get("Facebook use"),
        "suggested_time": row.get("Suggested time"),
        "feature_covered": row.get("Feature covered"),
        "grid_position": row.get("Grid position"),
        "cover_style": row.get("Cover style"),
    }


def _build_day_brief_new(target: datetime.date) -> dict:
    if not NEW_PLAN_PATH.exists():
        return {"date": target.isoformat(), "error": f"Plan file not found at {NEW_PLAN_PATH}"}

    wb = openpyxl.load_workbook(NEW_PLAN_PATH, data_only=True)
    posts = _load_sheet_rows(wb["Posts"])
    blog = _load_sheet_rows(wb["Blog"])
    groups = _load_sheet_rows(wb["Groups and community"])
    stories = _load_sheet_rows(wb["Stories"]) if "Stories" in wb.sheetnames else []

    todays_posts = [p for p in posts if _parse_plan_date(p.get("Date")) == target]
    day_n = _day_of(todays_posts[0].get("Day")) if todays_posts else None

    blog_rows = [b for b in blog if _parse_plan_date(b.get("Date")) == target]
    group_posts_due = [g for g in groups if _parse_plan_date(g.get("Date")) == target]
    story_rows = [s for s in stories if _parse_plan_date(s.get("Date")) == target]

    if not todays_posts:
        return {
            "date": target.isoformat(),
            "day_number": day_n,
            "note": f"No row for {target.isoformat()} in the 'Posts' tab (a deliberate gap day, or outside the plan).",
            "facebook_group_reminders": group_posts_due,
            "blog": blog_rows,
            "stories": story_rows,
        }

    normalised = [_normalise_post(p) for p in todays_posts]
    # Keep the first Instagram-platform row as the main brief so any caller
    # still expecting a single day's post (not a list) keeps working - the
    # rest (Facebook-only posts, typically) are additional items for the
    # same day in "posts".
    main = next((p for p in normalised if "Facebook Page only" not in str(p.get("platforms") or "")), normalised[0])

    return {
        "date": target.isoformat(),
        "day_number": day_n,
        **main,
        "posts": normalised,
        "blog": blog_rows,
        "facebook_group_reminders": group_posts_due,
        "stories": story_rows,
    }


def _build_day_brief_old(target: datetime.date) -> dict:
    if not OLD_PLAN_PATH.exists():
        return {"date": target.isoformat(), "error": f"Plan file not found at {OLD_PLAN_PATH}"}

    wb = openpyxl.load_workbook(OLD_PLAN_PATH, data_only=True)
    posts = _load_sheet_rows(wb["Posts"])
    blog = _load_sheet_rows(wb["Blog"])
    groups = _load_sheet_rows(wb["Groups and community"])

    day_n = _day_index(target)
    if day_n is None:
        return {
            "date": target.isoformat(),
            "day_number": None,
            "note": f"Outside the plan (Day 1 is {OLD_START_DATE.isoformat()}, plan runs {OLD_PLAN_LENGTH_DAYS} days).",
        }

    group_posts_due = [g for g in groups if _day_of(g.get("Day")) == day_n]
    blog_rows = [b for b in blog if _day_of(b.get("Publish on")) == day_n]

    post = next((p for p in posts if _day_of(p.get("Day")) == day_n), None)
    if post is None:
        return {
            "date": target.isoformat(),
            "day_number": day_n,
            "note": (
                "Rest day. No Instagram, Facebook or TikTok post is scheduled."
                if target.weekday() == 6
                else f"Day {day_n} has no row in the 'Posts' tab."
            ),
            "facebook_group_reminders": group_posts_due,
            "blog": blog_rows,
        }

    return {
        "date": target.isoformat(),
        "day_number": day_n,
        "day_label": post.get("Day"),
        "format": post.get("Format"),
        "pillar": post.get("Pillar"),
        "hook": post.get("Hook"),
        "length": post.get("Length"),
        "source": post.get("Source"),
        "status": post.get("Status"),
        "draft": post.get("Draft"),
        "call_to_action": post.get("Call to action"),
        "claim_check": post.get("Claim check"),
        "platforms": post.get("Platforms"),
        "blog": blog_rows,
        "facebook_group_reminders": group_posts_due,
    }


def build_day_brief(target: datetime.date) -> dict:
    if target >= NEW_PLAN_START:
        return _build_day_brief_new(target)
    return _build_day_brief_old(target)


def main():
    parser = argparse.ArgumentParser(description="Read today's step(s) from the OSO content plan.")
    parser.add_argument("--date", help="YYYY-MM-DD (defaults to today)")
    args = parser.parse_args()

    target = datetime.date.fromisoformat(args.date) if args.date else datetime.date.today()
    json.dump(build_day_brief(target), sys.stdout, indent=2, default=str)
    print()


if __name__ == "__main__":
    main()
