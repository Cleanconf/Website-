"""
Shared HogQL query client, used by posthog_source.py (the app's PostHog
project) and website_source.py (the marketing site's own, separate
PostHog project) - same API key, different project IDs.
"""

from __future__ import annotations

import os

import requests

POSTHOG_API_HOST = "https://eu.posthog.com"


def run_hogql_query(project_id: str, query: str) -> list[list]:
    api_key = os.environ["POSTHOG_API_KEY"]
    response = requests.post(
        f"{POSTHOG_API_HOST}/api/projects/{project_id}/query/",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"query": {"kind": "HogQLQuery", "query": query}},
        timeout=30,
    )
    response.raise_for_status()
    return response.json().get("results", [])


def to_hogql_timestamp(instant) -> str:
    return instant.strftime("%Y-%m-%d %H:%M:%S")
