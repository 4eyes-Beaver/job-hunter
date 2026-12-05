"""URL intake: fetch the job ads the user pastes, register them, score them with JEV.

The batch flow in small: fetch -> register -> JEV analysis -> recommendation.
api.py POST /api/intake calls process() once per URL. JobDB stays the only writer.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Optional
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

import jev_scorer
from job_db import (
    BY_JEV,
    MIN_JD_CHARS,
    SCORER_REJECT_STATUS,
    STATUS_NEW,
    STATUS_REVIEWED,
    JobDB,
    ProtectedStatusError,
    SoftDuplicateError,
    StatusConflictError,
    parse_job_identity,
)

MAX_URLS = 20
TIMEOUT_S = 20
USER_AGENT = "job-hunter-intake/1.0"
BLOCK_STATUSES = (403, 429, 999)
GONE_STATUSES = (404, 410)
BOARD_HOSTS = (("linkedin.com", "linkedin"), ("seek.com", "seek"),
               ("efinancialcareers", "efinancialcareers"), ("indeed.", "indeed"))


def split_urls(raw: str) -> list[str]:
    """Split on ';', trim, drop blanks and repeats. Order is kept."""
    seen: set[str] = set()
    out: list[str] = []
    for part in (raw or "").split(";"):
        url = part.strip()
        if url and url not in seen:
            seen.add(url)
            out.append(url)
    return out


def board_of(url: str) -> Optional[str]:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return None
    host = parsed.hostname or ""
    for fragment, source in BOARD_HOSTS:
        if fragment in host:
            return source
    return None


def _json_ld_posting(soup: BeautifulSoup) -> dict:
    """The first schema.org JobPosting in the page's JSON-LD blocks, or {}."""
    for tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(tag.string or "")
        except (ValueError, TypeError):
            continue
        items = data if isinstance(data, list) else [data]
        for item in list(items):
            if isinstance(item, dict):
                items.extend(g for g in item.get("@graph", []) if isinstance(g, dict))
        for item in items:
            if isinstance(item, dict) and item.get("@type") in ("JobPosting", ["JobPosting"]):
                return item
    return {}


def _meta(soup: BeautifulSoup, prop: str) -> str:
    tag = soup.find("meta", attrs={"property": prop})
    return str(tag.get("content") or "").strip() if tag else ""


def parse_posting(page: str, url: str, source: str) -> dict:
    """A job dict (the shape JobDB.register takes) from one ad page. JSON-LD first, then Open Graph and the HTML."""
    soup = BeautifulSoup(page, "html.parser")
    posting = _json_ld_posting(soup)
    org = posting.get("hiringOrganization")
    loc = posting.get("jobLocation")
    if isinstance(loc, list):
        loc = loc[0] if loc else {}
    address = loc.get("address", {}) if isinstance(loc, dict) else {}
    description = BeautifulSoup(str(posting.get("description") or ""), "html.parser").get_text("\n", strip=True)
    if not description:
        block = soup.select_one('div.show-more-less-html__markup, div.description__text, [data-automation="jobAdDetails"]')
        description = block.get_text("\n", strip=True) if block else ""
    h1 = soup.h1.get_text(" ", strip=True) if soup.h1 else ""
    title_tag = soup.title.get_text(strip=True) if soup.title else ""
    return {
        "source": source,
        "link": url,
        "title": str(posting.get("title") or _meta(soup, "og:title") or h1 or title_tag),
        "company": str((org or {}).get("name") if isinstance(org, dict) else (org or "")),
        "location": str(address.get("addressLocality") or "") if isinstance(address, dict) else "",
        "description": description or _meta(soup, "og:description"),
    }


def _fetch(url: str) -> tuple[str, str]:
    """(page HTML, "") on success, or ("", reason)."""
    try:
        response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S)
    except requests.RequestException as error:
        return "", f"fetch_failed: {type(error).__name__}"
    if response.status_code in BLOCK_STATUSES:
        return "", f"board_blocked: http_{response.status_code}"
    if response.status_code in GONE_STATUSES:
        return "", f"ad_gone: http_{response.status_code}"
    if response.status_code != 200:
        return "", f"fetch_failed: http_{response.status_code}"
    return response.text, ""


def _result(url: str, outcome: str, reason: str = "", status: str | None = None, recommendation: str = "") -> dict:
    return {"url": url, "outcome": outcome, "status": status, "recommendation": recommendation, "reason": reason}


SEEK_HOST = "www.seek.com.au"


def canonical_link(url: str, source: str) -> str:
    """Seek links are stored under one host. Other boards keep the link as pasted."""
    if source != "seek":
        return url
    parsed = urlparse(url)
    return parsed._replace(netloc=SEEK_HOST).geturl()


INDEED_KEYWORDS = ("continuous process improvement", "process improvement", "business process improvement")


def _text(html: str) -> str:
    return BeautifulSoup(str(html or ""), "html.parser").get_text("\n", strip=True)


def _indeed_job(ref_id: str) -> tuple[dict, str]:
    """Indeed's public app GraphQL search, the one job_scraper.py uses. A single ad has no lookup by key,
    so the lane keywords are searched (one year, 100 results each) until the job key is found."""
    import job_scraper as js
    for what in INDEED_KEYWORDS:
        query = js.INDEED_SEARCH_QUERY.format(what=what, where="Sydney NSW", limit=100, hours=365 * 24)
        try:
            resp = requests.post(js.INDEED_GRAPHQL, headers=js.INDEED_API_HEADERS, json={"query": query}, timeout=TIMEOUT_S)
        except requests.RequestException as error:
            return {}, f"fetch_failed: {type(error).__name__}"
        if resp.status_code in BLOCK_STATUSES:
            return {}, f"board_blocked: http_{resp.status_code}"
        if resp.status_code != 200:
            return {}, f"fetch_failed: http_{resp.status_code}"
        rows = (((resp.json().get("data") or {}).get("jobSearch") or {}).get("results")) or []
        for row in rows:
            j = (row or {}).get("job") or {}
            if j.get("key") == ref_id:
                loc = j.get("location") or {}
                return {
                    "source": "indeed",
                    "link": f"https://au.indeed.com/viewjob?jk={ref_id}",
                    "title": str(j.get("title") or ""),
                    "company": str(((j.get("employer") or {}).get("name")) or ""),
                    "location": str(((loc.get("formatted") or {}).get("long")) or loc.get("city") or ""),
                    "description": _text((j.get("description") or {}).get("html") or ""),
                }, ""
    return {}, f"ad_not_found: not in the Indeed search for {', '.join(INDEED_KEYWORDS)}"


def _efc_job(link: str, ref_id: str) -> tuple[dict, str]:
    """eFinancialCareers' search API, the one job_scraper.py uses. The title words are taken from the link slug."""
    import job_scraper as js
    slug = urlparse(link).path.rstrip("/").split("/")[-1].split(".id")[0]
    keyword = " ".join(part for part in slug.replace("_", " ").replace("-", " ").split() if part.lower() != "jobs")
    params = {"q": keyword, "location": "Sydney, Australia", "countryCode2": "AU", "page": 1, "pageSize": 50,
              "currencyCode": "AUD", "culture": "en", "includeUnspecifiedSalary": "true", "includeRemote": "false"}
    headers = {**js.HEADERS, "Accept": "application/json", "Origin": js.EFC_ORIGIN, "Referer": f"{js.EFC_ORIGIN}/"}
    try:
        resp = requests.get(js.EFC_SEARCH_API, params=params, headers=headers, timeout=TIMEOUT_S)
    except requests.RequestException as error:
        return {}, f"fetch_failed: {type(error).__name__}"
    if resp.status_code in BLOCK_STATUSES:
        return {}, f"board_blocked: http_{resp.status_code}"
    if resp.status_code != 200:
        return {}, f"fetch_failed: http_{resp.status_code}"
    for j in resp.json().get("data") or []:
        if f".id{ref_id}" in str(j.get("detailsPageUrl") or ""):
            loc = j.get("jobLocation") or {}
            return {
                "source": "eFinancialCareers",
                "link": link,
                "title": str(j.get("title") or "").strip(),
                "company": str(j.get("companyName") or j.get("fullCompanyName") or ""),
                "location": str(loc.get("displayName") or "") if isinstance(loc, dict) else "",
                "description": _text(j.get("description") or j.get("summary") or ""),
            }, ""
    return {}, f"ad_not_found: not in the eFinancialCareers search for '{keyword}'"


def _load_job(url: str, source: str, ref_id: str) -> tuple[dict, str]:
    """(job dict, "") or ({}, reason). Indeed and eFinancialCareers use their search APIs, which the HTML pages block."""
    if source == "indeed":
        return _indeed_job(ref_id)
    if source == "efinancialcareers":
        return _efc_job(url, ref_id)
    page, error = _fetch(url)
    if error:
        return {}, error
    return parse_posting(page, url, source), ""


def _unscored_short(row: dict) -> bool:
    """A row still New whose stored ad is too short to score: the only kind intake fetches again."""
    return row.get("status") == STATUS_NEW and len(str(row.get("description") or "").strip()) < MIN_JD_CHARS


def process(db: JobDB, url: str, client) -> dict:
    """Run one URL through the batch flow. client is None when JEV has no key: the ad is then registered, not scored."""
    source = board_of(url)
    if source is None:
        return _result(url, "rejected", "Not a LinkedIn, Seek, eFinancialCareers or Indeed ad link.")
    url = canonical_link(url, source)
    ref_id, base_url = parse_job_identity(url, source)
    if not ref_id or not base_url:
        return _result(url, "rejected", "No listing ID in the link.")
    retry = False
    if db.exists(base_url, ref_id):
        row = db.get(base_url, ref_id) or {}
        retry = _unscored_short(row)
        if not retry:
            return _result(url, "known", "Already in the system. Not scored again.", row.get("status"))

    job, error = _load_job(url, source, ref_id)
    if error:
        return _result(url, "fetch_failed", error)
    if not job["title"]:
        return _result(url, "fetch_failed", "No job title found on the page.")

    if not retry:
        try:
            db.register(job, status=STATUS_NEW)
        except SoftDuplicateError as error:
            existing = error.existing
            return _result(url, "known", f"Same job already on {existing.get('cluster')}.", existing.get("status"))
        except sqlite3.IntegrityError:
            return _result(url, "known", "Inserted by another request at the same time.")

    if len(job["description"].strip()) < MIN_JD_CHARS:
        db.jd_record_failure(base_url, ref_id, "empty_description")
        return _result(url, "registered", "Description too short. Not scored; send the link again to retry.", STATUS_NEW)
    if retry:
        db.replace_description(base_url, ref_id, job["description"])
    if client is None:
        return _result(url, "registered", "JEV key not set. Not scored.", STATUS_NEW)

    try:
        row = jev_scorer.score_job(client, job)
        jev_scorer.record_calls([row], [job])
        return _score_and_recommend(db, url, base_url, ref_id, row)
    except (sqlite3.Error, ProtectedStatusError, StatusConflictError) as error:
        return _result(url, "error", f"{type(error).__name__}: {error}", STATUS_NEW)


def _score_and_recommend(db: JobDB, url: str, base_url: str, ref_id: str, row: dict) -> dict:
    decision = str(row.get("JEV_DECISION") or "unknown").lower()
    score = row.get("ANZSCO_224712_SCORE")
    patch = {
        "jev_decision": decision,
        "jev_family": str(row.get("JEV_FAMILY") or ""),
        "jev_reason": str(row.get("JEV_REASON") or ""),
        "anzsco_224712_score": score,
        "FIT_SCORE": row.get("FIT_SCORE"),
        "fit_band": row.get("FIT_BAND"),
        "jev_model": row.get("jev_model"),
    }
    if score in ("", None):
        db.merge_metadata(base_url, ref_id, patch)
        return _result(url, "scored", f"JEV could not decide: {row.get('JEV_REASON') or row.get('error') or ''}"[:300],
                       STATUS_NEW, "Not decided")
    target = SCORER_REJECT_STATUS if decision == "reject" or score == 0 else STATUS_REVIEWED
    db.set_status(base_url, ref_id, target, by=BY_JEV)
    db.merge_metadata(base_url, ref_id, patch)
    recommendation = "Skip" if target == SCORER_REJECT_STATUS else "Review"
    return _result(url, "scored", str(row.get("JEV_REASON") or ""), target, recommendation)
