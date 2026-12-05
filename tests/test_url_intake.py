"""URL intake: split, board detection, ad parsing, and the fetch -> register -> JEV -> recommendation flow.
No network and no JEV calls: the fetch and the scorer are replaced."""
from __future__ import annotations

import sys
import types

try:
    import typesafe_sdk  # noqa: F401
except ImportError:
    stub = types.ModuleType("typesafe_sdk")
    stub.Choice = stub.Noul = stub.Score = lambda *a, **k: (a, k)
    sys.modules["typesafe_sdk"] = stub

import pytest  # noqa: E402

import api  # noqa: E402
import jev_scorer  # noqa: E402
import url_intake  # noqa: E402
from job_db import JobDB  # noqa: E402

SEEK_URL = "https://www.seek.com.au/job/80000123"
LINKEDIN_URL = "https://au.linkedin.com/jobs/view/process-analyst-4466799770?position=1"
DESCRIPTION = "Map the process and improve it. " * 12

AD_PAGE = f"""<html><head><title>Process Analyst | Seek</title>
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"JobPosting",
"title":"Process Analyst","hiringOrganization":{{"@type":"Organization","name":"Acme"}},
"jobLocation":{{"@type":"Place","address":{{"addressLocality":"Sydney"}}}},
"description":"<p>{DESCRIPTION}</p>"}}</script></head><body><h1>ignored</h1></body></html>"""


def test_split_urls_on_semicolon_trims_and_dedupes():
    raw = f" {SEEK_URL} ;;{LINKEDIN_URL};{SEEK_URL} ;  "
    assert url_intake.split_urls(raw) == [SEEK_URL, LINKEDIN_URL]


def test_board_of_known_hosts_and_rejects_others():
    assert url_intake.board_of(SEEK_URL) == "seek"
    assert url_intake.board_of("https://au.seek.com/job/95775709") == "seek"
    assert url_intake.board_of(LINKEDIN_URL) == "linkedin"
    assert url_intake.board_of("https://www.indeed.com.au/viewjob?jk=abc") == "indeed"
    assert url_intake.board_of("https://example.com/job/1") is None
    assert url_intake.board_of("ftp://www.seek.com.au/job/1") is None


def test_seek_alias_host_is_stored_under_the_standard_host(db, no_network, monkeypatch):
    monkeypatch.setattr(jev_scorer, "score_job", _score("accept", 61))
    url_intake.process(db, "https://www.seek.com.au/job/80000123", client=object())
    again = url_intake.process(db, "https://au.seek.com/job/80000123", client=object())
    assert again["outcome"] == "known"
    assert no_network["fetch"] == 1


def test_indeed_search_link_with_vjk_is_identified_by_its_job_key():
    link = "https://au.indeed.com/jobs?q=process+improvement&l=Sydney+NSW&vjk=427173c4efb39b88"
    ref_id, base_url = url_intake.parse_job_identity(link, "indeed")
    assert ref_id == "427173c4efb39b88"
    assert base_url == "https://au.indeed.com/viewjob?jk=427173c4efb39b88"


def test_parse_posting_reads_json_ld():
    job = url_intake.parse_posting(AD_PAGE, SEEK_URL, "seek")
    assert job["title"] == "Process Analyst"
    assert job["company"] == "Acme"
    assert job["location"] == "Sydney"
    assert job["description"].startswith("Map the process")
    assert job["link"] == SEEK_URL and job["source"] == "seek"


def test_parse_posting_falls_back_to_title_and_h1():
    page = "<html><head><title>Data Lead | Indeed</title></head><body><h1>Data Lead</h1></body></html>"
    job = url_intake.parse_posting(page, "https://au.indeed.com/viewjob?jk=1", "indeed")
    assert job["title"] == "Data Lead"
    assert job["company"] == "" and job["description"] == ""


def test_parse_posting_reads_seek_job_ad_block_without_json_ld():
    body = "Improve metering and BPO performance. " * 20
    page = (
        '<html><head><meta property="og:description" content="Short summary."></head>'
        f'<body><h1>Optimisation Manager</h1><div data-automation="jobAdDetails"><p>{body}</p></div></body></html>'
    )
    job = url_intake.parse_posting(page, "https://au.seek.com/job/95775709", "seek")
    assert job["title"] == "Optimisation Manager"
    assert job["description"].startswith("Improve metering and BPO performance.")
    assert len(job["description"]) > url_intake.MIN_JD_CHARS


def test_parse_posting_reads_linkedin_full_description_not_summary():
    body = "Lead the AI engagement team. " * 40
    page = (
        '<html><head><meta property="og:description" content="Short summary."></head>'
        f'<body><h1>Engagement Manager AI</h1><div class="show-more-less-html__markup">{body}</div></body></html>'
    )
    job = url_intake.parse_posting(page, "https://www.linkedin.com/jobs/view/1", "linkedin")
    assert job["description"].startswith("Lead the AI engagement team.")
    assert len(job["description"]) > url_intake.MIN_JD_CHARS


@pytest.fixture
def db(tmp_path):
    with JobDB(tmp_path / "jobs.sqlite") as handle:
        yield handle


@pytest.fixture
def no_network(monkeypatch):
    calls = {"fetch": 0}

    def fake_fetch(url):
        calls["fetch"] += 1
        return AD_PAGE, ""

    monkeypatch.setattr(url_intake, "_fetch", fake_fetch)
    monkeypatch.setattr(jev_scorer, "record_calls", lambda *a, **k: 0)
    return calls


def _score(decision: str, score):
    def fake(client, job, filters=True):
        return {"JEV_DECISION": decision, "ANZSCO_224712_SCORE": score, "JEV_REASON": f"because {decision}",
                "JEV_FAMILY": "methods", "FIT_SCORE": 70, "FIT_BAND": "good", "jev_model": "test", "_calls": []}
    return fake


def test_accept_registers_and_recommends_review(db, no_network, monkeypatch):
    monkeypatch.setattr(jev_scorer, "score_job", _score("accept", 61))
    out = url_intake.process(db, SEEK_URL, client=object())
    assert out["outcome"] == "scored"
    assert out["status"] == "Pending Review" and out["recommendation"] == "Review"
    assert db.exists("https://www.seek.com.au/job/80000123", "80000123")


def test_reject_recommends_skip(db, no_network, monkeypatch):
    monkeypatch.setattr(jev_scorer, "score_job", _score("reject", 0))
    out = url_intake.process(db, SEEK_URL, client=object())
    assert out["status"] == "Skip" and out["recommendation"] == "Skip"


def test_unknown_decision_keeps_new(db, no_network, monkeypatch):
    monkeypatch.setattr(jev_scorer, "score_job", _score("unknown", ""))
    out = url_intake.process(db, SEEK_URL, client=object())
    assert out["status"] == "New" and out["recommendation"] == "Not decided"


def test_known_link_is_not_fetched_or_scored_again(db, no_network, monkeypatch):
    monkeypatch.setattr(jev_scorer, "score_job", _score("accept", 61))
    url_intake.process(db, SEEK_URL, client=object())
    again = url_intake.process(db, SEEK_URL, client=object())
    assert again["outcome"] == "known" and again["status"] == "Pending Review"
    assert no_network["fetch"] == 1


def test_short_first_fetch_is_retried_and_scored_when_sent_again(db, no_network, monkeypatch):
    monkeypatch.setattr(jev_scorer, "score_job", _score("accept", 61))
    short_page = "<html><head><title>Process Analyst | Seek</title></head><body><h1>Process Analyst</h1></body></html>"
    monkeypatch.setattr(url_intake, "_fetch", lambda url: (short_page, ""))
    first = url_intake.process(db, SEEK_URL, client=object())
    assert first["outcome"] == "registered" and first["status"] == "New"
    monkeypatch.setattr(url_intake, "_fetch", lambda url: (AD_PAGE, ""))
    second = url_intake.process(db, SEEK_URL, client=object())
    assert second["outcome"] == "scored" and second["status"] == "Pending Review"
    assert db.get("https://www.seek.com.au/job/80000123", "80000123")["description"].startswith("Map the process")


def test_no_key_registers_but_does_not_score(db, no_network, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("must not score without a key")
    monkeypatch.setattr(jev_scorer, "score_job", boom)
    out = url_intake.process(db, SEEK_URL, client=None)
    assert out["outcome"] == "registered" and out["status"] == "New"
    assert db.exists("https://www.seek.com.au/job/80000123", "80000123")


def test_unsupported_board_is_rejected_without_fetch(db, no_network):
    out = url_intake.process(db, "https://example.com/job/9", client=None)
    assert out["outcome"] == "rejected"
    assert no_network["fetch"] == 0


def test_blocked_board_reports_reason(db, monkeypatch):
    monkeypatch.setattr(url_intake, "_fetch", lambda url: ("", "board_blocked: http_403"))
    out = url_intake.process(db, SEEK_URL, client=None)
    assert out["outcome"] == "fetch_failed" and "board_blocked" in out["reason"]


def test_api_intake_without_key_registers_each_link(tmp_path, monkeypatch):
    path = tmp_path / "jobs.sqlite"
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: path)
    monkeypatch.setattr(url_intake, "_fetch", lambda url: (AD_PAGE, ""))
    monkeypatch.setattr(jev_scorer, "_client", lambda: (_ for _ in ()).throw(SystemExit("no key")))
    from fastapi.testclient import TestClient
    with TestClient(api.app) as http:
        r = http.post("/api/intake", json={"urls": f"{SEEK_URL}; {SEEK_URL}"})
    assert r.status_code == 200
    body = r.json()
    assert body["scoring"] is False
    assert [i["outcome"] for i in body["items"]] == ["registered"]


def test_api_intake_rejects_empty_input(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: tmp_path / "jobs.sqlite")
    from fastapi.testclient import TestClient
    with TestClient(api.app) as http:
        r = http.post("/api/intake", json={"urls": " ; "})
    assert r.status_code == 422
