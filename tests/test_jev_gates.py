"""Gates for a required certificate and for a zero-overlap industry (decided by the user, 2026-11-23)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import jev_rules as r  # noqa: E402

FILLER = "Lead process improvement across operations and banking teams.\n" * 8


def ad(title, body):
    return {"title": title, "description": FILLER + body}


def judge(title, body):
    return r.judge(ad(title, body), "methods_process_improvement", 80, 80)


def test_required_itil_certificate_skips():
    t, why = judge("Senior Service Delivery Manager", "You'll do well here if you have:\nITIL 4 Foundation or Practitioner certification\n")
    assert t == "skip" and "certificate" in why


def test_itil_as_desirable_or_with_an_alternative_does_not_skip():
    assert judge("Senior Service Delivery Manager", "Desirable: ITIL certification\n")[0] != "skip"
    assert judge("Senior Service Delivery Manager", "ITIL certification or Lean Six Sigma certification\n")[0] != "skip"
    assert judge("Senior Service Delivery Manager", "Experience applying ITIL practices\n")[0] != "skip"


def test_clear_medical_requirement_skips():
    body = "At least 4 years of experience in a similar Quality role within the medical device industry.\n"
    t, why = judge("Senior Process Manager", body)
    assert t == "skip" and "industry" in why
    t, why = judge("Senior Process Manager", "Demonstrated experience applying ISO 13485, 21 CFR Part 820 and MDSAP requirements.\n")
    assert t == "skip" and "industry" in why


def test_medical_alternatives_only_skip_but_a_finance_alternative_rescues():
    assert judge("Senior Process Manager", "Experience in medical devices or pharmaceutical operations.")[0] == "skip"
    mixed = "Experience in medical devices, banking or financial services.\n"
    assert judge("Senior Process Manager", mixed)[0] != "skip"


def test_general_health_experience_is_not_a_skip():
    assert judge("Senior Process Manager", "Experience within Aged Care or Health organisations.")[0] != "skip"


def test_medical_term_in_a_nonrequirement_line_does_not_skip():
    assert judge("Senior Process Manager", "We also support a medical centre fundraiser.\n")[0] != "skip"
    assert judge("Senior Process Manager", "Desirable: experience in medical device environments.\n")[0] != "skip"


def test_title_rules_from_the_user_answers():
    assert r.judge(ad("Lead Process Improvement", ""), "methods_process_improvement", 80, 80)[0] != "skip"
    assert r.judge(ad("Customer Experience Specialist", ""), "methods_process_improvement", 80, 80)[0] == "skip"
    assert r.judge(ad("AI Risk Manager", ""), "methods_process_improvement", 80, 80)[0] != "skip"
