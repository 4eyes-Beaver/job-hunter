"""Each run health check, from facts to the row the UI shows. No JEV, no browser."""
from __future__ import annotations

import json
import sys
import types

import pytest

try:
    import typesafe_sdk  # noqa: F401
except ImportError:
    stub = types.ModuleType("typesafe_sdk")
    stub.Choice = stub.Noul = stub.Score = lambda *a, **k: (a, k)
    sys.modules["typesafe_sdk"] = stub

import jev_scorer as js  # noqa: E402
import run_health as rh  # noqa: E402

T = dict(rh.DEFAULTS)


def answers(core: float = 0.9, dq: float = 0.1, family: str = "methods_process_improvement", fs: float = 0.1,
            fit: float = 3.0, **over: float) -> dict:
    a = {f"anzsco_{k}": 0.1 for k in {**js.ANZSCO_CORE, **js.ANZSCO_CONTEXT}}
    a.update({f"anzsco_{k}": core for k in list(js.ANZSCO_CORE)[:3]})
    a.update({k: dq for k in js.DISQUALIFIERS})
    a.update(family=family, fs=fs, fit=fit, **over)
    return a


def job(ref: str, a: dict, **row) -> dict:
    full = rh._answers(json.dumps(a))
    d = js.decide(full, {"company": ""})
    return {"ref_id": ref, "JEV_DECISION": d["decision"], "FIT_SCORE": d["fit"], "ANZSCO_224712_SCORE": d["anzsco"],
            "jev_answers": json.dumps(a), "financial_services_source": "jev", "jev_input_tokens": 1000,
            "jev_latency_ms": 2000, **row}


def test_seek_zero_cards_and_glassdoor_403_are_warnings_not_success():
    logs = {"Bank-only": "[Seek] cards on page: 0\n[LinkedIn] cards on page: 25\n",
            "ANZSCO 224712": "[Glassdoor] BFF blocked status=403 (non-fatal). Other boards still run.\n"
                             "[LinkedIn] cards on page: 10\n"}
    c = rh.board_input(logs, {"Bank-only": "ok", "ANZSCO 224712": "ok"})
    assert c.severity == "warn"
    assert "Seek (Bank-only): 0 cards" in c.detail and "Glassdoor (ANZSCO 224712): HTTP 403" in c.detail


def test_every_board_empty_is_a_fail():
    c = rh.board_input({"Bank-only": "[Seek] cards on page: 0\n[Indeed] HTML search is Cloudflare-blocked\n"},
                       {"Bank-only": "ok"})
    assert c.severity == "fail" and c.detail.startswith("No board gave cards")


def test_boards_with_cards_are_ok():
    assert rh.board_input({"Bank-only": "[Seek] cards on page: 12\n"}, {"Bank-only": "ok"}).severity == "ok"


def test_short_descriptions_over_the_band_fail():
    pack = {str(i): ("x" * 50 if i < 4 else "y" * 400) for i in range(10)}
    c = {x.check: x for x in rh.descriptions(pack, pack, T)}
    assert c["input_descriptions"].severity == "fail" and c["input_descriptions"].detail.startswith("4 of 10")


def test_a_pack_text_shorter_than_the_database_is_truncation():
    pack = {"1": "a" * 300, "2": "b" * 300}
    c = {x.check: x for x in rh.descriptions(pack, {"1": "a" * 900, "2": "b" * 300}, T)}
    assert c["input_truncated"].severity == "fail" and "first: 1" in c["input_truncated"].detail


def test_many_ads_at_one_length_is_a_cap_warning():
    pack = {str(i): "z" * 1800 for i in range(5)} | {"9": "q" * 700}
    c = {x.check: x for x in rh.descriptions(pack, pack, T)}
    assert c["input_truncated"].severity == "warn" and "exactly 1800 characters" in c["input_truncated"].detail


def test_a_partly_scored_pack_in_old_is_a_fail_with_the_count():
    stats = {"p1.json": {"packed": 5, "scored": 3, "imported": {"updated": 3, "rows": 5}}}
    c = {x.check: x for x in rh.process_trace({"p1.json": 5}, stats, {"p1.json"}, 3, "")}
    assert c["trace_archive"].severity == "fail" and "p1.json is in OLD with 3 of 5 rows scored" in c["trace_archive"].detail
    assert c["trace_scored"].severity == "fail" and c["trace_scored"].detail.startswith("3 of 5")


def test_fewer_jobs_in_the_database_than_imported_is_a_fail():
    stats = {"p.json": {"packed": 4, "scored": 4, "imported": {"updated": 4, "rows": 4}}}
    c = {x.check: x for x in rh.process_trace({"p.json": 4}, stats, {"p.json"}, 2, "")}
    assert c["trace_imported"].severity == "fail" and "database holds 2" in c["trace_imported"].detail


def test_scoring_that_never_started_reports_the_run_error():
    c = {x.check: x for x in rh.process_trace({"p.json": 4}, {}, set(), 0, "scorer cannot start: set the key")}
    assert c["trace_scored"].severity == "fail" and "scorer cannot start" in c["trace_scored"].detail


@pytest.mark.parametrize("text,cat", [
    ("HTTPError: 401 Unauthorized", "auth"), ("RateLimitError: 429 Too Many Requests", "rate_limit"),
    ("ReadTimeout: timed out", "timeout"), ("ValidationError: 1 validation error", "schema"),
    ("ConnectionError: reset", "other"), ("", "")])
def test_jev_errors_are_grouped_by_category(text, cat):
    assert js.error_category(text) == cat


def test_any_auth_error_fails_and_rate_limits_warn():
    assert rh.jev_errors({"p": {"errors": {"auth": 2}}}).severity == "fail"
    c = rh.jev_errors({"p": {"errors": {"rate_limit": 3, "timeout": 1}}})
    assert c.severity == "warn" and "3 rate limit (429)" in c.detail and "1 timeout" in c.detail


def _jobs(accept: int, reject: int, unknown: int = 0) -> list[dict]:
    out = [job(f"a{i}", answers()) for i in range(accept)]
    out += [job(f"r{i}", answers(core=0.1, fit=0.0)) for i in range(reject)]
    out += [{"ref_id": f"u{i}", "JEV_DECISION": "unknown"} for i in range(unknown)]
    return out


@pytest.mark.parametrize("accept,reject,sev", [(1, 99, "ok"), (7, 93, "warn"), (20, 80, "fail")])
def test_accept_rate_against_the_eval_band(accept, reject, sev):
    c = {x.check: x for x in rh.drift(_jobs(accept, reject), [], T)}
    assert c["drift_accept_rate"].severity == sev


def test_a_custom_band_from_the_thresholds_file(tmp_path, monkeypatch):
    path = tmp_path / "t.json"
    path.write_text(json.dumps({"accept_rate_warn": 0.5, "accept_rate_fail": 0.6, "not_a_key": 1}))
    monkeypatch.setenv("JOB_HEALTH_THRESHOLDS", str(path))
    t = rh.thresholds()
    assert t["accept_rate_warn"] == 0.5 and "not_a_key" not in t
    assert {x.check: x for x in rh.drift(_jobs(20, 80), [], t)}["drift_accept_rate"].severity == "ok"


def test_many_unknowns_fail():
    c = {x.check: x for x in rh.drift(_jobs(1, 5, unknown=4), [], T)}
    assert c["drift_unknown"].severity == "fail" and c["drift_unknown"].detail.startswith("4 of 10")


def test_a_fit_median_far_from_recent_runs_warns():
    c = {x.check: x for x in rh.drift(_jobs(1, 9), [20.0, 22.0, 21.0], T)}
    assert c["drift_fit"].severity == "warn" and "against 21.0" in c["drift_fit"].detail


def test_a_deciding_answer_near_0_55_is_flagged_for_review():
    near = job("n1", answers(ex_product=0.58))
    far = job("f1", answers())
    flags, c = rh.review_flags([near, far], T)
    assert [(f.ref_id, f.flag) for f in flags] == [("n1", "near_threshold")]
    assert "ex_product 0.58" in flags[0].detail
    assert {x.check: x for x in c}["review_near_threshold"].value == 1


def test_a_probability_near_0_55_that_cannot_change_the_decision_is_not_flagged():
    flags, _ = rh.review_flags([job("x", answers(**{"anzsco_t8": 0.56}))], T)
    assert flags == []


def test_accept_with_a_disallowed_family_is_a_contradiction_and_fails():
    bad = {**job("c1", answers()), "JEV_DECISION": "accept", "jev_answers": json.dumps(answers(family="engineering"))}
    flags, c = rh.review_flags([bad], T)
    assert ("c1", "contradiction") in [(f.ref_id, f.flag) for f in flags]
    assert {x.check: x for x in c}["review_contradiction"].severity == "fail"


def test_accept_of_an_engineering_family_job_with_an_ai_title_is_not_a_contradiction():
    a = answers(family="engineering")
    j = {**job("r1", a), "title": "APAC AI Lead Architect (Finance)", "JEV_DECISION": "accept",
         "ANZSCO_224712_SCORE": 50}
    flags, c = rh.review_flags([j], T)
    assert [f for f in flags if f.flag == "contradiction"] == []
    assert {x.check: x for x in c}["review_contradiction"].severity == "ok"


def test_roster_and_jev_disagreeing_on_financial_services_warns():
    j = {**job("b1", answers(fs=0.05)), "financial_services_source": "roster"}
    flags, c = rh.review_flags([j], T)
    assert [(f.ref_id, f.flag) for f in flags] == [("b1", "fs_disagree")]
    assert {x.check: x for x in c}["review_fs_disagree"].severity == "warn"


FP = {"rules": "r1", "prompts": "p1"}


def _canary_row(ref: str, a: dict) -> dict:
    return {**job(ref, a), "error": "", "jev_model": "jev-latest"}


def test_first_canary_records_the_baseline():
    c = rh.canary([_canary_row("g1", answers())], {}, T)
    assert c.severity == "ok" and "Baseline recorded" in c.detail


def test_a_flipped_golden_decision_fails():
    base = {"g1": {"decision": "accept", "answers": answers(), "fingerprint": FP}}
    c = rh.canary([_canary_row("g1", answers(core=0.1, fit=0.0))], base, T, FP)
    assert c.severity == "fail" and "g1 accept -> reject" in c.detail and "JEV behaviour changed" in c.detail


def test_a_probability_shift_over_0_1_fails_even_without_a_flip():
    base = {"g1": {"decision": "accept", "answers": answers(), "fingerprint": FP}}
    c = rh.canary([_canary_row("g1", answers(dq=0.25))], base, T, FP)
    assert c.severity == "fail" and c.value == pytest.approx(0.15)


def test_the_same_golden_answers_are_ok():
    base = {"g1": {"decision": "accept", "answers": answers()}}
    assert rh.canary([_canary_row("g1", answers(dq=0.15))], base, T).severity == "ok"


def _fp_base(**over) -> dict:
    return {"g1": {"decision": "accept", "answers": answers(), "model": "jev-1", "fingerprint": FP, **over}}


def _flipped() -> list[dict]:
    """g1 was accepted. Now it is rejected on moved answers."""
    return [{**_canary_row("g1", answers(core=0.1, fit=0.0)), "title": "Senior Change Manager", "company": "Westpac", "jev_model": "jev-1"}]


def _rules_flip_base() -> dict:
    """The answers are unchanged; only the decision differs, as after a change of the rules."""
    return _fp_base(decision="reject")


def _same_answers_row() -> list[dict]:
    return [{**_canary_row("g1", answers()), "title": "Senior Change Manager", "company": "Westpac", "jev_model": "jev-1"}]


def test_a_flip_with_the_same_rules_fails():
    c = rh.canary(_flipped(), _fp_base(), T, FP)
    assert c.severity == "fail" and "g1 accept -> reject (Senior Change Manager, Westpac)" in c.detail and c.observed == "1 flips"


def test_a_flip_after_the_rules_changed_warns_and_lists_the_flip():
    c = rh.canary(_same_answers_row(), _rules_flip_base(), T, {**FP, "rules": "r2"})
    assert c.severity == "warn" and c.detail.startswith("rules changed since baseline (rules); 1 flips: g1 reject -> accept")
    assert "--rebaseline-canary" in c.detail


def test_a_flip_after_the_prompts_changed_warns_even_with_shifted_answers():
    c = rh.canary(_flipped(), _fp_base(), T, {**FP, "prompts": "p2"})
    assert c.severity == "warn" and "(prompts)" in c.detail


def test_a_rules_change_does_not_hide_answers_that_moved_with_the_same_prompts():
    row = [{**_canary_row("g1", answers(dq=0.4)), "jev_model": "jev-1"}]
    assert rh.canary(row, _fp_base(), T, {**FP, "rules": "r2"}).severity == "fail"


def test_a_model_change_with_a_flip_fails_and_names_the_models_even_when_rules_changed():
    rows = [{**r, "jev_model": "jev-2"} for r in _flipped()]
    c = rh.canary(rows, _fp_base(), T, {**FP, "rules": "r2"})
    assert c.severity == "fail" and "model jev-1 -> jev-2" in c.detail and "not explained" in c.detail
    assert rh.canary(rows, _fp_base(), T, FP).severity == "fail"


def test_a_baseline_without_a_fingerprint_warns_with_rules_unknown():
    base = _rules_flip_base()
    base["g1"].pop("fingerprint")
    c = rh.canary(_same_answers_row(), base, T, FP)
    assert c.severity == "warn" and c.detail.startswith("rules unknown") and "1 flips" in c.detail


def test_no_flip_passes_even_when_the_rules_changed():
    rows = [{**_canary_row("g1", answers(dq=0.15)), "jev_model": "jev-1"}]
    assert rh.canary(rows, _fp_base(), T, {**FP, "rules": "r2"}).severity == "ok"


def test_the_fingerprint_follows_the_decision_rules_and_the_prompts(monkeypatch):
    base = js.rules_fingerprint()
    assert base == js.rules_fingerprint() and set(base) == {"rules", "prompts"}
    monkeypatch.setattr(js, "ALLOWED_FAMILIES", js.ALLOWED_FAMILIES | {"engineering"})
    assert js.rules_fingerprint() == {**base, "rules": js.rules_fingerprint()["rules"]} != base
    monkeypatch.setattr(js, "FIT_QUESTION", js.FIT_QUESTION + " Changed.")
    assert js.rules_fingerprint()["prompts"] != base["prompts"]


def test_a_model_change_warns():
    assert rh.model_check(["jev-2"], "jev-1").severity == "warn"
    assert rh.model_check(["jev-1"], "jev-1").severity == "ok"


def test_latency_and_tokens_twice_the_recent_runs_warn_only():
    jobs = [{**job(str(i), answers()), "jev_latency_ms": 9000, "jev_input_tokens": 5000} for i in range(10)]
    c = {x.check: x for x in rh.cost(jobs, {"latency_p95": [3000.0], "tokens_per_job": [2000.0]}, T)}
    assert c["latency_p95"].severity == "warn" and c["tokens_per_job"].severity == "warn"
    c = {x.check: x for x in rh.cost(jobs, {}, T)}
    assert c["latency_p95"].severity == "ok" and "p95 9.0 s" in c["latency_p95"].detail


def test_a_rescored_job_loses_its_old_flags(tmp_path):
    conn = rh.connect(tmp_path / "jobs.sqlite")
    rh.save(conn, "r1", [rh.Check("canary", "ok", "same")], [rh.Flag("7", "near_threshold", "near")], {"7"})
    assert rh.flags_for(conn, ["7"])["7"][0]["flag"] == "near_threshold"
    rh.save(conn, "r2", [rh.Check("canary", "ok", "same")], [], {"7"})
    assert rh.flags_for(conn, ["7"]) == {}
    assert rh.summaries(conn, ["r1", "r2"]) == {"r1": {"ok": 1}, "r2": {"ok": 1}}
