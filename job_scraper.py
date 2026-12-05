#!/usr/bin/env python3
"""
Multi-source job scraper + SQLite registry.

Workflow per cluster (linkedin / seek / efinancialcareers / indeed; glassdoor is off by default, see DEFAULT_BOARDS):
  1. Load verification list = all ref_ids already in jobs.sqlite for that cluster
  2. Scrape search results
  3. If ref_id is already on the list -> skip (do not fetch JD, do not insert)
  4. If ref_id is new -> fetch description, INSERT with status="New"
  5. A new ad whose description could not be fetched is still inserted, with a jd_fetch row that holds
     the error. jd_refetch.py asks for it again (python job_scraper.py --refetch-missing-jd; run-all does it after the scrape).

Requires job_db.py in the same folder.
"""

import argparse
import html
import json
import os
import random
import re
import sqlite3
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from jd_refetch import Fetched
from job_db import MIN_JD_CHARS, JobDB, SoftDuplicateError, load_local_env, normalize_cluster, parse_job_identity, resolve_db_path
from scrape_pool import Blocked, DBWriter, Task, env_int, run_tasks
import threading

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

EFC_SEARCH_API = "https://job-search-ui.efinancialcareers.com/v1/efc/jobs/search"
EFC_ORIGIN = "https://www.efinancialcareers.com.au"
INDEED_ORIGIN = "https://au.indeed.com"
GLASSDOOR_ORIGIN = "https://www.glassdoor.com.au"
GLASSDOOR_SYDNEY_ID = 2235932

COMMITS: Counter = Counter()
COMMITS_BY_QUERY: dict[str, Counter] = {}
JSON_PATH = "exports/snapshots/jobs_new.json"
LOG_DIR = Path("logs")
BOARDS = ("linkedin", "seek", "efinancialcareers", "indeed", "glassdoor")
DEFAULT_BOARDS = ("linkedin", "seek", "efinancialcareers", "indeed")

FILTER_DAYS = 30
FILTER_SALARY_MIN = 160_000
FILTER_SALARY_MAX = 250_000
FILTER_PERM_FULLTIME = True
SEARCH_LIMIT = 50

PAUSE_AFTER_PAGE_S = 2.5
PAUSE_BETWEEN_JD_S = 1.4
PAUSE_BETWEEN_QUERIES_S = 16.0
SCROLL_ROUNDS = 8

KEYWORD_CLUSTERS = {
    "ANZSCO 224712": [
        {"query": "organisation and methods", "lane": "methods_224712"},
        {"query": "organization and methods", "lane": "methods_224712"},
        {"query": "procedures analyst", "lane": "methods_224712"},
        {"query": "methods and procedures", "lane": "methods_224712"},
        {"query": "process improvement", "lane": "process_methods"},
        {"query": "business process improvement", "lane": "process_methods"},
        {"query": "process excellence", "lane": "process_methods"},
        {"query": "operational excellence", "lane": "process_methods"},
        {"query": "continuous process improvement", "lane": "process_methods"},
        {"query": "continuous improvement", "lane": "process_methods"},
        {"query": "continuous improvement manager", "lane": "process_methods"},
        {"query": "process re-engineering", "lane": "process_methods"},
        {"query": "operating procedures", "lane": "procedures"},
        {"query": "procedure manuals", "lane": "procedures"},
        {"query": "work study methods", "lane": "procedures"},
        {"query": "work design", "lane": "procedures"},
        {"query": "change management facilitator", "lane": "specialisation"},
        {"query": "quality auditor", "lane": "specialisation"},
        {"query": "business improvement", "lane": "business_improvement"},
        {"query": "business improvement manager", "lane": "business_improvement"},
        {"query": "business optimisation", "lane": "business_improvement"},
        {"query": "business optimization", "lane": "business_improvement"},
        {"query": "service improvement", "lane": "business_improvement"},
        {"query": "operating model", "lane": "operating_model"},
        {"query": "target operating model", "lane": "operating_model"},
        {"query": "operating model improvement", "lane": "operating_model"},
        {"query": "ways of working", "lane": "operating_model"},
    ],
    "AI Enablement": [
        {"query": "AI Enablement", "lane": "AI Enablement"},
        {"query": "Forward Deployed Engineer", "lane": "AI Enablement"},
        {"query": "Forward Deployed", "lane": "AI Enablement"},
        {"query": "AI Product Manager", "lane": "AI Enablement"},
        {"query": "AI Solutions Architect", "lane": "AI Enablement"},
        {"query": "Applied AI Engineer", "lane": "AI Enablement"},
        {"query": "AI Consultant", "lane": "AI Enablement"},
        {"query": "AI Business Analyst", "lane": "AI Enablement"},
        {"query": "Agentic Workflows", "lane": "AI Enablement"},
        {"query": "AI Automation", "lane": "AI Enablement"},
        {"query": "Intelligent Automation", "lane": "AI Enablement"},
        {"query": "Enterprise AI", "lane": "AI Enablement"},
        {"query": "Low Code AI", "lane": "AI Enablement"},
        {"query": "AI Transformation", "lane": "AI Enablement"},
        {"query": "LLM Integration", "lane": "AI Enablement"},
        {"query": "Senior AI Builder", "lane": "AI Enablement"},
        {"query": "AI Agents", "lane": "AI Enablement"},
        {"query": "Prompt Engineering", "lane": "AI Enablement"},
        {"query": "AI Implementation", "lane": "AI Enablement"},
        {"query": "Cognitive Automation", "lane": "AI Enablement"},
        {"query": "AI Lead", "lane": "AI Enablement"},
        {"query": "Head of AI", "lane": "AI Enablement"},
        {"query": "AI Program Manager", "lane": "AI Enablement"},
        {"query": "AI Adoption", "lane": "AI Enablement"},
        {"query": "AI Strategy", "lane": "AI Enablement"},
        {"query": "AI Delivery Lead", "lane": "AI Enablement"},
        {"query": "GenAI", "lane": "AI Enablement"},
        {"query": "Copilot Studio", "lane": "AI Enablement"}
        ],
}
ACTIVE_WEEK = "ANZSCO 224712"
WEEK_ALIASES = {
    "methods": "ANZSCO 224712",
    "core": "ANZSCO 224712",
    "224712": "ANZSCO 224712",
    "anzsco 224712": "ANZSCO 224712",
    "a": "ANZSCO 224712",
    "c": "ANZSCO 224712",
    "overflow": "AI Enablement",
    "b": "AI Enablement",
    "ai enablement": "AI Enablement",
    "banks": "banks",
    "bank": "banks",
}

BANK_DATE_RANGE = 31
BANK_SALARY_MIN = 150_000
BANK_SALARY_MAX = 250_000
BANKS_PATH = Path(__file__).resolve().parent / "database" / "banks_sydney.json"


def load_sydney_banks() -> list[dict]:
    raw = json.loads(BANKS_PATH.read_text(encoding="utf-8"))
    banks = []
    for row in raw:
        name = (row.get("name") or "").strip()
        slug = (row.get("seek_slug") or "").strip()
        match = (row.get("indeed_match") or name).strip()
        if not name or not slug:
            continue
        banks.append(
            {
                "query": name,
                "lane": "bank_employer",
                "seek_slug": slug,
                "indeed_match": match,
                "tier": row.get("tier") or "",
                "search_mode": "banks",
            }
        )
    return banks


KEYWORD_CLUSTERS["banks"] = load_sydney_banks()
WEEK_CHOICES = sorted(set(list(KEYWORD_CLUSTERS) + list(WEEK_ALIASES)))


def card_slug(week: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", week.lower()).strip("_")


def _now_local() -> datetime:
    return datetime.now().astimezone()


def _fmt_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m {s:02d}s"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"


def _progress_bar(pct: float, width: int = 28) -> str:
    pct = min(100.0, max(0.0, pct))
    filled = int(round(width * pct / 100.0))
    filled = min(width, max(0, filled))
    return "[" + "#" * filled + "-" * (width - filled) + "]"


class TeeStream:
    """Mirror stdout to a log file without swallowing the terminal."""

    def __init__(self, *streams):
        self.streams = streams

    def write(self, data):
        for stream in self.streams:
            try:
                stream.write(data)
                stream.flush()
            except Exception:
                pass
        return len(data) if data else 0

    def flush(self):
        for stream in self.streams:
            try:
                stream.flush()
            except Exception:
                pass

    def isatty(self):
        return False


class ScrapeProgress:
    def __init__(self, queries: list[dict], boards: list[str], week: str, limit: int):
        self.queries = queries
        self.boards = boards
        self.week = week
        self.limit = limit
        self.started = _now_local()
        self.started_mono = time.monotonic()
        self.keyword_i = 0
        self.board_i = 0
        self.completed = 0
        self.steps = max(1, len(queries) * len(boards))
        self.new_jobs = 0
        self.failures: list[str] = []
        stamp = self.started.strftime("%Y%m%d_%H%M%S")
        card = card_slug(week)
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        self.log_path = LOG_DIR / f"scrape_{stamp}_{card}.log"
        self.latest_path = LOG_DIR / "scrape_latest.log"
        self.progress_path = LOG_DIR / f"scrape_progress_{card}.json"
        self._fh = open(self.log_path, "w", encoding="utf-8")
        self._orig_stdout = sys.stdout
        sys.stdout = TeeStream(self._orig_stdout, self._fh)

    def close(self) -> None:
        try:
            sys.stdout = self._orig_stdout
        except Exception:
            pass
        try:
            self._fh.flush()
            self._fh.close()
        except Exception:
            pass
        try:
            self.latest_path.write_text(
                self.log_path.read_text(encoding="utf-8"), encoding="utf-8"
            )
        except Exception:
            pass

    def elapsed(self) -> float:
        return time.monotonic() - self.started_mono

    def snapshot(self, *, query: str = "", lane: str = "", board: str = "", phase: str = "") -> dict:
        elapsed = self.elapsed()
        pct = 100.0 * self.completed / self.steps
        eta = 0.0
        if self.completed > 0 and self.completed < self.steps:
            eta = (elapsed / self.completed) * (self.steps - self.completed)
        return {
            "phase": phase,
            "started_at": self.started.isoformat(timespec="seconds"),
            "now": _now_local().isoformat(timespec="seconds"),
            "elapsed_s": round(elapsed, 1),
            "elapsed": _fmt_duration(elapsed),
            "eta_s": round(eta, 1),
            "eta": _fmt_duration(eta) if self.completed and self.completed < self.steps else "—",
            "pct": round(pct, 1),
            "step": self.completed,
            "steps": self.steps,
            "keyword_i": self.keyword_i,
            "keyword_n": len(self.queries),
            "query": query,
            "lane": lane,
            "board": board,
            "board_i": self.board_i,
            "board_n": len(self.boards),
            "new_jobs": self.new_jobs,
            "failures": list(self.failures),
            "week": self.week,
            "limit": self.limit,
            "log_file": str(self.log_path),
        }

    def persist(self, payload: dict) -> None:
        try:
            self.progress_path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except Exception:
            pass

    def emit(self, payload: dict) -> None:
        self.persist(payload)
        bar = _progress_bar(payload["pct"])
        print(
            f"PROGRESS {bar} {payload['step']}/{payload['steps']} {payload['pct']:.1f}%  "
            f"elapsed {payload['elapsed']}  eta {payload['eta']}  "
            f"keyword {payload['keyword_i']}/{payload['keyword_n']} {payload['query']!r}  "
            f"board {payload['board_i']}/{payload['board_n']} {payload['board']}  "
            f"new={payload['new_jobs']}"
        )
        print(f"PROGRESS_JSON {json.dumps(payload, ensure_ascii=False)}", flush=True)

    def start_run(self) -> None:
        print(f"Scrape log: {self.log_path.resolve()}")
        print(f"Started:    {self.started.isoformat(timespec='seconds')}")
        self.emit(self.snapshot(phase="start"))

    def start_keyword(self, index: int, query: str, lane: str) -> None:
        self.keyword_i = index
        self.board_i = 0
        print(
            f"\n========== keyword {index}/{len(self.queries)}  "
            f"lane={lane}  q={query!r}  "
            f"elapsed {_fmt_duration(self.elapsed())} =========="
        )
        self.emit(self.snapshot(query=query, lane=lane, phase="keyword_start"))

    def start_board(self, board_index: int, board: str, query: str, lane: str) -> None:
        self.board_i = board_index
        print(
            f"-- board {board_index}/{len(self.boards)} {board}  "
            f"keyword {self.keyword_i}/{len(self.queries)} {query!r}  "
            f"elapsed {_fmt_duration(self.elapsed())}"
        )
        self.emit(self.snapshot(query=query, lane=lane, board=board, phase="board_start"))

    def finish_board(self, board: str, query: str, lane: str, added: int, failed: str | None = None) -> None:
        self.completed += 1
        self.new_jobs += max(0, added)
        if failed:
            self.failures.append(f"{board} / {query}: {failed}")
        self.emit(self.snapshot(query=query, lane=lane, board=board, phase="board_done"))

    def finish_run(self, extra: dict | None = None) -> None:
        payload = self.snapshot(phase="done")
        payload["pct"] = 100.0
        payload["step"] = self.steps
        payload["eta"] = "0s"
        payload["eta_s"] = 0
        if extra:
            payload.update(extra)
        self.emit(payload)
        print(
            f"Finished:   {_now_local().isoformat(timespec='seconds')}  "
            f"elapsed {payload['elapsed']}  new={self.new_jobs}  "
            f"failures={len(self.failures)}"
        )


def _clean_html(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", "\n", raw)
    text = html.unescape(text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _pause(seconds: float, label: str = "") -> None:
    if seconds <= 0:
        return
    wait = seconds * random.uniform(0.75, 1.25)
    if label:
        print(f"  ... {wait:.1f}s {label}")
    time.sleep(wait)


def _scroll_until(page, locator_css: str, want: int) -> list:
    last = -1
    for _ in range(SCROLL_ROUNDS):
        n = page.locator(locator_css).count()
        if n >= want or n == last:
            break
        last = n
        page.mouse.wheel(0, 2200)
        _pause(PAUSE_AFTER_PAGE_S)
    return page.locator(locator_css).all()


def _stamp_search(job: dict, keyword: str, lane: str, search_mode: str = "methods") -> dict:
    job["keyword"] = keyword
    job["lane"] = lane
    job["search_mode"] = search_mode
    return job


_COUNT_LOCK = threading.Lock()
BLOCK_STATUSES = (403, 429)


def _check_blocked(board: str, status) -> None:
    """403/429 means the board refused us: the pool backs off and, if it repeats, stops asking."""
    if status in BLOCK_STATUSES:
        raise Blocked(board, status)


def _count_commit(job: dict, outcome: str) -> None:
    with _COUNT_LOCK:
        COMMITS[outcome] += 1
        COMMITS_BY_QUERY.setdefault(job.get("keyword") or "?", Counter())[outcome] += 1


def _commit_new(db: JobDB, job: dict, seen: set, jd_error: str | None = None) -> None:
    """Insert a new ad. jd_error says why its description is missing; it starts the ad's re-fetch record."""
    ref_id, base_url = parse_job_identity(job.get("link") or "", job.get("source") or "")
    if ref_id and base_url and db.exists(base_url, ref_id):
        db.touch(base_url, ref_id)
        seen.add(ref_id)
        result = db.refresh_description(base_url, ref_id, job.get("description"))
        print(f"[{job.get('source')}] REFETCH {result} ref_id={ref_id} chars={len(job.get('description') or '')}  "
              f"{job.get('title')}")
        _count_commit(job, "refetch")
        return
    try:
        db.register(job, status="New")
    except sqlite3.IntegrityError:
        if ref_id:
            seen.add(ref_id)
        print(f"[{job.get('source')}] SKIP inserted by a parallel card ref_id={ref_id}  {job.get('title')}")
        _count_commit(job, "parallel_dupe")
        return
    except SoftDuplicateError as e:
        existing = e.existing
        db.touch(existing["base_url"], existing["ref_id"])
        if ref_id:
            seen.add(ref_id)
        print(
            f"[{job.get('source')}] SKIP soft-dupe of {existing.get('cluster')} "
            f"ref_id={existing.get('ref_id')} status={existing.get('status')}  "
            f"{job.get('title')} @ {job.get('company')}"
        )
        _count_commit(job, "soft_dupe")
        return
    _count_commit(job, "inserted")
    if ref_id:
        seen.add(ref_id)
    if ref_id and base_url and len((job.get("description") or "").strip()) < MIN_JD_CHARS:
        db.jd_record_failure(base_url, ref_id, jd_error or "empty_description")
        _count_commit(job, "no_description")
        print(f"[{job.get('source')}] NO DESCRIPTION ref_id={ref_id} ({jd_error or 'empty_description'}); "
              f"the re-fetch tries it again")
    print(
        f"[{job.get('source')}] NEW  lane={job.get('lane')}  q={job.get('keyword')!r}  "
        f"ref_id={ref_id}  {job.get('title')} @ {job.get('company')}"
    )


def _skip_known(db: JobDB, source: str, link: str, title: str, seen: set) -> bool:
    ref_id, base_url = parse_job_identity(link, source)
    if ref_id and ref_id in seen:
        status = "?"
        try:
            hits = db.find_by_ref_id(ref_id, cluster=normalize_cluster(source))
            if hits:
                status = hits[0].get("status") or "?"
        except Exception:
            pass
        if base_url:
            db.touch(base_url, ref_id)
        print(f"[{source}] SKIP existing status={status} ref_id={ref_id}  {title}")
        return True
    return False


def linkedin_job_id(link: str) -> str | None:
    match = re.search(r"-(\d+)\?", link) or re.search(r"/view/.*?(\d+)", link)
    return match.group(1) if match else None


LINKEDIN_BLOCK_STATUSES = (403, 429, 999)


def linkedin_fetch(job_id: str, retries: int = 2, backoff: float | None = None, sleep=time.sleep, get=None) -> Fetched:
    """The full ad from LinkedIn's public guest endpoint, with the reason when there is none.

    LinkedIn answers HTTP 429 to a fast run of requests (the cause of the empty ads in the 24-26 Oct 2026 runs).
    A 429, a 5xx, or a timeout is asked again after backoff * 2**n seconds (default 4s, JD_FETCH_BACKOFF_S;
    Retry-After wins when it is longer, up to 60s). 404 and 410 mean the ad is gone: no retry.
    """
    get = get or requests.get
    if backoff is None:
        try:
            backoff = float(os.environ.get("JD_FETCH_BACKOFF_S", 4))
        except ValueError:
            backoff = 4.0
    url = f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
    result = Fetched(error="no_attempt")
    for n in range(retries + 1):
        wait = backoff * 2 ** n
        try:
            resp = get(url, headers=HEADERS, timeout=10)
        except requests.Timeout:
            result = Fetched(error="timeout")
        except requests.RequestException as e:
            result = Fetched(error=f"network:{type(e).__name__}")
        else:
            code = resp.status_code
            if code == 200:
                div = BeautifulSoup(resp.text, "html.parser").find("div", class_="show-more-less-html__markup")
                text = div.get_text(separator="\n", strip=True) if div else ""
                return Fetched(text=text) if text else Fetched(error="no_description_div")
            if code in (404, 410):
                return Fetched(error=f"http_{code}", gone=True)
            result = Fetched(error=f"http_{code}", blocked=code in LINKEDIN_BLOCK_STATUSES)
            retry_after = str(getattr(resp, "headers", {}).get("Retry-After", ""))
            if retry_after.isdigit():
                wait = max(wait, min(float(retry_after), 60.0))
            if code < 500 and code not in LINKEDIN_BLOCK_STATUSES:
                return result
        if n < retries:
            sleep(wait)
    return result


def linkedin_description(job_id: str) -> str:
    """The full ad from LinkedIn's public guest endpoint. "" when it does not answer."""
    return linkedin_fetch(job_id).text


def seek_fetch(page, link: str) -> Fetched:
    """The full ad from a Seek job page, with the reason when there is none."""
    try:
        response = page.goto(link, wait_until="domcontentloaded", timeout=20000)
        status = getattr(response, "status", None)
        if status in BLOCK_STATUSES:
            return Fetched(error=f"http_{status}", blocked=True)
        if status in (404, 410):
            return Fetched(error=f"http_{status}", gone=True)
        time.sleep(1.5)
        desc = page.locator('div[data-automation="jobAdDetails"]')
        if desc.count() == 0:
            try:
                desc.first.wait_for(timeout=6000)
            except Exception:
                return Fetched(error="no_description_div")
        text = desc.first.inner_text().strip()
        return Fetched(text=text) if text else Fetched(error="empty_description_div")
    except Exception as e:
        name = type(e).__name__
        return Fetched(error="timeout" if "Timeout" in name else f"{name}: {str(e)[:80]}")


def scrape_linkedin(page, db: JobDB, seen: set, keyword="Java Developer", location="Sydney", limit=SEARCH_LIMIT, lane=""):
    print("\n--- Cluster: linkedin ---")
    print(f"[LinkedIn] verification list size: {len(seen)}")

    seconds = FILTER_DAYS * 24 * 60 * 60
    url = (
        "https://www.linkedin.com/jobs/search"
        f"?keywords={keyword.replace(' ', '%20')}"
        f"&location={location.replace(' ', '%20')}"
        f"&f_TPR=r{seconds}"
        "&f_JT=F"
        "&f_SB2=7"
    )
    print(f"[LinkedIn] q={keyword!r}  filters: last {FILTER_DAYS}d, full-time, ${FILTER_SALARY_MIN:,}+ (no max bucket)  cap={limit}")
    response = page.goto(url, wait_until="domcontentloaded")
    _check_blocked("linkedin", getattr(response, "status", None))
    _pause(PAUSE_AFTER_PAGE_S, "linkedin results paint")

    cards = _scroll_until(page, "ul.jobs-search__results-list > li", limit)
    print(f"[LinkedIn] cards on page: {len(cards)}")
    results = []
    blocked_in_a_row = 0

    for card in cards[:limit]:
        try:
            title = card.locator("h3.base-search-card__title").inner_text().strip()
            company = card.locator("h4.base-search-card__subtitle").inner_text().strip()
            loc = card.locator("span.job-search-card__location").inner_text().strip()
            link = card.locator("a.base-card__full-link").get_attribute("href") or ""
            posted_hint = ""
            if card.locator("time").count() > 0:
                posted_hint = card.locator("time").first.get_attribute("datetime") or card.locator("time").first.inner_text().strip()

            if _skip_known(db, "LinkedIn", link, title, seen):
                continue

            job_id = linkedin_job_id(link)
            if not job_id:
                got = Fetched(error="no_job_id")
            elif blocked_in_a_row >= 3:
                got = Fetched(error="deferred_after_blocks")
            else:
                got = linkedin_fetch(job_id)
                blocked_in_a_row = blocked_in_a_row + 1 if got.blocked else 0
            desc = got.text

            job = _stamp_search(
                {
                    "source": "LinkedIn",
                    "title": title,
                    "company": company,
                    "location": loc,
                    "link": link,
                    "description": desc,
                    "employment_type": "Full time",
                    "position_type": "Permanent",
                    "posted_at": posted_hint,
                },
                keyword=keyword,
                lane=lane,
            )
            _commit_new(db, job, seen, jd_error=got.error)
            results.append(job)
            _pause(PAUSE_BETWEEN_JD_S)
        except Exception as e:
            print(f"[LinkedIn] card error: {e}")
            continue

    return results


def scrape_seek(
    page,
    db: JobDB,
    seen: set,
    keyword="Java Developer",
    location="Sydney NSW",
    limit=SEARCH_LIMIT,
    lane="",
    company_slug: str | None = None,
    search_mode: str = "methods",
):
    print("\n--- Cluster: seek ---")
    print(f"[Seek] verification list size: {len(seen)}")

    if company_slug:
        search_url = (
            f"https://au.seek.com/{company_slug}-jobs/in-All-Sydney-NSW/full-time/at-this-company"
            f"?daterange={BANK_DATE_RANGE}"
            f"&salaryrange={BANK_SALARY_MIN}-{BANK_SALARY_MAX}"
            f"&salarytype=annual"
        )
        print(
            f"[Seek] company={company_slug!r}  filters: last {BANK_DATE_RANGE}d, full-time, "
            f"at-this-company, All Sydney NSW, ${BANK_SALARY_MIN:,}–${BANK_SALARY_MAX:,}  cap={limit}"
        )
    else:
        clean_keyword = keyword.lower().replace(" ", "-")
        clean_location = location.lower().replace(" ", "-")
        search_url = (
            f"https://www.seek.com.au/{clean_keyword}-jobs/in-{clean_location}"
            f"?daterange={FILTER_DAYS}"
            f"&worktype=242"
            f"&salaryrange={FILTER_SALARY_MIN}-{FILTER_SALARY_MAX}"
            f"&salarytype=annual"
        )
        print(
            f"[Seek] q={keyword!r}  filters: last {FILTER_DAYS}d, full-time, "
            f"${FILTER_SALARY_MIN:,}–${FILTER_SALARY_MAX:,}  cap={limit}"
        )

    response = page.goto(search_url, wait_until="domcontentloaded")
    _check_blocked("seek", getattr(response, "status", None))
    _pause(PAUSE_AFTER_PAGE_S, "seek results paint")

    cards = _scroll_until(page, 'article[data-automation="normalJob"]', limit)
    print(f"[Seek] cards on page: {len(cards)}")
    queue = []

    for card in cards[:limit]:
        try:
            title_elem = card.locator('a[data-automation="jobTitle"]')
            title = title_elem.inner_text().strip()
            rel_link = title_elem.get_attribute("href") or ""
            link = f"https://www.seek.com.au{rel_link.split('?')[0]}"

            if _skip_known(db, "Seek", link, title, seen):
                continue

            company = "Not specified"
            if card.locator('a[data-automation="jobCompany"]').count() > 0:
                company = card.locator("a[data-automation='jobCompany']").inner_text().strip()

            loc = location
            if card.locator('a[data-automation="jobLocation"]').count() > 0:
                loc = card.locator("a[data-automation='jobLocation']").inner_text().strip()

            queue.append(
                _stamp_search(
                    {
                        "source": "Seek",
                        "title": title,
                        "company": company,
                        "location": loc,
                        "link": link,
                        "employment_type": "Full time",
                        "position_type": "Permanent",
                    },
                    keyword=keyword,
                    lane=lane,
                    search_mode=search_mode,
                )
            )
        except Exception as e:
            print(f"[Seek] card error: {e}")
            continue

    results = []
    for item in queue:
        print(f"[Seek] Fetching full JD: {item['title']} @ {item['company']}")
        got = seek_fetch(page, item["link"])
        item["description"] = got.text
        if got.error:
            print(f"[Seek] Failed to get JD for {item['link']}: {got.error}")

        _commit_new(db, item, seen, jd_error=got.error)
        results.append(item)
        _pause(PAUSE_BETWEEN_JD_S)

    return results


def scrape_efinancialcareers(page, db: JobDB, seen: set, keyword="Java Developer", location="Sydney", limit=SEARCH_LIMIT, lane=""):
    print("\n--- Cluster: efinancialcareers ---")
    print(f"[eFC] verification list size: {len(seen)}")

    loc = location.strip()
    if loc.lower() in {"sydney", "sydney nsw"}:
        loc = "Sydney, Australia"
    elif "australia" not in loc.lower():
        loc = f"{loc}, Australia"

    params = {
        "q": keyword,
        "location": loc,
        "countryCode2": "AU",
        "page": 1,
        "pageSize": max(int(limit), 5),
        "currencyCode": "AUD",
        "culture": "en",
        "includeUnspecifiedSalary": "true",
        "includeRemote": "false",
        "filters.employmentType": "FULL_TIME",
        "filters.positionType": "PERMANENT",
        "filters.minSalary": str(FILTER_SALARY_MIN),
        "filters.maxSalary": str(FILTER_SALARY_MAX),
    }
    print(
        f"[eFC] q={keyword!r}  API filters: permanent + full-time + "
        f"${FILTER_SALARY_MIN:,}–${FILTER_SALARY_MAX:,}  cap={limit}"
    )
    headers = {
        **HEADERS,
        "Accept": "application/json",
        "Origin": EFC_ORIGIN,
        "Referer": f"{EFC_ORIGIN}/",
    }

    results = []
    try:
        resp = requests.get(EFC_SEARCH_API, params=params, headers=headers, timeout=15)
        _check_blocked("efinancialcareers", resp.status_code)
        resp.raise_for_status()
        payload = resp.json()
    except Blocked:
        raise
    except Exception as e:
        print(f"[eFC] API request failed: {e}")
        return results

    jobs = payload.get("data") or []
    total = (payload.get("meta") or {}).get("totalResults")
    print(f"[eFC] API returned {len(jobs)} jobs (totalResults={total})")

    kept = 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=FILTER_DAYS)

    for j in jobs:
        title = (j.get("title") or "").strip()
        company = (
            j.get("companyName")
            or j.get("fullCompanyName")
            or j.get("clientBrandName")
            or "Finance / Trading Firm"
        )
        job_loc = j.get("jobLocation") or {}
        if isinstance(job_loc, dict):
            loc_label = job_loc.get("displayName") or location
        else:
            loc_label = str(job_loc) or location

        rel = j.get("detailsPageUrl") or ""
        if rel.startswith("http"):
            link = rel
        elif rel:
            link = f"{EFC_ORIGIN}{rel}"
        else:
            job_id = j.get("jobId") or j.get("id") or ""
            link = f"{EFC_ORIGIN}/job/{job_id}" if job_id else EFC_ORIGIN

        posted_at = j.get("postedDate") or ""
        try:
            posted_dt = datetime.fromisoformat(str(posted_at).replace("Z", "+00:00"))
            if posted_dt < cutoff:
                print(f"[eFC] SKIP old posted_at={posted_at}  {title}")
                continue
        except Exception:
            pass

        if _skip_known(db, "eFinancialCareers", link, title, seen):
            continue

        job = _stamp_search(
            {
                "source": "eFinancialCareers",
                "title": title,
                "company": company,
                "location": loc_label,
                "link": link,
                "description": _clean_html(j.get("description") or j.get("summary") or ""),
                "employment_type": j.get("employmentType") or "Full time",
                "position_type": j.get("positionType") or "Permanent",
                "posted_at": posted_at,
                "salary": j.get("salary") or "",
                "minSalary": j.get("minSalary"),
                "maxSalary": j.get("maxSalary"),
            },
            keyword=keyword,
            lane=lane,
        )
        _commit_new(db, job, seen)
        results.append(job)
        kept += 1
        if kept >= limit:
            break

    return results


INDEED_GRAPHQL = "https://apis.indeed.com/graphql"
INDEED_API_HEADERS = {
    "content-type": "application/json",
    "accept": "application/json",
    "indeed-api-key": "161092c2017b5bbab13edb12461a62d5a833871e7cad6d9d475304573de67ac8",
    "indeed-locale": "en-AU",
    "accept-language": "en-AU,en;q=0.9",
    "user-agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6_1 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Indeed App 193.1"
    ),
    "indeed-app-info": "appv=193.1; appid=com.indeed.jobsearch; osv=16.6.1; os=ios; dtype=phone",
    "indeed-co": "AU",
}
INDEED_SEARCH_QUERY = """
query GetJobData {{
  jobSearch(
    what: "{what}"
    location: {{where: "{where}", radius: 50, radiusUnit: MILES}}
    limit: {limit}
    sort: RELEVANCE
    filters: {{
      date: {{ field: "dateOnIndeed", start: "{hours}h" }}
    }}
  ) {{
    results {{
      job {{
        key
        title
        datePublished
        description {{ html }}
        location {{ city formatted {{ short long }} }}
        employer {{ name }}
        compensation {{
          estimated {{
            currencyCode
            baseSalary {{
              unitOfWork
              range {{
                ... on Range {{ min max }}
              }}
            }}
          }}
        }}
      }}
    }}
  }}
}}
"""


def _employer_hit(company: str, match: str, name: str) -> bool:
    blob = (company or "").lower()
    tokens = [match, name]
    extras = {
        "NAB": ["National Australia Bank"],
        "Commonwealth Bank": ["CommBank", "CBA"],
        "J.P. Morgan": ["JPMorgan", "JP Morgan", "J.P.Morgan"],
        "Bank of America": ["BofA", "Merrill"],
        "Macquarie Group": ["Macquarie Bank"],
    }
    tokens.extend(extras.get(name, []))
    return any(t.lower() in blob for t in tokens if t)


def scrape_indeed(
    page,
    db: JobDB,
    seen: set,
    keyword="Java Developer",
    location="Sydney NSW",
    limit=SEARCH_LIMIT,
    lane="",
    employer_match: str | None = None,
    search_mode: str = "methods",
):
    """
    Indeed AU via mobile GraphQL. Playwright `page` is unused.
    Identity is jk. Date window = FILTER_DAYS. Failure is non-fatal.
    """
    print("\n--- Cluster: indeed ---")
    print(f"[Indeed] verification list size: {len(seen)}")
    loc = location or "Sydney NSW"
    hours = max(int(BANK_DATE_RANGE if search_mode == "banks" else FILTER_DAYS) * 24, 24)
    print(
        f"[Indeed] GraphQL q={keyword!r}  last {FILTER_DAYS}d  "
        f"${FILTER_SALARY_MIN:,}+ floor applied after fetch  cap={limit}"
    )

    results = []
    what = (keyword or "").replace('"', '\\"')
    where = loc.replace('"', '\\"')
    query = INDEED_SEARCH_QUERY.format(what=what, where=where, limit=max(int(limit), 5), hours=hours)
    try:
        resp = requests.post(
            INDEED_GRAPHQL,
            headers=INDEED_API_HEADERS,
            json={"query": query},
            timeout=20,
        )
        _check_blocked("indeed", resp.status_code)
        resp.raise_for_status()
        payload = resp.json()
    except Blocked:
        raise
    except Exception as e:
        print(f"[Indeed] GraphQL request failed: {e}")
        print("[Indeed] HTML search is Cloudflare-blocked; not falling back to au.indeed.com/jobs")
        return results

    if payload.get("errors"):
        print(f"[Indeed] GraphQL errors: {payload['errors'][:2]}")
    jobs = (((payload.get("data") or {}).get("jobSearch") or {}).get("results")) or []
    print(f"[Indeed] API returned {len(jobs)} jobs")

    kept = 0
    for row in jobs:
        j = (row or {}).get("job") or {}
        jk = (j.get("key") or "").strip()
        if not jk:
            continue
        title = (j.get("title") or "").strip()
        company = ((j.get("employer") or {}).get("name")) or "Not specified"
        if employer_match and not _employer_hit(company, employer_match, keyword):
            continue
        loc_obj = j.get("location") or {}
        formatted = loc_obj.get("formatted") or {}
        loc_label = formatted.get("long") or formatted.get("short") or loc_obj.get("city") or loc
        link = f"{INDEED_ORIGIN}/viewjob?jk={jk}"
        posted_ms = j.get("datePublished")
        posted_at = ""
        if posted_ms:
            try:
                posted_at = datetime.fromtimestamp(posted_ms / 1000, tz=timezone.utc).isoformat()
            except Exception:
                posted_at = str(posted_ms)

        if _skip_known(db, "Indeed", link, title or jk, seen):
            continue

        job = _stamp_search(
            {
                "source": "Indeed",
                "title": title or f"Indeed {jk}",
                "company": company,
                "location": loc_label,
                "link": link,
                "description": _clean_html((j.get("description") or {}).get("html") or ""),
                "employment_type": "Full time",
                "position_type": "Permanent",
                "posted_at": posted_at,
            },
            keyword=keyword,
            lane=lane,
            search_mode=search_mode,
        )
        try:
            _commit_new(db, job, seen)
            results.append(job)
            kept += 1
        except Exception as e:
            print(f"[Indeed] register failed: {e}")
        if kept >= limit:
            break

    return results




def _gd_listings(payload: dict) -> list:
    data = payload
    paths = (
        ("data", "jobListings", "jobListings"),
        ("data", "jobListings"),
        ("jobListings", "jobListings"),
        ("jobListings",),
    )
    for path in paths:
        cur = data
        ok = True
        for key in path:
            if isinstance(cur, dict) and key in cur:
                cur = cur[key]
            else:
                ok = False
                break
        if ok and isinstance(cur, list):
            return cur
    return []


def _gd_salary(header: dict) -> str:
    pay = header.get("payPeriodAdjustedPay") or {}
    p10, p90 = pay.get("p10"), pay.get("p90")
    currency = header.get("payCurrency") or "AUD"
    parts = []
    if isinstance(p10, (int, float)) and p10 > 0:
        parts.append(f"{int(p10):,}")
    if isinstance(p90, (int, float)) and p90 > 0 and p90 != p10:
        parts.append(f"{int(p90):,}")
    if not parts:
        return ""
    return f"{currency} {'–'.join(parts)}"


def _scrape_glassdoor_in_page(
    page,
    db: JobDB,
    seen: set,
    keyword="process improvement",
    location="Sydney",
    limit=SEARCH_LIMIT,
    lane="",
    search_mode: str = "methods",
):
    print("\n--- Cluster: glassdoor ---")
    print(f"[Glassdoor] verification list size: {len(seen)}")
    if search_mode == "banks":
        print("[Glassdoor] skipped — ANZSCO 224712 / AI Enablement cards only (no employer roster)")
        return []

    loc_id = GLASSDOOR_SYDNEY_ID
    loc_slug = "sydney"
    kw = (keyword or "").strip()
    kw_slug = kw.lower().replace(" ", "-")
    loc_len = len(loc_slug)
    kw_start = loc_len + 1
    kw_end = kw_start + len(kw)
    param_url = f"IL.0,{loc_len}_IC{loc_id}_KO{kw_start},{kw_end}"
    seo_slug = f"{loc_slug}-{kw_slug}-jobs"
    print(
        f"[Glassdoor] BFF q={kw!r}  Sydney IC{loc_id}  last {FILTER_DAYS}d  "
        f"salary unknown kept  cap={limit}"
    )
    payload = {
        "excludeJobListingIds": [],
        "filterParams": [
            {"filterKey": "fromAge", "values": str(FILTER_DAYS)},
            {"filterKey": "sortBy", "values": "date_desc"},
        ],
        "includeIndeedJobAttributes": True,
        "keyword": kw,
        "locationId": loc_id,
        "locationType": "CITY",
        "numJobsToShow": min(max(int(limit), 10), 30),
        "originalPageUrl": f"{GLASSDOOR_ORIGIN}/Job/{seo_slug}-SRCH_{param_url}.htm",
        "pageCursor": "",
        "pageNumber": 0,
        "pageType": "SERP",
        "parameterUrlInput": param_url,
        "queryString": "",
        "seoFriendlyUrlInput": seo_slug,
        "seoUrl": True,
    }
    results = []
    try:
        page.goto(GLASSDOOR_ORIGIN + "/", wait_until="domcontentloaded", timeout=20000)
        _pause(PAUSE_AFTER_PAGE_S, "glassdoor session")
        raw = page.evaluate(
            """async (payload) => {
                const r = await fetch('/job-search-next/bff/jobSearchResultsQuery', {
                    method: 'POST',
                    credentials: 'include',
                    headers: {'content-type': 'application/json', 'accept': 'application/json'},
                    body: JSON.stringify(payload)
                });
                const text = await r.text();
                return {status: r.status, text};
            }""",
            payload,
        )
    except Exception as e:
        print(f"[Glassdoor] session/BFF failed (non-fatal): {e}")
        return results

    status = raw.get("status") if isinstance(raw, dict) else None
    body = (raw or {}).get("text") if isinstance(raw, dict) else ""
    if status != 200 or not body or body.lstrip().startswith("<"):
        print(f"[Glassdoor] BFF blocked status={status} (non-fatal). Other boards still run.")
        _check_blocked("glassdoor", status)
        return results
    try:
        data = json.loads(body)
    except Exception as e:
        print(f"[Glassdoor] BFF JSON failed (non-fatal): {e}")
        return results

    listings = _gd_listings(data)
    print(f"[Glassdoor] cards={len(listings)}")
    kept = 0
    for jd in listings:
        if kept >= limit:
            break
        jobview = jd.get("jobview") or jd
        header = jobview.get("header") or {}
        job_data = jobview.get("job") or {}
        employer = header.get("employer") or {}
        listing_id = str(
            job_data.get("listingId")
            or header.get("jobId")
            or jd.get("jobId")
            or jd.get("listingId")
            or ""
        )
        title = header.get("jobTitleText") or job_data.get("jobTitleText") or ""
        company = (
            header.get("employerNameFromSearch")
            or employer.get("name")
            or employer.get("shortName")
            or ""
        )
        if not listing_id or not title:
            continue
        age = header.get("ageInDays")
        if isinstance(age, (int, float)) and age > FILTER_DAYS:
            continue
        loc_name = (header.get("locationName") or "").lower()
        if loc_name and not any(tok in loc_name for tok in ("sydney", "nsw", "australia", "remote")):
            print(f"[Glassdoor] SKIP location {header.get('locationName')!r}  {title}")
            continue
        link = f"{GLASSDOOR_ORIGIN}/job-listing/j?jl={listing_id}"
        if _skip_known(db, "glassdoor", link, title, seen):
            continue
        description = ""
        job_link = header.get("jobLink") or ""
        try:
            detail = page.evaluate(
                """async ({id, jobLink}) => {
                    const qs = new URLSearchParams({
                        jobListingId: id,
                        pageTypeEnum: 'SERP',
                        countryId: '4',
                    });
                    if (jobLink) qs.set('queryString', jobLink);
                    const r = await fetch('/job-listing/api/job-details?' + qs.toString(), {
                        credentials: 'include',
                        headers: {'accept': 'application/json'},
                    });
                    const text = await r.text();
                    return {status: r.status, text};
                }""",
                {"id": listing_id, "jobLink": job_link},
            )
            if isinstance(detail, dict) and detail.get("status") == 200:
                detail_json = json.loads(detail.get("text") or "{}")
                description = _clean_html(
                    detail_json.get("description")
                    or detail_json.get("jobDescription")
                    or ""
                )
        except Exception as e:
            print(f"[Glassdoor] JD fetch failed for {listing_id}: {e}")
        posted_at = ""
        if isinstance(age, (int, float)):
            posted_at = (
                datetime.now(timezone.utc) - timedelta(days=int(age))
            ).date().isoformat()
        job = _stamp_search(
            {
                "source": "glassdoor",
                "title": title,
                "company": company,
                "location": header.get("locationName") or location,
                "link": link,
                "description": description,
                "employment_type": header.get("jobType") or "",
                "position_type": "",
                "posted_at": posted_at,
                "salary": _gd_salary(header),
            },
            keyword=kw,
            lane=lane,
            search_mode=search_mode,
        )
        _commit_new(db, job, seen)
        results.append(job)
        kept += 1
        _pause(PAUSE_BETWEEN_JD_S)
    return results


def scrape_glassdoor(page, *args, **kwargs):
    """Glassdoor needs a Cloudflare-solving browser, so skip the shared plain
    Playwright page and run the search inside a Scrapling StealthyFetcher page.
    The shared `page` is unused. Failure is non-fatal (see header note)."""
    results: list = []
    if kwargs.get("search_mode", "methods") == "banks":
        return results

    def _act(gd_page):
        results.extend(_scrape_glassdoor_in_page(gd_page, *args, **kwargs))
        return gd_page

    try:
        from scrapling.fetchers import StealthyFetcher

        StealthyFetcher.fetch(
            GLASSDOOR_ORIGIN + "/", headless=True, solve_cloudflare=True,
            network_idle=True, page_action=_act, timeout=90000,
        )
    except Exception as e:
        print(f"[Glassdoor] Scrapling session failed (non-fatal): {e}")
    return results


def resolve_week(week: str | None) -> str:
    key = (week or ACTIVE_WEEK).strip().lower()
    key = WEEK_ALIASES.get(key, key)
    if key not in KEYWORD_CLUSTERS:
        raise SystemExit(
            f"Unknown search card {week!r}. Use one of: {', '.join(sorted(KEYWORD_CLUSTERS))} "
            f"(aliases: methods/A/C=ANZSCO 224712, overflow/B=AI Enablement)"
        )
    return key


def resolve_queries(
    week: str,
    extra_queries: list[str] | None = None,
    bank_names: list[str] | None = None,
) -> list[dict]:
    key = resolve_week(week)
    queries = list(KEYWORD_CLUSTERS[key])
    if key == "banks" and bank_names:
        wanted = {n.strip().lower() for n in bank_names if n and n.strip()}
        queries = [q for q in queries if q["query"].lower() in wanted]
        if not queries:
            raise SystemExit(f"No banks matched {sorted(wanted)}. Check banks_sydney.json names.")
    for q in extra_queries or []:
        q = (q or "").strip()
        if q:
            queries.append({"query": q, "lane": "custom", "search_mode": key})
    return queries


def _norm_boards(boards: list[str] | None) -> list[str]:
    aliases = {
        "li": "linkedin",
        "linkedin": "linkedin",
        "seek": "seek",
        "efc": "efinancialcareers",
        "efinancialcareers": "efinancialcareers",
        "indeed": "indeed",
        "gd": "glassdoor",
        "glassdoor": "glassdoor",
    }
    if not boards:
        boards = [os.environ.get("SCRAPE_BOARDS", "").strip() or ",".join(DEFAULT_BOARDS)]
    out = []
    for raw in boards:
        for part in str(raw).split(","):
            key = part.strip().lower()
            if not key:
                continue
            if key not in aliases:
                raise SystemExit(f"Unknown board {part.strip()!r}. Use any of: {', '.join(BOARDS)}")
            if aliases[key] not in out:
                out.append(aliases[key])
    return out or list(DEFAULT_BOARDS)


def boards_for(week: str, boards: list[str] | None = None) -> list[str]:
    """The boards one card scrapes: --boards, else SCRAPE_BOARDS, else DEFAULT_BOARDS. Banks never uses Glassdoor."""
    selected = _norm_boards(boards)
    if week == "banks":
        selected = [b for b in selected if b != "glassdoor"] or ["seek", "indeed"]
    return selected


def _runners(page, db, seen: dict, limit: int, loc: str, search_mode: str) -> dict:
    """One scraper per board, bound to this task's page."""
    return {
        "linkedin": lambda item: scrape_linkedin(
            page, db, seen["linkedin"], keyword=item["query"], location="Sydney", limit=limit, lane=item["lane"]
        ),
        "seek": lambda item: scrape_seek(
            page, db, seen["seek"], keyword=item["query"], location=loc, limit=limit, lane=item["lane"],
            company_slug=item.get("seek_slug"), search_mode=item.get("search_mode") or search_mode,
        ),
        "efinancialcareers": lambda item: scrape_efinancialcareers(
            page, db, seen["efinancialcareers"], keyword=item["query"], location="Sydney", limit=limit, lane=item["lane"]
        ),
        "indeed": lambda item: scrape_indeed(
            page, db, seen["indeed"], keyword=item["query"], location=loc, limit=limit, lane=item["lane"],
            employer_match=item.get("indeed_match"), search_mode=item.get("search_mode") or search_mode,
        ),
        "glassdoor": lambda item: scrape_glassdoor(
            page, db, seen["glassdoor"], keyword=item["query"], location=loc, limit=limit, lane=item["lane"],
            search_mode=item.get("search_mode") or search_mode,
        ),
    }


def run_all(
    week: str = ACTIVE_WEEK,
    extra_queries: list[str] | None = None,
    limit: int = SEARCH_LIMIT,
    boards: list[str] | None = None,
    headless: bool = False,
    bank_names: list[str] | None = None,
    max_queries: int = 0,
    db_path: str | Path | None = None,
):
    db_path = resolve_db_path(db_path)
    week = resolve_week(week)
    queries = resolve_queries(week, extra_queries, bank_names=bank_names)
    if max_queries > 0:
        queries = queries[:max_queries]
    snapshot_path = Path(JSON_PATH).with_name(f"jobs_new_{card_slug(week)}.json")
    selected = boards_for(week, boards)
    loc = "Sydney NSW"
    all_jobs = []
    search_mode = "banks" if week == "banks" else week

    db = DBWriter(lambda: JobDB(db_path))
    progress = ScrapeProgress(queries, selected, week=week, limit=limit)
    try:
        print(f"Database: {Path(db_path).resolve()}")
        band = (
            f"bank band ${BANK_SALARY_MIN:,}–${BANK_SALARY_MAX:,} / {BANK_DATE_RANGE}d"
            if week == "banks"
            else f"FILTER_DAYS={FILTER_DAYS}, ${FILTER_SALARY_MIN:,}–${FILTER_SALARY_MAX:,}"
        )
        print(
            f"Search card {week} — {len(queries)} keywords × {len(selected)} boards "
            f"= {len(queries) * len(selected)} steps "
            f"({', '.join(selected)}), SEARCH_LIMIT={limit}, {band}"
        )
        for i, item in enumerate(queries, start=1):
            print(f"  {i:>2}/{len(queries)} [{item['lane']}] {item['query']}")
        progress.start_run()

        snapshot_path.parent.mkdir(parents=True, exist_ok=True)

        per_site = env_int("SCRAPE_PER_SITE", 2)
        max_browsers = env_int("SCRAPE_MAX_BROWSERS", 4)
        print(f"Concurrency: up to {per_site} task(s) per board, {max_browsers} browser(s) on this machine "
              f"(SCRAPE_PER_SITE, SCRAPE_MAX_BROWSERS); board slots rest {PAUSE_BETWEEN_QUERIES_S:.0f}s between tasks")
        seen = {b: db.load_ref_ids(b) for b in BOARDS}
        tasks = [Task(index=(qi - 1) * len(selected) + bi, board=board, item={**item, "qi": qi, "bi": bi})
                 for qi, item in enumerate(queries, start=1) for bi, board in enumerate(selected, start=1)]
        lock = threading.Lock()

        def run_task(task: Task) -> list:
            item = task.item
            with lock:
                progress.start_keyword(item["qi"], item["query"], item["lane"])
                progress.start_board(item["bi"], task.board, item["query"], item["lane"])
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=headless, args=["--disable-blink-features=AutomationControlled"])
                except Exception as e:
                    print(f"Playwright launch failed ({e}). Retrying headless=True.")
                    browser = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
                try:
                    page = browser.new_context(user_agent=HEADERS["User-Agent"], locale="en-AU").new_page()
                    return _runners(page, db, seen, limit, loc, search_mode)[task.board](item) or []
                finally:
                    browser.close()

        def on_result(task: Task, batch, error) -> None:
            item = task.item
            if error is not None and not isinstance(error, Blocked):
                print(f"{task.board} failed for {item['query']!r}: {error}")
            with lock:
                all_jobs.extend(batch or [])
                progress.finish_board(task.board, item["query"], item["lane"], len(batch or []),
                                      None if error is None or isinstance(error, Blocked) else str(error))

        print(f"Playwright headless={headless}")
        report = run_tasks(
            tasks, run_task, slot_dir=LOG_DIR / "scrape_slots", per_site=per_site, max_browsers=max_browsers,
            pause=PAUSE_BETWEEN_QUERIES_S, block_limit=env_int("SCRAPE_BLOCK_LIMIT", 3),
            backoff=float(env_int("SCRAPE_BLOCK_BACKOFF_S", 30)), on_result=on_result,
        )
        if report.dropped:
            print(f"Skipped {len(report.dropped)} task(s) on cut-off boards: "
                  f"{dict(Counter(t.board for t in report.dropped))}")
        print(f"Peak concurrency: {report.peak_total} browser(s); per board {dict(report.peak_per_board)}; "
              f"blocked tasks {dict(report.blocked)}")

        db.close()

        with open(snapshot_path, "w", encoding="utf-8") as f:
            json.dump(all_jobs, f, indent=2, ensure_ascii=False)

        by_lane: dict[str, int] = {}
        by_query: dict[str, int] = {}
        by_board: dict[str, int] = {}
        for job in all_jobs:
            by_lane[job.get("lane") or "?"] = by_lane.get(job.get("lane") or "?", 0) + 1
            by_query[job.get("keyword") or "?"] = by_query.get(job.get("keyword") or "?", 0) + 1
            by_board[job.get("source") or "?"] = by_board.get(job.get("source") or "?", 0) + 1
        inserted = COMMITS.get("inserted", 0)
        print(f"\nDone. {len(all_jobs)} job(s) found; {inserted} inserted into {Path(db_path).resolve()} "
              f"(soft duplicates {COMMITS.get('soft_dupe', 0)}, inserted by a parallel card {COMMITS.get('parallel_dupe', 0)}, "
              f"descriptions refetched {COMMITS.get('refetch', 0)}). Snapshot: {snapshot_path}")
        print(f"  by board:  {by_board}")
        print(f"  by lane:   {by_lane}")
        print(f"  by query:  {by_query}")
        progress.finish_run(
            {
                "new_jobs": len(all_jobs),
                "found": len(all_jobs),
                "inserted": inserted,
                "commits": dict(COMMITS),
                "by_query_commits": {q: dict(c) for q, c in COMMITS_BY_QUERY.items()},
                "database": str(Path(db_path).resolve()),
                "by_board": by_board,
                "by_lane": by_lane,
                "by_query": by_query,
                "snapshot": str(snapshot_path),
            }
        )
    except Exception:
        import traceback
        traceback.print_exc()
        try:
            progress.emit(progress.snapshot(phase="failed"))
        except Exception:
            pass
        raise
    finally:
        progress.close()


def main():
    p = argparse.ArgumentParser(description="Scrape LinkedIn / Seek / eFC / Indeed / Glassdoor into jobs.sqlite")
    p.add_argument(
        "--week",
        default=ACTIVE_WEEK,
        choices=WEEK_CHOICES,
        help="Search card: ANZSCO 224712 (default recall net), banks (Sydney employer roster), AI Enablement.",
    )
    p.add_argument("--query", action="append", default=[], help="Extra query. Repeatable.")
    p.add_argument("--banks", default="", help="Comma list of bank names to limit the banks card.")
    p.add_argument("--limit", type=int, default=SEARCH_LIMIT)
    p.add_argument(
        "--boards",
        default=None,
        help="Comma list of linkedin,seek,efinancialcareers,indeed,glassdoor. Default: SCRAPE_BOARDS in .env, "
        "else every board except Glassdoor (blocked). Glassdoor never runs on the banks card.",
    )
    p.add_argument("--headless", action="store_true", help="Do not open a visible Chrome window")
    p.add_argument("--max-queries", type=int, default=0, help="Run only the first N queries of the card (smoke runs).")
    p.add_argument("--db", default=None, help="jobs.sqlite to write. Default: job_db.resolve_db_path() (JOB_DB_PATH, .env)")
    p.add_argument("--refetch-missing-jd", action="store_true",
                   help="Do not search. Fetch again every ad saved with no description (jd_refetch.py), then print the summary.")
    p.add_argument("--retry-gave-up", action="store_true",
                   help="With --refetch-missing-jd: put the ads that gave up back to pending first.")
    p.add_argument("--refetch-limit", type=int, default=0, help="With --refetch-missing-jd: try at most N ads (0 = all).")
    args = p.parse_args()
    load_local_env()
    if args.refetch_missing_jd:
        import jd_refetch

        jd_refetch.run(resolve_db_path(args.db), headless=args.headless, limit=args.refetch_limit,
                       retry_gave_up=args.retry_gave_up)
        return
    try:
        run_all(
            week=args.week,
            extra_queries=args.query,
            limit=args.limit,
            boards=args.boards.split(",") if args.boards else None,
            headless=args.headless,
            bank_names=[p.strip() for p in args.banks.split(",") if p.strip()],
            max_queries=args.max_queries,
            db_path=args.db,
        )
    except Exception:
        import traceback
        traceback.print_exc()
        raise SystemExit(1)


if __name__ == "__main__":
    main()
