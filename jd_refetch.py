#!/usr/bin/env python3
"""
Fetch again the ads that were saved with no usable description.

Why: a board can refuse or time out the detail request for one ad (LinkedIn answers HTTP 429 to a fast
run of requests; Seek can load the page without the ad text). The scrape saves the card anyway and the
ref_id joins the "seen" list, so no later scrape asks for the ad again. This module closes that gap.

    python job_scraper.py --refetch-missing-jd            # only this, no search
    python job_scraper.py --refetch-missing-jd --retry-gave-up
    python pipeline.py run-all                            # runs it after the scrape step

Rules:
- Missing = fewer than job_db.MIN_JD_CHARS characters (null, empty, or too short).
- Each ad gets at most job_db.MAX_JD_ATTEMPTS attempts. After that its state is "gave_up" and it is only
  tried again with --retry-gave-up.
- Between two attempts on one ad the wait doubles: JD_BACKOFF_MINUTES * 2**(attempts - 1).
- One run asks each ad once. A board that blocks (403/429) JD_BLOCK_LIMIT times in a row is left alone for
  the rest of the run; its ads keep their attempts and are tried in the next run.
- A board with no detail fetcher here (Indeed, eFinancialCareers, Glassdoor) is counted as "unsupported" and its
  ads give up at once (last_error "no_fetcher:<board>"), so scoring does not hold them back.
"""
from __future__ import annotations

import os
import random
import time
from collections import Counter
from dataclasses import dataclass
from typing import Callable

from job_db import MAX_JD_ATTEMPTS, MIN_JD_CHARS, JobDB, normalize_cluster

JD_BLOCK_LIMIT = 3
PAUSE_BETWEEN_FETCHES_S = 2.0


@dataclass
class Fetched:
    """The outcome of one detail request. text is "" unless the board gave the ad."""
    text: str = ""
    error: str | None = None
    blocked: bool = False
    gone: bool = False


Fetcher = Callable[[dict], Fetched]


def _env_float(name: str, default: float) -> float:
    try:
        return max(0.0, float(os.environ.get(name, default)))
    except ValueError:
        return default


def default_fetchers(headless: bool = True):
    """({cluster: fetcher}, close). The Seek fetcher opens one browser, and only when it is first used."""
    import job_scraper

    state: dict = {}

    def linkedin(row: dict) -> Fetched:
        job_id = job_scraper.linkedin_job_id(row.get("link") or "") or row.get("ref_id")
        return job_scraper.linkedin_fetch(str(job_id)) if job_id else Fetched(error="no_job_id")

    def seek(row: dict) -> Fetched:
        if "page" not in state:
            from playwright.sync_api import sync_playwright

            state["pw"] = sync_playwright().start()
            state["browser"] = state["pw"].chromium.launch(
                headless=headless, args=["--disable-blink-features=AutomationControlled"])
            state["page"] = state["browser"].new_context(
                user_agent=job_scraper.HEADERS["User-Agent"], locale="en-AU").new_page()
        return job_scraper.seek_fetch(state["page"], row.get("link") or "")

    def close() -> None:
        for key in ("browser", "pw"):
            try:
                if key in state:
                    getattr(state[key], "close" if key == "browser" else "stop")()
            except Exception:
                pass

    return {"linkedin": linkedin, "seek": seek}, close


def refetch_missing(
    db: JobDB,
    fetchers: dict[str, Fetcher],
    *,
    source: str | None = None,
    limit: int = 0,
    max_attempts: int = MAX_JD_ATTEMPTS,
    retry_gave_up: bool = False,
    now: str | None = None,
    sleep: Callable[[float], None] = time.sleep,
    pause: float | None = None,
    log: Callable[[str], None] = print,
) -> dict:
    """Try every ad that has no usable description once. Returns the summary that was also logged.

    summary: {"candidates", "tried", "succeeded", "failed", "gave_up", "unsupported", "skipped_blocked",
              "by_source": {source: {"tried", "ok", "failed"}}, "errors": {error: n}, "still_missing"}
    """
    pause = _env_float("JD_FETCH_PAUSE_S", PAUSE_BETWEEN_FETCHES_S) if pause is None else pause
    reset = db.jd_reset_gave_up() if retry_gave_up else 0
    if reset:
        log(f"[jd-refetch] {reset} ad(s) that gave up are pending again")
    rows = db.jd_missing_rows(source=source, now=now, max_attempts=max_attempts, limit=limit)
    out = {"candidates": len(rows), "tried": 0, "succeeded": 0, "failed": 0, "gave_up": 0, "unsupported": 0,
           "skipped_blocked": 0, "by_source": {}, "errors": {}, "still_missing": 0}
    errors: Counter = Counter()
    in_a_row: Counter = Counter()
    cut_off: set[str] = set()
    for row in rows:
        board = row.get("cluster") or normalize_cluster(row.get("source") or "")
        per = out["by_source"].setdefault(row.get("source") or board, {"tried": 0, "ok": 0, "failed": 0})
        fetch = fetchers.get(board)
        if fetch is None:
            db.jd_record_failure(row["base_url"], row["ref_id"], f"no_fetcher:{board}", give_up=True, max_attempts=max_attempts)
            out["unsupported"] += 1
            out["gave_up"] += 1
            errors[f"no_fetcher:{board}"] += 1
            continue
        if board in cut_off:
            out["skipped_blocked"] += 1
            continue
        try:
            got = fetch(row)
        except Exception as e:
            got = Fetched(error=f"{type(e).__name__}: {str(e)[:120]}")
        out["tried"] += 1
        per["tried"] += 1
        key = (row["base_url"], row["ref_id"])
        if got.text.strip():
            in_a_row[board] = 0
            db.jd_record_success(*key, got.text)
            out["succeeded"] += 1
            per["ok"] += 1
            log(f"[jd-refetch] OK     {board} {row['ref_id']} {len(got.text.strip())} chars  {row.get('title')}")
        else:
            error = got.error or "empty_description"
            state = db.jd_record_failure(*key, error, give_up=got.gone, max_attempts=max_attempts)
            out["failed"] += 1
            per["failed"] += 1
            errors[error] += 1
            if state == "gave_up":
                out["gave_up"] += 1
            in_a_row[board] = in_a_row[board] + 1 if got.blocked else 0
            log(f"[jd-refetch] FAIL   {board} {row['ref_id']} {error} -> {state}  {row.get('title')}")
            if in_a_row[board] >= JD_BLOCK_LIMIT:
                cut_off.add(board)
                log(f"[jd-refetch] {board} blocked {in_a_row[board]} times in a row; leaving it for the next session")
        sleep(pause * random.uniform(0.75, 1.25))
    out["errors"] = dict(errors)
    out["still_missing"] = db.jd_summary()["missing"]
    log(summary_line(out))
    return out


def summary_line(s: dict) -> str:
    why = ", ".join(f"{k} x{v}" for k, v in sorted(s["errors"].items(), key=lambda kv: -kv[1])) or "none"
    return (f"[jd-refetch] {s['candidates']} ad(s) without a description: tried {s['tried']}, got the text for {s['succeeded']}, "
            f"failed {s['failed']} ({s['gave_up']} gave up), unsupported board {s['unsupported']}, "
            f"left for later (board blocked) {s['skipped_blocked']}. Still missing: {s['still_missing']}. Why: {why}")


def run(db_path, **kw) -> dict:
    """Open the database and the fetchers, refetch, close. Used by job_scraper --refetch-missing-jd and run-all."""
    headless = kw.pop("headless", True)
    fetchers = kw.pop("fetchers", None)
    close = lambda: None  # noqa: E731
    db = JobDB(db_path)
    try:
        if not db.jd_missing_rows(source=kw.get("source"), now=kw.get("now"), max_attempts=kw.get("max_attempts", MAX_JD_ATTEMPTS),
                                  limit=1) and not kw.get("retry_gave_up"):
            (kw.get("log") or print)("[jd-refetch] no ad is waiting for a description")
            return {"candidates": 0, "tried": 0, "succeeded": 0, "failed": 0, "gave_up": 0, "unsupported": 0, "skipped_blocked": 0,
                    "by_source": {}, "errors": {}, "still_missing": db.jd_summary()["missing"]}
        if fetchers is None:
            fetchers, close = default_fetchers(headless=headless)
        return refetch_missing(db, fetchers, **kw)
    finally:
        close()
        db.close()
