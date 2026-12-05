"""Find runs by text for the run picker (GET /api/runs?q=). Pure: no database, no clock.

A query is split on spaces; a run matches when every word is in its search text. The text holds
the run id, the state, the run type, and the start time in UTC and in Sydney time, in the forms
a person types: 2026-10-26, 26/10/2026, 26 Oct, Mon, 14:11.
"""
from __future__ import annotations

from datetime import datetime, timezone

try:
    from zoneinfo import ZoneInfo

    SYDNEY = ZoneInfo("Australia/Sydney")
except Exception:
    SYDNEY = None


def run_type(options: dict) -> str:
    """'scrape + score' when the run scrapes cards; 'score only' when it only packs and scores."""
    return "scrape + score" if options.get("categories") else "score only"


def _forms(d: datetime) -> list[str]:
    """2026-10-26 14:11, 26/10/2026, 26/10, Mon 26 Oct 2026, Monday October (no platform-only strftime codes)."""
    return [d.strftime("%Y-%m-%d %H:%M"), f"{d.day:02d}/{d.month:02d}/{d.year}", f"{d.day}/{d.month}",
            f"{d.strftime('%a')} {d.day} {d.strftime('%b')} {d.year}", d.strftime("%A %B")]


def search_text(run_id: str, state: str, options: dict, started_at: str) -> str:
    parts = [run_id, state, run_type(options)]
    try:
        start = datetime.fromisoformat(started_at)
    except (TypeError, ValueError):
        start = None
    if start is not None:
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        parts += _forms(start.astimezone(timezone.utc))
        if SYDNEY is not None:
            parts += _forms(start.astimezone(SYDNEY))
    return " ".join(parts).lower()


def matches(query: str, run_id: str, state: str, options: dict, started_at: str) -> bool:
    words = query.lower().split()
    if not words:
        return True
    text = search_text(run_id, state, options, started_at)
    return all(w in text for w in words)
