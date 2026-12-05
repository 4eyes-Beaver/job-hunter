from job_db import soft_fingerprint


def test_leading_board_heading_does_not_split_duplicates():
    body = "TPG Telecom started with a belief that we can make things better for Australians. " * 4
    a = soft_fingerprint("CX Specialist", "TPG Telecom", "Job Description\n" + body)
    b = soft_fingerprint("CX Specialist", "TPG Telecom", body)
    c = soft_fingerprint("CX Specialist", "TPG Telecom", "AI Job Summary\n\n" + body)
    assert a == b == c


def test_in_australia_suffix_is_noise():
    assert soft_fingerprint("T", "BDO in Australia", "x") == soft_fingerprint("T", "BDO", "x")


def test_different_jobs_stay_different():
    assert soft_fingerprint("A", "BDO", "x") != soft_fingerprint("B", "BDO", "x")


def _job(ref, days_ago_text):
    return {"source": "linkedin", "ref_id": ref, "link": f"https://www.linkedin.com/jobs/view/{ref}",
            "title": "Senior Analyst", "company": "Mirvac", "description": "Same ad text " * 30,
            "posted_at": days_ago_text}


def test_repost_of_rejected_job_is_blocked_after_the_repost_window(tmp_path):
    import pytest
    from job_db import JobDB, SoftDuplicateError
    db = JobDB(str(tmp_path / "t.sqlite"))
    old = _job("1001", "2026-11-01")
    db.register(old, status="New")
    db.set_status(old["link"].split("?")[0], "1001", "Rejected", force=True, by="user")
    with pytest.raises(SoftDuplicateError):
        db.register(_job("1002", "2026-12-01"), status="New")
    db.close()


def test_repost_of_passed_job_after_the_window_is_a_new_posting(tmp_path):
    from job_db import JobDB
    db = JobDB(str(tmp_path / "t.sqlite"))
    old = _job("2001", "2026-11-01")
    db.register(old, status="New")
    db.set_status(old["link"].split("?")[0], "2001", "Passed", force=True, by="user")
    db.register(_job("2002", "2026-12-01"), status="New")
    db.close()
