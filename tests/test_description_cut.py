"""Ads cut to 1800 characters by an old pack writer: flag them, fetch them again, report them as explained."""
from __future__ import annotations

import json
from pathlib import Path

import job_db
import job_scraper
import run_health as rh
from job_db import CUT_KEY, LEGACY_PACK_CUT, JobDB

FULL = ("Map current processes, run workshops and write procedures for the operations team. " * 40).strip()
CUT = FULL[:LEGACY_PACK_CUT]
SEEK = "https://www.seek.com.au/job/{}"


def _db(tmp_path: Path, rows: list[tuple[str, str]]) -> JobDB:
    db = JobDB(str(tmp_path / "jobs.sqlite"))
    for i, (ref, desc) in enumerate(rows):
        db.register({"source": "Seek", "title": f"Process Analyst {i}", "company": f"Bank {i}",
                     "location": "Sydney NSW", "link": SEEK.format(ref), "description": desc})
    return db


def _key(db: JobDB, ref: str) -> tuple[str, str]:
    [row] = db.find_by_ref_id(ref)
    return row["base_url"], row["ref_id"]


def test_flag_marks_only_ads_at_the_old_cut_and_runs_once(tmp_path: Path):
    db = _db(tmp_path, [("81000001", CUT), ("81000002", FULL), ("81000003", "x" * 1799)])
    assert db.flag_cut_descriptions() == 1
    assert db.flag_cut_descriptions() == 0
    assert [r["ref_id"] for r in db.cut_rows()] == ["81000001"]
    assert db.get(*_key(db, "81000001"))["metadata"][CUT_KEY]["cause"] == "legacy_pack_cut"
    assert db.load_ref_ids("seek") == {"81000002", "81000003"}


def test_refresh_stores_the_full_ad_only_when_it_continues_the_stored_text(tmp_path: Path):
    db = _db(tmp_path, [("81000001", CUT), ("81000002", CUT[:-1] + "!" * 1), ("81000004", FULL)])
    db.flag_cut_descriptions()
    k1, k2 = _key(db, "81000001"), _key(db, "81000002")
    assert db.refresh_description(*k1, "") == "kept"
    assert db.refresh_description(*k1, "A different job entirely. " * 100) == "kept"
    assert db.get(*k1)["description"] == CUT
    assert db.refresh_description(*k1, FULL) == "refreshed"
    row = db.get(*k1)
    assert row["description"] == FULL and len(row["description"]) > LEGACY_PACK_CUT
    assert CUT_KEY not in row["metadata"]
    assert row["metadata"]["description_refreshed"]["from_chars"] == LEGACY_PACK_CUT
    assert db.refresh_description(*k1, FULL + " more") == "kept"
    assert db.refresh_description(*k2, db.get(*k2)["description"]) == "confirmed"
    assert db.cut_rows() == []
    assert db.refresh_description(*_key(db, "81000004"), FULL + " extra") == "kept"


def test_the_next_scrape_refreshes_a_flagged_row(tmp_path: Path, capsys):
    db = _db(tmp_path, [("81000001", CUT)])
    db.flag_cut_descriptions()
    seen = db.load_ref_ids("seek")
    job = {"source": "Seek", "title": "Process Analyst 0", "company": "Bank 0", "location": "Sydney NSW",
           "link": SEEK.format("81000001"), "description": FULL}
    assert not job_scraper._skip_known(db, "Seek", job["link"], job["title"], seen)
    job_scraper._commit_new(db, job, seen)
    assert "REFETCH refreshed" in capsys.readouterr().out
    assert db.get(*_key(db, "81000001"))["description"] == FULL
    assert db.count_jobs() == 1 and "81000001" in seen
    (tmp_path / "b").mkdir()
    db2 = _db(tmp_path / "b", [("81000001", CUT)])
    db2.flag_cut_descriptions()
    assert db2.ingest(job, seen=db2.load_ref_ids("seek")) == "skipped"
    assert db2.get(*_key(db2, "81000001"))["description"] == FULL


def test_known_cut_ads_are_explained_not_a_cap_warning():
    T = dict(rh.DEFAULTS)
    pack = {str(i): "z" * LEGACY_PACK_CUT for i in range(5)} | {"9": "q" * 2600}
    unexplained = {c.check: c for c in rh.descriptions(pack, pack, T)}["input_truncated"]
    assert unexplained.severity == "warn"
    known = {c.check: c for c in rh.descriptions(pack, pack, T, known_cut=frozenset(map(str, range(5))))}
    c = known["input_truncated"]
    assert c.severity == "ok" and c.value == 5 and "5 of 6 were cut to 1800 characters by an old pack writer" in c.detail


def test_evaluate_reads_the_flag_from_the_database(tmp_path: Path, monkeypatch):
    from types import SimpleNamespace
    db = _db(tmp_path, [(f"8100000{i}", f"Ad {i}. " + CUT[: LEGACY_PACK_CUT - 6]) for i in range(4)])
    db.flag_cut_descriptions()
    rows = [{"ref_id": r["ref_id"], "description": r["description"]} for r in db.list_jobs()]
    db.close()
    (tmp_path / "run_x_s1_n4.json").write_text(json.dumps(rows))
    monkeypatch.setattr(rh, "_pack_file", lambda name: (tmp_path / name, False))
    run = SimpleNamespace(run_id="run_x", detail={"packs": ["run_x_s1_n4.json"]}, state="done", error=None)
    rh.evaluate(run, tmp_path / "jobs.sqlite", canary_on=False)
    conn = rh.connect(tmp_path / "jobs.sqlite")
    [c] = [c for c in rh.read_checks(conn, "run_x") if c["check"] == "input_truncated"]
    assert c["severity"] == "ok" and c["value"] == 4 and "flagged" in c["detail"]


def test_the_scorer_prompt_carries_an_ad_longer_than_the_old_cut():
    import jev_scorer as js
    job = {"title": "Process Analyst", "company": "Bank A", "location": "Sydney", "description": FULL}
    assert len(FULL) > LEGACY_PACK_CUT
    states = [state for state, _ in js.requests(job).values()]
    assert states and all(FULL in str(s) for s in states)


def test_a_full_database_flags_nothing(tmp_path: Path):
    db = _db(tmp_path, [("81000001", FULL), ("81000002", "x" * 1799), ("81000003", "y" * 1801)])
    before = [(r["ref_id"], r["description"], r["status"]) for r in db.query_jobs()]
    assert db.flag_cut_descriptions() == 0
    assert [(r["ref_id"], r["description"], r["status"]) for r in db.query_jobs()] == before
    assert db.load_ref_ids("seek") == {"81000001", "81000002", "81000003"}


def test_a_real_1800_character_ad_is_fetched_once_then_never_flagged_again(tmp_path: Path):
    db = _db(tmp_path, [("81000001", CUT)])
    assert db.flag_cut_descriptions() == 1
    k = _key(db, "81000001")
    assert db.refresh_description(*k, CUT) == "confirmed"
    assert db.flag_cut_descriptions() == 0
    assert db.load_ref_ids("seek") == {"81000001"}
    assert db.get(*k)["description"] == CUT
