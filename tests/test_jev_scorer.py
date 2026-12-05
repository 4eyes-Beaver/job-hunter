"""Behaviour of the JEV scorer: what ends up in Pending Review, Passed, or unchanged."""
import csv
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import jev_rubric as jr  # noqa: E402
import jev_scorer as js  # noqa: E402

BANKS = jr.load_bank_names(ROOT / "database" / "banks_sydney.json")
AD = {"ref_id": "1", "company": "Ampcontrol", "title": "Process Improvement Manager", "description": "x" * 400}


def answers(core=0.9, context=0.1, disq=0.05, family="methods_process_improvement", fs=0.1, fit=3.0):
    a = {f"anzsco_{k}": {"type": "noul", "noul": core} for k in js.ANZSCO_CORE}
    a.update({f"anzsco_{k}": {"type": "noul", "noul": context} for k in js.ANZSCO_CONTEXT})
    a.update({k: {"type": "noul", "noul": disq} for k in js.DISQUALIFIERS})
    a["family"] = {"type": "choice", "choice": family}
    a["fs"] = {"type": "noul", "noul": fs}
    a["fit"] = {"type": "score", "score": fit}
    return a


def test_short_ad_is_not_sent_and_is_unknown_not_a_pass():
    job = {**AD, "description": "Apply now."}
    assert js.requests(job) == {}
    d = js.decide({}, job)
    assert (d["decision"], d["anzsco"], d["fit"]) == ("unknown", None, None)


def test_core_methods_duties_are_accepted_with_a_positive_score():
    d = js.decide(answers(), AD)
    assert d["decision"] == "accept" and 1 <= d["anzsco"] <= 100 and d["fit"] == 75.0


def test_any_disqualifier_scores_zero_even_with_all_core_duties():
    d = js.decide(answers(disq=0.9), AD)
    assert (d["decision"], d["anzsco"]) == ("reject", 0)


def test_excluded_occupation_family_scores_zero():
    d = js.decide(answers(family="finance_accounting"), AD)
    assert (d["decision"], d["anzsco"]) == ("reject", 0) and "family" in d["reason"]


def test_weak_duties_and_weak_fit_score_below_the_review_line():
    a = answers(core=0.1, fit=0.0)
    a["anzsco_t4"]["noul"] = 0.9
    d = js.decide(a, AD)
    assert (d["decision"], d["anzsco"]) == ("reject", 0) and "score low" in d["reason"]


def test_engineering_family_with_a_process_title_is_kept_for_review():
    d = js.decide(answers(family="engineering"), {**AD, "title": "Process Improvement Manager"})
    assert d["decision"] == "accept"
    d = js.decide(answers(family="engineering"), {**AD, "title": "Software Manager"})
    assert d["decision"] == "reject" and "family" in d["reason"] or "engineer" in d["reason"]


def test_line_or_executive_manager_family_is_allowed():
    assert js.decide(answers(family="line_or_executive_manager"), AD)["decision"] == "accept"


def test_ai_delivery_enablement_family_is_allowed_and_can_highlight():
    assert "ai_delivery_enablement" in js.FAMILIES
    assert js.decide(answers(family="ai_delivery_enablement"), {**AD, "title": "AI Lead"})["decision"] == "accept"
    import jev_rules
    ad = {"title": "AI Lead", "description": "Own a pipeline of AI initiatives and drive AI adoption. " * 8}
    assert jev_rules.judge(ad, "ai_delivery_enablement", 80, 80)[0] == "highlight"


def test_analyst_and_junior_business_analyst_titles_skip_but_senior_ba_does_not():
    assert js.decide(answers(), {**AD, "title": "Process Analyst"})["decision"] == "reject"
    assert js.decide(answers(), {**AD, "title": "Business Analyst"})["decision"] == "reject"
    assert js.decide(answers(), {**AD, "title": "Senior Business Analyst"})["decision"] == "accept"


def test_risk_title_skips_unless_it_names_process_improvement():
    assert js.decide(answers(), {**AD, "title": "Operational Risk Manager"})["decision"] == "reject"
    assert js.decide(answers(), {**AD, "title": "Risk Process Improvement Manager"})["decision"] == "accept"


def test_sponsorship_text_forces_highlight_and_a_no_sponsorship_phrase_does_not():
    import jev_rules as v2
    weak = answers(core=0.3, fit=1.0)
    ad = {**AD, "description": "x" * 400 + " Visa sponsorship is available."}
    assert v2.judge(ad, "methods_process_improvement", 25, 30)[0] == "highlight"
    assert v2.judge({**AD, "description": "No sponsorship available. " * 20}, "methods_process_improvement", 25, 30)[0] == "skip"
    assert js.decide(weak, ad)["decision"] == "accept"


def test_roster_bank_is_financial_services_without_asking_jev():
    assert js.financial_services({"company": "Commonwealth Bank of Australia"}, {}) == (True, "roster")


@pytest.mark.parametrize("p, expected", [(0.9, True), (0.1, False), (0.5, None)])
def test_jev_financial_services_is_null_when_unsure(p, expected):
    assert js.financial_services(AD, answers(fs=p))[0] is expected


@pytest.mark.parametrize("company", ["Commonwealth Bank", "NAB - National Australia Bank", "Westpac Group", "ING",
                                     "Macquarie Group", "Teachers Mutual Bank Limited", "Tyro Payments"])
def test_roster_matches_real_banks(company):
    assert jr.roster_match(company, BANKS) is True


@pytest.mark.parametrize("company", ["Ampcontrol", "Cognizant Consulting", "Wisetech Global", "City of Sydney",
                                     "Macquarie University", "Martin Brower ANZ", "Dulux ANZ",
                                     "Barrenjoey High School", "Ingham's"])
def test_roster_does_not_match_inside_words(company):
    assert jr.roster_match(company, BANKS) is False


def test_failed_jev_call_gives_a_blank_score_row():
    row = js.to_row(AD, None, "TimeoutError: boom")
    assert (row["JEV_DECISION"], row["ANZSCO_224712_SCORE"], row["FIT_SCORE"]) == ("unknown", "", "")


def test_import_maps_decision_to_status_and_writes_column(tmp_path, monkeypatch):
    from job_db import JobDB

    db_path = tmp_path / "database" / "jobs.sqlite"
    db = JobDB(db_path)
    for ref in ("r1", "r2", "r3"):
        db.conn.execute(
            "INSERT INTO jobs (base_url, ref_id, cluster, title, company, status, first_seen_at, last_seen_at)"
            " VALUES (?, ?, 'seek', 't', 'c', 'New', 'x', 'x')", (f"https://x/{ref}", ref))
    db.conn.commit()
    db.close()
    rows = [js.to_row({**AD, "ref_id": "r1"}, {"answers": answers(fs=0.9), "model": "jev-1.14.0", "input_tokens": 1}),
            js.to_row({**AD, "ref_id": "r2"}, {"answers": answers(disq=0.9, fs=0.1), "model": "jev-1.14.0", "input_tokens": 1}),
            js.to_row({**AD, "ref_id": "r3", "company": "Nobody"}, None, "boom")]
    csv_path = tmp_path / "out.csv"
    js.write_csv(csv_path, rows)
    monkeypatch.setenv("JOB_DB_PATH", str(db_path))
    result = js.import_fit_csvs([csv_path])
    con = sqlite3.connect(db_path)
    got = dict((r, (s, f)) for r, s, f in con.execute("SELECT ref_id, status, is_financial_services FROM jobs"))
    assert got == {"r1": ("Pending Review", 1), "r2": ("Skip", 0), "r3": ("New", None)}, "a JEV reject is Skip"
    assert result["counts"]["unscored"] == 1
    meta = con.execute("SELECT json_extract(metadata_json, '$.jev_model') FROM jobs WHERE ref_id='r1'").fetchone()[0]
    assert meta == "jev-1.14.0"
    assert list(csv.DictReader(csv_path.open()))[0]["JEV_DECISION"] == "accept"


def test_import_writes_to_the_database_named_by_job_db_path(tmp_path, monkeypatch):
    from job_db import JobDB

    default, chosen = tmp_path / "database" / "jobs.sqlite", tmp_path / "other.sqlite"
    for path in (default, chosen):
        db = JobDB(path)
        db.conn.execute("INSERT INTO jobs (base_url, ref_id, cluster, title, company, status, first_seen_at, last_seen_at)"
                        " VALUES ('https://x/r1', 'r1', 'seek', 't', 'c', 'New', 'x', 'x')")
        db.conn.commit()
        db.close()
    csv_path = tmp_path / "out.csv"
    js.write_csv(csv_path, [js.to_row({**AD, "ref_id": "r1"}, {"answers": answers(fs=0.9), "model": "jev-1.14.0",
                                                               "input_tokens": 1})])
    monkeypatch.setattr(js, "ROOT", tmp_path)
    monkeypatch.setenv("JOB_DB_PATH", str(chosen))
    js.import_fit_csvs([csv_path])
    status = lambda p: sqlite3.connect(p).execute("SELECT status FROM jobs").fetchone()[0]  # noqa: E731
    assert (status(chosen), status(default)) == ("Pending Review", "New")


def _product(title):
    a = answers()
    a["ex_product"]["noul"] = 0.9
    return js.decide(a, {**AD, "title": title})


def test_product_disqualifier_is_rescued_by_an_ai_or_transformation_title():
    assert _product("AI Product Manager")["decision"] == "accept"
    assert _product("Transformation Lead, Product Operations")["decision"] == "accept"


def test_product_disqualifier_still_rejects_a_plain_product_title():
    d = _product("Senior Product Manager")
    assert d["decision"] == "reject" and "ex_product" in d["reason"]
