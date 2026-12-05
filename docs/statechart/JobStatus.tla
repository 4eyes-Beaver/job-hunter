---------------------------- MODULE JobStatus ----------------------------
\* One listing's status in jobs.sqlite, as the code at 4eyes-Beaver/job-hunter@356a4d5 moves it.
\* One change from 356a4d5: a score-0 import (a JEV reject) sets Skip, not Passed
\* (job_db.SCORER_REJECT_STATUS, jev_scorer.import_fit_csvs, fit_csv.apply_fit_csvs; branch feat/jev-reject-skip).
\* Skip = skipped by JEV or by you; Passed = your own pass; Rejected = the employer rejected you.
\* The person who reads the chart is the operator who runs the job search.

VARIABLES
    status,     \* jobs.status column (job_db.py:397); "Absent" = no row yet
    decided,    \* ghost: the last status the operator set by hand; "none" before that
    appliedAt,  \* metadata_json.applied_at (job_db.py:725): "none", "fresh" (under 14 days), "old"
    lastApply,  \* ghost: time since the operator last set Applied: "never", "recent", "old"
    inPack,     \* an auto-score pack holds this row and has not been imported (pipeline.py:102-131)
    csvScore    \* the ANZSCO score in the scorer CSV kept in exports/packs/CSV/OLD_CSV (jev_scorer.py import_fit_csvs)

vars == <<status, decided, appliedAt, lastApply, inPack, csvScore>>

Targets == {"Pending Review", "Passed", "Applied", "Interview", "Rejected"}
Protected == {"Passed", "Applied", "Interview", "Rejected"}          \* job_db.py:98
SemiProtected == {"Pending Review"}                                   \* job_db.py:105
Blocked == Protected \cup SemiProtected                               \* job_db.py:172-177
AllowedForward == [s \in {"Applied", "Interview"} |->
                     IF s = "Applied" THEN {"Interview", "Rejected"}
                     ELSE {"Rejected", "Applied"}]                    \* job_db.py:100-103

\* job_db.py:180-192, status_write_allowed with force=False
WriteAllowed(cur, nxt) ==
    \/ cur = nxt
    \/ cur \in DOMAIN AllowedForward /\ nxt \in AllowedForward[cur]
    \/ cur \notin Blocked

\* job_db.py USER_FORWARD: your own triage of Pending Review passes without Unlock. The model's
\* Targets hold only Passed and Applied of that set (Apply, Watch and Skip are not modelled targets).
\* Automation (scorer import, chat import, reset) still uses WriteAllowed, so it cannot move Pending Review.
UserForward == [s \in {"Pending Review"} |-> {"Passed", "Applied"}]
UserWriteAllowed(cur, nxt) ==
    \/ WriteAllowed(cur, nxt)
    \/ cur \in DOMAIN UserForward /\ nxt \in UserForward[cur]

\* job_db.py:722-732, the metadata stamps set_status writes
Stamp(t) ==
    IF t \in {"Applied", "Rejected"} /\ appliedAt = "none" THEN "fresh" ELSE appliedAt

Init ==
    /\ status = "Absent"
    /\ decided = "none"
    /\ appliedAt = "none"
    /\ lastApply = "never"
    /\ inPack = FALSE
    /\ csvScore = "none"

\* job_scraper.py:402-405 -> job_db.py:584-611: a listing not seen before is inserted as New.
\* A listing seen again only bumps last_seen_at (job_db.py:634-641), so it is not a step here.
ScrapeInsert ==
    /\ status = "Absent"                                   \* job_db.py:637
    /\ status' = "New"                                     \* job_scraper.py:405
    /\ UNCHANGED <<decided, appliedAt, lastApply, inPack, csvScore>>

SetByHand(t) ==
    /\ status' = t
    /\ decided' = t
    /\ appliedAt' = Stamp(t)
    /\ lastApply' = IF t = "Applied" /\ status # "Applied" THEN "recent" ELSE lastApply
    /\ UNCHANGED <<inPack, csvScore>>

\* Single-click status in the old React Inbox (ui/, deleted in T5; see git history) -> api.py:118-125,
\* or update_status.py / pipeline.py status without --force (update_status.py:84).
ClickStatus ==
    \E t \in Targets :
        /\ status # "Absent"                               \* job_db.py:715-716
        /\ UserWriteAllowed(status, t)                     \* job_db.py set_status(by=BY_USER)
        /\ SetByHand(t)

\* Bulk status in the old React Inbox (ui/, deleted in T5; see git history), or the Streamlit
\* "Unlock protected / reviewed status" box (app.py:264, app.py:403), or --force.
UnlockStatus ==
    \E t \in Targets :
        /\ status # "Absent"                               \* job_db.py:715-716
        /\ ~UserWriteAllowed(status, t)                    \* a forced write the lock would refuse
        /\ SetByHand(t)

\* Auto-score (pipeline.py:102-131) packs New / Apply / Watch rows and writes the progress file.
\* The scorer then runs for minutes, or resumes later from scoring_progress.json (pipeline.py:97-100).
PackForScoring ==
    /\ status \in {"New", "Apply"}                         \* pipeline.py:102-106
    /\ ~inPack
    /\ inPack' = TRUE
    /\ UNCHANGED <<status, decided, appliedAt, lastApply, csvScore>>

\* The scorer imports its CSV with import_fit_csvs (jev_scorer.py:562, 386).
\* It reads the row's status now, not the status the pack saw.
ScorerImport ==
    /\ inPack
    /\ \E score \in {"zero", "positive"} :
        LET target == IF score = "zero" THEN "Skip" ELSE "Pending Review" IN   \* SCORER_REJECT_STATUS
        /\ csvScore' = score
        /\ inPack' = FALSE
        /\ status' = IF status \in {"Applied", "Interview", "Rejected", "No Reply after applied"}   \* :654, :698
                     THEN status
                     ELSE target                           \* :702-704, force when current # target
        /\ UNCHANGED <<decided, appliedAt, lastApply>>

\* The operator drops the kept scorer CSV on the Streamlit Score page (app.py:572-581, 78-154).
\* Its live set has no "No Reply after applied" (app.py:82).
DropScoreCsv ==
    /\ csvScore # "none"
    /\ status # "Absent"                                   \* app.py:113
    /\ LET target == IF csvScore = "zero" THEN "Skip" ELSE "Pending Review" IN   \* fit_csv.py SCORER_REJECT_STATUS
        status' = IF status \in {"Applied", "Interview", "Rejected"}   \* app.py:82, app.py:119
                  THEN status
                  ELSE target                              \* app.py:123-125, force when current # target
    /\ UNCHANGED <<decided, appliedAt, lastApply, inPack, csvScore>>

\* pipeline.py import --apply-status -> import_scores.py:352-389 -> job_db.py:785-831.
ImportChatWithStatus ==
    /\ status # "Absent"                                   \* import_scores.py:341-346
    /\ status \notin Blocked                               \* import_scores.py:367-375; job_db.py:797-806
    /\ \E d \in {"Apply", "Skip"} :                        \* import_scores.py:352, 366
        /\ status' = d
        /\ UNCHANGED <<decided, appliedAt, lastApply, inPack, csvScore>>

\* pipeline.py reset-scores -> import_scores.py:52-80 (status back to New).
ResetScores ==
    /\ status # "Absent"
    /\ status \notin Blocked                               \* import_scores.py:60
    /\ status # "New"                                      \* import_scores.py:66, 71-72 (a New row with no scores is not touched)
    /\ status' = "New"
    /\ UNCHANGED <<decided, appliedAt, lastApply, inPack, csvScore>>

\* Time passes: applied_at and the last Applied click become more than 14 days old.
FourteenDaysPass ==
    /\ appliedAt = "fresh" \/ lastApply = "recent"
    /\ appliedAt' = IF appliedAt = "fresh" THEN "old" ELSE appliedAt
    /\ lastApply' = IF lastApply = "recent" THEN "old" ELSE lastApply
    /\ UNCHANGED <<status, decided, inPack, csvScore>>

\* Opening Analytics (app.py:748-749, api.py:172-176) or reading counts (api.py:71-75)
\* moves Applied rows whose applied_at is over 14 days old.
PromoteNoReply ==
    /\ status = "Applied"                                  \* api.py:51; app.py:730
    /\ appliedAt = "old"                                   \* api.py:53-57; app.py:733-737
    /\ status' = "No Reply after applied"                  \* api.py:59; app.py:739 (force=True)
    /\ UNCHANGED <<decided, appliedAt, lastApply, inPack, csvScore>>

Next ==
    \/ ScrapeInsert
    \/ ClickStatus
    \/ UnlockStatus
    \/ PackForScoring
    \/ ScorerImport
    \/ DropScoreCsv
    \/ ImportChatWithStatus
    \/ ResetScores
    \/ FourteenDaysPass
    \/ PromoteNoReply

Spec == Init /\ [][Next]_vars

TypeOK ==
    /\ status \in {"Absent", "New", "Apply", "Skip", "No Reply after applied"} \cup Targets
    /\ decided \in {"none"} \cup Targets
    /\ appliedAt \in {"none", "fresh", "old"}
    /\ lastApply \in {"never", "recent", "old"}
    /\ inPack \in BOOLEAN
    /\ csvScore \in {"none", "zero", "positive"}

\* A job you marked Passed, Applied, Interview, or Rejected keeps that status until you change it.
\* Scrape, score import, and reset never change it (README.md "Protect human decisions", app.py:172).
\* The one automatic move is Applied to No Reply after 14 days, and No Reply is then locked too.
DecisionKept ==
    decided \in Protected =>
        \/ status = decided
        \/ decided = "Applied" /\ status = "No Reply after applied"

\* A job you put in Pending Review stays there until you move it.
\* Scores may land, but automation does not change its status (app.py:173, job_db.py:104).
ReviewKept ==
    decided = "Pending Review" => status = "Pending Review"

\* A job you mark Applied shows Applied for 14 days before it shows No Reply after applied.
NoReplyOnlyAfterWait ==
    status = "No Reply after applied" => lastApply = "old"

=============================================================================
