"""Hard skip filters: salary under the floor, contract or temporary work, citizen or PR only."""
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import jev_filters as jf  # noqa: E402
import jev_scorer as js  # noqa: E402

ON = jf.Settings(min_salary=150_000, allow_contract=False, needs_sponsorship=True)
OFF = jf.Settings(min_salary=0, allow_contract=True, needs_sponsorship=False)
PAD = " " + "Responsibilities include planning and reporting. " * 10


def job(text="", **kw):
    return {"ref_id": "1", "title": kw.pop("title", "Analyst"), "company": "Acme", "description": text + PAD, **kw}


def kinds(text, settings=ON, **kw):
    return sorted(h.kind for h in jf.check(job(text, **kw), settings).hits)


class Stub:
    """Counts JEV calls. The filters must keep it at zero for a skipped job."""
    def __init__(self):
        self.calls = 0

    def system_one(self, **kw):
        self.calls += 1
        raise AssertionError("JEV must not be called")


@pytest.mark.parametrize("text", [
    "Salary: $75,000 - $85,000 + Super",
    "$75,000.00 – $85,000.00 per year",
    "$102,936 - $113,579 per annum + superannuation",
    "Package $120k plus super",
])
def test_salary_under_the_floor_skips(text):
    assert "salary" in kinds(text)


def test_salary_range_is_judged_by_the_top():
    assert kinds("Salary $140,000 - $160,000 + super") == []
    assert kinds("Salary 150-170K") == []
    assert kinds("Salary 100-120K") == ["salary"]


def test_hourly_and_daily_rates_are_converted():
    assert kinds("Pay $60 per hour") == ["salary"]
    assert kinds("Pay $90 per hour") == []
    assert kinds("Rate $600 per day") == ["salary"]
    assert kinds("Rate $800 per day") == []


def test_no_salary_or_vague_pay_never_skips():
    assert kinds("Competitive remuneration package and bonus") == []
    assert kinds("Great benefits, no pay stated") == []


def test_numbers_that_are_not_salaries_are_ignored():
    assert kinds("Used by 300,000+ travellers and 1M+ nights booked. We manage a $50,000,000 budget") == []
    assert kinds("Revenue grew to $80,000 per customer, a 20,000 person network") == []


def test_open_ended_or_variable_pay_is_flagged_not_skipped():
    v = jf.check(job("Salary from $90,000 plus super"), ON)
    assert not v.skip and v.flags
    v = jf.check(job("OTE $120,000 with uncapped commission"), ON)
    assert not v.skip


def test_structured_salary_fields_are_used():
    assert kinds("", salary="$70,000 - $80,000") == ["salary"]
    assert kinds("", minSalary=70000, maxSalary=80000) == ["salary"]
    assert kinds("", minSalary=160000, maxSalary=190000) == []
    assert kinds("", salary="NZD 90,000") == []


def test_salary_floor_is_configurable_and_zero_turns_it_off():
    assert kinds("Salary $120,000", jf.Settings(min_salary=100_000)) == []
    assert kinds("Salary $120,000", jf.Settings(min_salary=130_000, allow_contract=True, needs_sponsorship=False)) == ["salary"]
    assert kinds("Salary $75,000 - $85,000", OFF) == []


@pytest.mark.parametrize("text", [
    "Term: Temporary - until 31 Dec 2026 (with the potential to ongoing)",
    "This is a 12 month fixed-term contract",
    "12-Month Full-Time Contract Sydney CBD",
    "Employment type: Full-Time, temporary up until 28 May 2027",
    "Employment Type: Casual",
    "Day rate contract 12 months",
    "Fixed-term, full-time role until October 2028",
    "Temporary, Full-time up to 12 months",
    "10-month parental leave cover contract",
    "Full Time/Term Contract up to 29 October 2027",
])
def test_contract_wording_skips(text):
    assert kinds(text), text


@pytest.mark.parametrize("text", [
    "This is a permanent full-time role",
    "We work with contractor organisations and Contract Logistics providers",
    "Experience in contract management and contract negotiation",
    "fixed term deposits and loans products",
    "Business casual dress code",
    "20 weeks parental leave for permanent staff",
    "This is a permanent role, not a contract role",
    "Employment Type: Talent Pool for future temporary/ongoing roles",
    "Long-term contract with an established underground company",
])
def test_non_contract_wording_does_not_skip(text):
    assert kinds(text) == []


def test_mixed_permanent_and_temporary_ads_are_flagged_not_skipped():
    for t in ("Employment: Ongoing or temporary", "Employment Type: Permanent Full Time, Permanent Part time, Temporary Full Time"):
        v = jf.check(job(t), ON)
        assert not v.skip and v.flags


def test_contract_title_skips():
    assert kinds("", title="Claims Operations Leader (FTC)") and kinds("", title="Registered Nurse (Casual)")
    assert kinds("", title="Contract Administrator") == []


def test_contract_filter_can_be_allowed():
    assert kinds("12 month fixed term contract", jf.Settings(min_salary=0, allow_contract=True, needs_sponsorship=False)) == []


@pytest.mark.parametrize("text", [
    "You must be an Australian citizen or permanent resident",
    "Australian citizenship is mandatory.",
    "Candidates must hold Australian Citizenship or Permanent Residency",
    "Must hold Baseline security clearance",
    "NV1 clearance required",
    "Required Qualifications\nAustralian Citizen or Permanent Resident.\n4+ years",
    "What You'll Bring: Australian Citizenship/Permanent Resident with unrestricted rights to work in Australia",
    "PR/Citizens only",
])
def test_pr_or_citizen_only_skips(text):
    assert kinds(text) == ["visa"]


@pytest.mark.parametrize("text", [
    "Applicants must have full working rights in Australia. No sponsorship available.",
    "Visa sponsorship is not available for this role",
    "We are unable to provide sponsorship",
    "Visa sponsorship is available for the right candidate",
    "We offer 482 sponsorship",
    "You must have the right to work in Australia",
    "Equal opportunity employer. We do not discriminate on race, religion, nationality or citizenship status.",
    "Hiring decisions are made without regard to age, ancestry, citizenship, gender identity.",
    "Nationality, citizenship, and any other factors considered by export control laws",
    "Australian citizens are preferred; however permanent residents will also be considered",
    "you must be an Australian citizen, or a permanent resident, or hold a valid working visa",
])
def test_sponsorship_offers_no_sponsorship_flags_rights_to_work_and_eeo_text_do_not_skip(text):
    assert kinds(text) == []


def test_right_to_work_is_flagged_and_nsw_government_wording_is_not_skipped():
    v = jf.check(job("You must have the right to work in Australia"), ON)
    assert not v.skip and any("right to work" in f for f in v.flags)
    v = jf.check(job("To be eligible you must be an Australian citizen, or a permanent resident, or a New Zealand citizen, or hold a valid visa with work rights"), ON)
    assert not v.skip and v.flags


def test_visa_filter_can_be_turned_off():
    assert kinds("Must be an Australian citizen", jf.Settings(min_salary=0, allow_contract=True, needs_sponsorship=False)) == []


def test_reason_starts_with_the_filter_and_stays_short_before_the_first_semicolon():
    v = jf.check(job("Temporary - until 31 Dec 2026. Salary $102,936 - $113,579 per annum"), ON)
    assert v.skip and v.reason.startswith("Hard skip: ")
    first = v.reason.split(";")[0]
    assert len(first) < 110 and ("salary" in first or "temporary" in first or "contract" in first)
    assert len(v.hits) == 2


def test_fixture_ads_from_review():
    qabi = job("Clerk Grade 5/6 $102,936 - $113,579 per annum + superannuation. Term: Temporary - until 31 Dec 2026 (with the potential to ongoing)")
    assert {h.kind for h in jf.check(qabi, ON).hits} == {"salary", "contract"}
    prysmian = job("Full time. $75,000 - $85,000 + Super")
    assert {h.kind for h in jf.check(prysmian, ON).hits} == {"salary"}
    hellmann = job("Head of QHSE. Full-time permanent. Competitive remuneration")
    assert not jf.check(hellmann, ON).skip
    indie = job("Campervan Fleet Expert. Manage fleet across APAC. 1M+ nights booked, 300,000+ travellers.")
    assert not jf.check(indie, ON).skip


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("JEV_MIN_SALARY_AUD", "120,000")
    monkeypatch.setenv("JEV_ALLOW_CONTRACT", "1")
    monkeypatch.setenv("JEV_NEEDS_SPONSORSHIP", "0")
    assert jf.Settings.from_env() == jf.Settings(120_000, True, False)
    monkeypatch.setenv("JEV_MIN_SALARY_AUD", "junk")
    assert jf.Settings.from_env().min_salary == 150_000


def test_score_job_skips_without_a_jev_call_and_writes_a_reject_row():
    stub = Stub()
    row = js.score_job(stub, job("Salary $75,000 - $85,000 + Super"))
    assert stub.calls == 0 and row["_calls"] == []
    assert (row["JEV_DECISION"], row["ANZSCO_224712_SCORE"], row["error"]) == ("reject", 0, "")
    assert row["JEV_REASON"].startswith("Hard skip: salary") and row["jev_model"] == ""


def test_canary_path_bypasses_the_filters(monkeypatch):
    class Fake:
        calls = 0

        def system_one(self, **kw):
            Fake.calls += 1
            raise RuntimeError("stop")
    monkeypatch.setattr(js.time, "sleep", lambda s: None)
    row = js.score_job(Fake(), job("Salary $75,000 - $85,000"), filters=False)
    assert Fake.calls >= 1 and row["JEV_DECISION"] == "unknown"


def test_rules_fingerprint_ignores_the_filters_so_the_canary_baseline_stays_valid(monkeypatch):
    before = js.rules_fingerprint()
    monkeypatch.setenv("JEV_MIN_SALARY_AUD", "999999")
    assert js.rules_fingerprint() == before and set(before) == {"rules", "prompts"}


def test_hard_skip_row_imports_as_skip_with_the_reason(tmp_path, monkeypatch):
    from job_db import JobDB
    db_path = tmp_path / "database" / "jobs.sqlite"
    db = JobDB(db_path)
    db.conn.execute("INSERT INTO jobs (base_url, ref_id, cluster, title, company, status, first_seen_at, last_seen_at)"
                    " VALUES ('https://x/9', '9', 'seek', 'Planner', 'Acme', 'New', 'x', 'x')")
    db.conn.commit()
    db.close()
    row = js.score_job(Stub(), job("Salary $75,000 - $85,000 + Super", ref_id="9", title="Planner"))
    row.pop("_calls")
    csv_path = tmp_path / "out.csv"
    js.write_csv(csv_path, [row])
    monkeypatch.setenv("JOB_DB_PATH", str(db_path))
    assert js.import_fit_csvs([csv_path])["counts"]["updated"] == 1
    con = sqlite3.connect(db_path)
    status, reason = con.execute("SELECT status, json_extract(metadata_json, '$.jev_reason') FROM jobs").fetchone()
    assert status == "Skip" and reason.startswith("Hard skip: salary")
