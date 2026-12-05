"""Impact metrics (finding 8) and the funnel interview count. Pure functions, no database."""
from datetime import datetime, timezone

import impact

NOW = datetime(2026, 10, 25, 12, tzinfo=timezone.utc)


def row(status, meta=None, jev=None, seen="2026-10-01T00:00:00+00:00"):
    return {"status": status, "metadata": meta or {}, "jev_decision": jev, "first_seen_at": seen, "last_seen_at": seen}


def test_rejection_after_interview_still_counts_as_an_interview_and_a_reply():
    rows = [
        row("Interview", {"applied_at": "2026-10-20T00:00:00+00:00", "interview_at": "2026-10-22T00:00:00+00:00"}),
        row("Rejected", {"applied_at": "2026-10-10T00:00:00+00:00", "interview_at": "2026-10-12T00:00:00+00:00",
                         "rejected_at": "2026-10-15T00:00:00+00:00"}),
        row("Rejected", {"applied_at": "2026-10-10T00:00:00+00:00", "rejected_at": "2026-10-11T00:00:00+00:00"}),
        row("Applied", {"applied_at": "2026-10-21T00:00:00+00:00"}),
        row("No Reply after applied", {"applied_at": "2026-09-01T00:00:00+00:00"}),
        row("Passed"),
    ]
    got = impact.impact(rows, NOW)
    assert got["applied"] == 5
    assert got["interviews"] == 2, "the rejection after an interview is not lost"
    assert got["replied"] == 3
    assert got["reply_rate"] == 3 / 5 and got["interview_rate"] == 2 / 5


def test_applications_per_week_has_every_week_oldest_first():
    rows = [row("Applied", {"applied_at": "2026-10-20T09:00:00+00:00"}),
            row("Interview", {"applied_at": "2026-10-19T00:00:00+00:00"}),
            row("Applied", {"applied_at": "2026-10-13T00:00:00+00:00"}),
            row("Applied", {"applied_at": "2025-01-01T00:00:00+00:00"}),
            row("Passed", {"applied_at": "2026-10-20T00:00:00+00:00"})]
    weeks = impact.applications_per_week(rows, NOW)
    assert len(weeks) == 12 and weeks[-1] == {"week": "2026-10-19", "count": 2}
    assert weeks[-2] == {"week": "2026-10-12", "count": 1}
    assert sum(w["count"] for w in weeks) == 3


def test_days_to_decision_counts_only_your_first_triage_move():
    hist = lambda *h: {"status_history": list(h)}
    rows = [
        row("Passed", hist({"at": "2026-10-03T00:00:00+00:00", "from": "Pending Review", "to": "Passed", "by": "user"})),
        row("Applied", hist({"at": "2026-10-02T00:00:00+00:00", "from": "New", "to": "Pending Review", "by": "jev"},
                            {"at": "2026-10-05T00:00:00+00:00", "from": "Pending Review", "to": "Applied", "by": "user"},
                            {"at": "2026-10-09T00:00:00+00:00", "from": "Applied", "to": "Interview", "by": "user"})),
        row("Skip", hist({"at": "2026-10-02T00:00:00+00:00", "from": "New", "to": "Skip", "by": "jev"})),
        row("Passed", hist({"at": "2026-10-02T00:00:00+00:00", "from": "New", "to": "Passed"})),
    ]
    med, n = impact.days_to_decision(rows)
    assert n == 2 and med == 3.0


def test_jev_agreement_compares_accept_with_yes_and_reject_with_passed():
    rows = [row("Applied", jev="accept"), row("Passed", jev="reject"), row("Passed", jev="accept"),
            row("Watch", jev="reject"), row("Pending Review", jev="accept"), row("Skip", jev="reject"),
            row("Applied", jev=None)]
    got = impact.jev_agreement(rows)
    assert got == {"n": 4, "agree": 2, "rate": 0.5, "accept_but_passed": 1, "reject_but_kept": 1}


def test_no_applications_gives_no_rates():
    got = impact.impact([row("New")], NOW)
    assert got["reply_rate"] is None and got["interview_rate"] is None and got["days_to_decision_median"] is None


def app(status, board="linkedin", lane="AI", fit="85", title="Senior Manager X", **meta):
    return {**row(status, {"applied_at": "2026-10-10T00:00:00+00:00", "lane": lane, "FIT_SCORE": fit, **meta}),
            "cluster": board, "title": title}


def by_key(rows):
    return {g["key"]: g for g in rows}


def test_conversion_by_board_counts_applications_replies_and_interviews():
    rows = [app("Interview", interview_at="2026-10-12T00:00:00+00:00"), app("Rejected", rejected_at="2026-10-12T00:00:00+00:00"),
            app("No Reply after applied"), app("Applied", board="indeed"), row("Passed")]
    got = by_key(impact.conversion(rows)["by_board"])
    assert (got["linkedin"]["applied"], got["linkedin"]["replied"], got["linkedin"]["interviews"]) == (3, 2, 1)
    assert got["linkedin"]["reply_rate"] == 2 / 3
    assert got["indeed"]["applied"] == 1 and "(none)" not in got, "a Passed job is not an application"


def test_conversion_marks_small_samples_and_groups_by_fit_band_and_level():
    rows = [app("Rejected", fit="85", title="Head of AI", rejected_at="2026-10-12T00:00:00+00:00"),
            app("No Reply after applied", fit="35", title="Process Analyst"),
            app("No Reply after applied", fit="55", title="Process Manager")]
    c = impact.conversion(rows)
    assert all(g["low_n"] for g in c["by_board"]), "under 5 applications is flagged"
    assert set(by_key(c["by_fit_band"])) == {"80+", "<40", "40-59"}
    assert set(by_key(c["by_level"])) == {"Director", "Analyst", "Manager"}


def test_attention_counts_stale_pending_review_and_applications_without_a_logged_date():
    old = "2026-10-01T00:00:00+00:00"
    rows = [row("Pending Review", seen=old), row("Pending Review", seen="2026-10-20T00:00:00+00:00"),
            row("Applied", {"applied_at": "2026-10-20T00:00:00+00:00"}), row("Applied"), row("Passed", seen=old)]
    assert impact.attention(rows, NOW) == {"stale_pending": 1, "missing_applied_at": 1}


def test_weekly_target_is_20_and_this_week_counts_applications():
    rows = [row("Applied", {"applied_at": "2026-10-22T00:00:00+00:00"})]
    got = impact.impact(rows, NOW)
    assert (got["target_per_week"], got["applied_this_week"]) == (20, 1)
