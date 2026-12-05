---
name: jev-review-labels
description: Use when analysing job status labels or tuning the JEV score. Holds the user's confirmed meaning of each status and the rules for test-first work.
---

# JEV review labels (decided by user, 2026-11-14)

- Applied, "No Reply after applied", Rejected, Interview = jobs the user wanted. Rejected means the EMPLOYER said no.
- Pending Review = JEV accepted it. The user has not decided. Not ground truth.
- Passed = the user said "No" by hand. Use for false-positive analysis.
- Skip = the system said "No". Use for false-negative checks.
- Title enum: Analyst, Senior Analyst, Manager, Senior Manager, Head, Director. Lead = Manager or Director (JD decides). Principal = Senior Manager or Head. Associate or Specialist = Analyst. Consultant unknown: likely Senior Analyst. If unsure, write a list for the user.
- Industry: ABS ANZSIC divisions.
- Keywords: 30 per job, typed (skill/cert/experience/duty), with match/gap against Master_Resume.json.
- Output scope: the 4 reviewed statuses plus Pending Review.
- Rules: back up the DB. Test on a copy. Analyse and show patterns before any production change. Use Haiku sub-agents for bulk extraction, or write a plan.
- Mistake to avoid: do not treat Pending Review as the user's verdict.

## Decisions by the user, 2026-11-15 (answers to the pattern report)
- Consulting-house jobs (EY, Accenture, Mastercard, NTT): keep as "review". Do not block.
- Business Analyst: allow only "Senior Business Analyst" or above, and only as "review".
- Resilience and risk jobs: the user does NOT want them. Block. Compliance, audit and credit risk also have no experience: add a domain-gap filter.
- Project/program management, client consulting, operations processing: allowed from now on (remove from family reject list).
- ANZSCO score: lower weight. Fit score leads the tier.
- Pure Analyst title (no Senior, no Manager): straight NO (too junior).
- Contract and day work: now wanted. Remove the contract hard skip.
- Visa: skip a job only if the ad says explicitly "citizen/PR only". Otherwise no visa problem. Any positive sponsorship text: auto highlight and boost fit rank.
- Haiku 5.5 sub-agents are approved for bulk tagging. Work on a test copy first. Production changes need a separate approval after test results.

## Decisions by the user, 2026-11-15 (second block)
- Consulting-house employers (EY, Accenture, Deloitte, NTT, Mastercard and peers): block.
- "AI Business Analyst" and any Business Analyst below Senior: block.
- Test rule changes on copies in local_only/jev_v2_test. Replay stored JEV answers. Do not call the LLM and do not edit production without separate approval.
- A rules-only result (no JEV answers) shows recall only. Never report it as a false-positive rate.
- ANZSCO 224712 score uses duties only, never the title. Title rules (level, BA, domain) are separate gates. Test by re-scoring the ad without the Title line.
- line_or_executive_manager family is allowed. Engineering family with a process/AI enablement/transformation title goes to review, not skip.
- Consulting houses are not blocked (reversed 2026-11-15).
- v2 rules are committed on branch dev001/jev-v2-rules of job_hunter (not main). Do merge work from the fresh clone.

## Decisions by the user, 2026-11-23
- Required certificate not in Master_Resume (ITIL 4 first): skip. An OR alternative on the same line, or a "desirable" line, does not skip.
- Zero-overlap industry experience (medical device, ISO 13485, 21 CFR, MDSAP, TGA, FDA, medical records, clinical trial, pharmaceutical): skip. Many ads write OR lists, so a line that also names bank, finance, payments, insurance, wealth, fintech or consulting is kept. General health or aged care is NOT zero overlap (the user applied to such roles).
- Title: "Lead" is wanted (Manager level). A pure Specialist, Officer or Analyst title is too junior (bank analyst grade, 100-120K). The word "Lead" inside the ad body does not lift a Specialist title.
- Risk title with an AI link (for example "AI Risk Manager") passes. Pure risk, compliance and audit titles skip.
- The 9 jobs the user reviewed on 2026-11-23 were set to Passed after a DB backup (jobs_backup_20261123.sqlite).

## Errors to avoid
- Production runs of 20-22 Nov used a branch without jev_rules.py, so v2 gates did not run. Before judging a leak, check that the run branch contains jev_rules.py.
- Cross-source duplicates exist (TPG on LinkedIn and Indeed). Employment Hero Indeed row held the Novigi ad text. Both are open.
- When a Python edit script runs inside a bash heredoc, a double backslash can collapse and turn the regex word-boundary into a backspace character. Use the Edit tool for regex lines and run the tests.

## Decisions by the user, 2026-11-29 (BizOps review)
- The system must help the outcome: CV, cover letter and LinkedIn message are in scope. Track which asset went with each application.
- Target: 20 applications a week.
- Keep "No Reply after applied" at 14 days. Over 30 days since applying = new status "likely auto-filtered".
- Indeed volume stays. Low interview count is probably sample size.
- Pending Review older than 14 days: auto-pass (OPEN CONFLICT: Passed means "user said no by hand". Needs a marker or another status. Not built yet).
- Business Analyst without Senior prefix: kick out of Pending Review.
- Add rejection reason and referral contact fields.
- Fit score decides the queue order. Data 2026-11-29: fit 80+ gives 65-100% wanted, fit under 30 gives about 0%. ANZSCO does not separate.
- Mistake to avoid: 20 of 53 JEV-scored wanted jobs were first Skipped by old v1 rules (ANZSCO 0, family disqualified). Check Skip jobs with fit 70+ before adding any new gate.

## Decisions by the user, 2026-11-29 (second block)
- Auto-pass after 14 days in Pending Review: write a history marker ("auto, 14 days"). Analyses must ignore these rows as user verdicts.
- New status "likely auto-filtered" (over 30 days since applying). Follow-up reminders stop only at that point.
- Rejection reason and referral contact fields: accepted as proposed (reasons: auto-filter, too junior, no sponsorship, skills gap, position closed, other; referral: name, role, channel, date).
- CV and resume build-in: sources are claude/Script and Skill, claude/resume-engine/data/Master_Resume.json, claude/CV_PRODUCTION_GUARDRAIL.md.
- Replay method that works: copy jobs.sqlite, rebuild answers from jev_calls (answers_json holds noul probabilities, fit_score is x25), call jev_scorer.decide from job_hunter. Do not use python -I (typesafe_sdk is not found).

## Done on 2026-11-29 (user approved A, B and C)
- C: ex_product no longer rejects a title with "AI", "transformation" or "automation" (PRODUCT_RESCUE in jev_scorer.py). Plain "process improvement" titles are NOT rescued (two old tests proved the rescue was too wide).
- A: 8 Pending Review jobs moved to Skip. B: 158 Skip jobs moved to Pending Review (first seen within 14 days, or within 30 days with fit 60 or more). Both by=system, force, with a note in status_history.
- Backup before the move: local_only/database/jobs_backup_20261129.sqlite. Apply script: scratchpad apply_ab.py (dry run default).
- Order that worked: dry run, apply on a copy, compare counts, backup, apply on production, integrity check.
- Error: an edit script in a bash heredoc turned backslash-b into a backspace character again. Build the character with chr(92), or use the Edit tool, then check with cat -A.
- Test environment lacks fastapi and bs4: 14 test files do not collect. Run the JEV test files only (test_jev_*.py) until the packages are installed.


## Decisions by the user, 2026-11-29 (status clock)
- Applied over 14 days = No Reply after applied. Over 30 days = Likely Auto-Filtered (follow-up stops). Weekly target = 20 applications.
- A test fixture dated 2020 now lands in Likely Auto-Filtered. Do not expect No Reply from old fixtures.
- When a test file ends with a different test than you expect, add asserts with an anchor string, not an append.

## AI delivery roles (decided by user, 2026-12-02)
- Business-side AI roles (AI Lead, AI transformation, AI adoption and enablement) are wanted. Family `ai_delivery_enablement` is allowed and can reach highlight by score. The Director, Head and Other level cap still applies.
- Searches stay Sydney only. A Melbourne remote role was a one-off. No recruiter-message intake.
- run_health `review_contradiction` must not flag an engineering-family accept whose title matches the AI or transformation rescue (jev_rules.IMPROVE). That was a false alarm on job 96223451.
- Changing families or allowed families changes the rules fingerprint. The canary then warns. Replay the labelled jobs first, then run `python run_health.py --rebaseline-canary` only if the flips are intended.

## Decisions by the user, 2026-12-02 (Pending Review batch review)
- "Manager" in a title means manager level. level_from_title stays as it is.
- The KYC, FinCrime and AML domain gate applies only when the ad heavily lists that experience as a must. Not on the title alone. Transformation roles fit the user's bucket.
- Hands-on roles are not auto-demoted.
- A salary estimate near 120K is too low: Passed by hand.
- Repost of a Rejected job: skip it. find_soft_duplicate blocks a match with status Rejected even outside the 14-day repost window. Example: Mirvac 4481179367 (Rejected 2026-11-02) and its repost 4496673731.
- Link check before action: Seek and Indeed through Firecrawl scrape (maxAge 0). LinkedIn through the guest endpoint jobs-guest/jobPosting/{id} with 12 to 30 seconds between requests (HTTP 429 comes fast). Closed text: "No longer accepting applications". Firecrawl refuses LinkedIn. Claude-in-Chrome was not connected.
- A closed link goes to Skip (by=system, note with the date). A cross-board duplicate goes to Skip with the note "duplicate of <ref>"; keep the row whose link is open.
- "Over 14 days" means the age of the ad (posted_at, else first_seen_at), not queue time. Ads older than 14 days leave Pending Review for Skip with the note "ad older than 14 days (posted or first seen <date>)". 91 rows moved on 2026-12-02.
- Every move to Skip needs a reason in the status_history note. No move without a note.
- The duplicate scan must compare Pending Review rows against rows in EVERY status, especially Applied. Example: Seek 95944283 duplicates the Applied Indeed aa56d943cd782cd3 (NobleOak). Cross-board text differs, so match on normalised title + company plus description similarity of 0.9 or more, then check the rest by hand.
- Indeed: plain requests give HTTP 401. Use Firecrawl scrape with formats ["query"] and maxAge 0. An Indeed sign-in page means unknown, not closed. Report unknown rows as unchecked. eFinancialCareers plain requests are a weak check.
- Link scan of 2026-12-02 on the 135 remaining rows: Seek 8 closed, Indeed 7 expired, LinkedIn 2 closed. 17 moved to Skip. 3 Indeed rows stayed unchecked (sign-in page): c8220e1458c3d13f, a89ffb012a72abd8, 9364869267ce8067.
