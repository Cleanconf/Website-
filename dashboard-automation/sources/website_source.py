"""
The marketing website's own PostHog project (POSTHOG_WEBSITE_PROJECT_ID,
367894 - "Website", separate from the app's project). Replaces Google
Analytics entirely - no GA anywhere, by design (see earlier decision to
remove GA4 from this dashboard).

Every query is scoped to `properties.$host = 'osoorganised.co.uk'`,
which excludes local dev-server testing (localhost:4000, same port as
this repo's own .claude/launch.json "oso-site" config) the same way the
app's queries exclude non-production traffic.
"""

from __future__ import annotations

import os

from date_utils import london_day_range_utc
from sources.posthog_client import run_hogql_query, to_hogql_timestamp

WEBSITE_HOST = "osoorganised.co.uk"


def _run(query: str) -> list[list]:
    return run_hogql_query(os.environ["POSTHOG_WEBSITE_PROJECT_ID"], query)


def _host_filter() -> str:
    return f"properties.$host = '{WEBSITE_HOST}'"


def _total_visitors_since_launch() -> int:
    rows = _run(f"select count(distinct person_id) from events where {_host_filter()}")
    return rows[0][0] if rows else 0


def _new_visitors(start: str, end: str) -> int:
    """Distinct people whose first-ever event (any page, any time) falls in this window - a genuine new-visitor count, not just 'first pageview that happened to be yesterday' for a returning visitor."""
    rows = _run(
        f"""
        select count() from (
          select person_id, min(timestamp) as first_seen
          from events where {_host_filter()}
          group by person_id
        ) where first_seen >= '{start}' and first_seen < '{end}'
        """
    )
    return rows[0][0] if rows else 0


def _total_dwell_seconds(in_window: str) -> float | None:
    """Sum (not average) of per-session duration for sessions active in this window - 'total dwell time', the aggregate engaged time on the site that day."""
    rows = _run(
        f"""
        select sum(duration) from (
          select properties.$session_id as session_id, dateDiff('second', min(timestamp), max(timestamp)) as duration
          from events where {_host_filter()} and {in_window} and properties.$session_id is not null
          group by session_id
        )
        """
    )
    return rows[0][0] if rows and rows[0][0] is not None else None


def _pageview_counts_by_path() -> dict:
    """All-time (since launch) pageview counts per path - for most/least visited pages. Low traffic so far means this can read thin; that's real, not a bug."""
    rows = _run(f"select properties.$pathname, count() from events where event = '$pageview' and {_host_filter()} group by properties.$pathname")
    return {path: count for path, count in rows if path is not None}


def fetch_website_daily_raw(date_str: str) -> dict:
    start_utc, end_utc_exclusive = london_day_range_utc(date_str)
    start = to_hogql_timestamp(start_utc)
    end = to_hogql_timestamp(end_utc_exclusive)
    in_window = f"timestamp >= '{start}' and timestamp < '{end}'"

    return {
        "total_visitors_since_launch": _total_visitors_since_launch(),
        "new_visitors": _new_visitors(start, end),
        "total_dwell_seconds": _total_dwell_seconds(in_window),
        "pageview_counts_by_path": _pageview_counts_by_path(),
    }
