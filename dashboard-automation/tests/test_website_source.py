from unittest.mock import patch

from sources.website_source import fetch_website_daily_raw


def _fake_query(query: str) -> list[list]:
    if "beta_cta_clicked" in query and "distinct person_id" in query:
        return [[1]]
    if "beta_cta_clicked" in query:
        return [[1]]
    if "min(timestamp) as first_seen" in query:
        return [[2]]
    if "sum(duration)" in query:
        return [[103]]
    if "$pathname" in query:
        return [["/", 3], ["/features/", 1], ["/content-hub/", 1]]
    if "count(distinct person_id) from events where" in query:
        return [[2]]
    raise AssertionError(f"unexpected query: {query}")


def test_fetch_website_daily_raw_shape():
    with patch("sources.website_source._run", side_effect=_fake_query):
        raw = fetch_website_daily_raw("2026-12-14")

    assert raw["total_visitors_since_launch"] == 2
    assert raw["new_visitors"] == 2
    assert raw["total_dwell_seconds"] == 103
    assert raw["pageview_counts_by_path"] == {"/": 3, "/features/": 1, "/content-hub/": 1}
    assert raw["signup_button_clicks"] == 1
    assert raw["signup_button_clickers"] == 1


def test_signup_click_filter_scopes_to_app_link_and_real_host():
    with patch("sources.website_source._run", side_effect=_fake_query) as mocked:
        from sources.website_source import _signup_button_clicks

        _signup_button_clicks("1 = 1")
    query = mocked.call_args[0][0]
    assert "beta_cta_clicked" in query
    assert "app.osoorganised.co.uk" in query
    assert "osoorganised.co.uk" in query


def test_total_dwell_seconds_none_when_no_sessions():
    with patch("sources.website_source._run", return_value=[[None]]):
        from sources.website_source import _total_dwell_seconds

        assert _total_dwell_seconds("1 = 1") is None


def test_every_query_scoped_to_website_host():
    queries = []

    def _record(query: str) -> list[list]:
        queries.append(query)
        return [[0, 0]]  # a 2-element row satisfies both scalar (rows[0][0]) and (label, count) callers

    with patch("sources.website_source._run", side_effect=_record):
        fetch_website_daily_raw("2026-12-14")

    assert all("osoorganised.co.uk" in q for q in queries)
