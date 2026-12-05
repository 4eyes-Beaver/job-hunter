#!/usr/bin/env python3
"""
Operator UI for jobs.sqlite.

    pip install streamlit
    streamlit run app.py

Stages live on separate sidebar pages:
  How it works → Run all → Scrape → Score → Inbox → Analytics
All writes go through JobDB so Passed / Applied / Interview stay locked.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from job_db import (
    BY_USER,
    applied_at_of,
    CANONICAL_STATUSES,
    JobDB,
    ProtectedStatusError,
    is_protected,
    is_semi_protected,
    normalize_status,
    resolve_db_path,
    status_blocks_status_write,
)
from fit_csv import apply_fit_csvs
from pipeline import PACK_DIR, SCORE_DIR, _ensure_dirs, _pack_row

ROOT = Path(__file__).resolve().parent
ACTIONS = ("Pending Review", "Watch", "Apply", "Passed", "Applied", "Interview", "Rejected", "Skip", "No Reply after applied")
PRESETS = {
    "Work queue (New + Pending Review)": ["New", "Pending Review"],
    "Shortlist (Apply + Watch)": ["Apply", "Watch"],
    "Live (Applied + Interview + No Reply)": ["Applied", "Interview", "No Reply after applied"],
    "Passed archive": ["Passed"],
    "Rejected": ["Rejected"],
    "Skip": ["Skip"],
    "All": list(CANONICAL_STATUSES),
}


def _db() -> JobDB:
    return JobDB(resolve_db_path())


def _counts() -> dict[str, int]:
    db = _db()
    try:
        return db.status_counts()
    finally:
        db.close()


def _meta(row: dict) -> dict:
    return row.get("metadata") or {}


def _apply_fit_csvs(files, unlock_live: bool = False) -> dict:
    """Match ref_id. Score 0 → Skip. Score > 0 → Pending Review. Live rows stay put."""
    db = _db()
    try:
        return apply_fit_csvs(db, [(getattr(f, "name", "csv"), f.getvalue()) for f in files], unlock_live)
    finally:
        db.close()


def page_home() -> None:
    st.subheader("How this works")
    st.markdown(
        """
Work left to right. Each sidebar page is one stage. The CLI (`pipeline.py`) is still there
if you want it; you do not need it for the weekly loop.

| Stage | Page | What you do |
|---|---|---|
| 1 | **Scrape** | Recall net on LinkedIn, Seek, eFinancialCareers, **Indeed**. Glassdoor is off (blocked); `SCRAPE_BOARDS` turns it back on. Boards cannot filter duties. Only unseen `ref_id`s become `New`. |
| 1b | **Bank jobs** | Seek company filter + Indeed employer match for the Sydney bank roster. Same database, `search_mode=banks`. |
| 2 | **Score** | Pack up to 100 `New`/`Apply`/`Watch` jobs. One-click auto-score runs Fit + ANZSCO, imports results (0→Skip, >0→Pending Review), archives packs. Or manual Chat import. |
| 3 | **Inbox** | Read the JD. Set `Pending Review` / `Passed` / `Applied` / `Interview` yourself. |
| 4 | **Analytics** | Counts by status, board, lane, keyword. Auto-promotes Applied >14d to No Reply after applied. |

**Locks.** `Passed`, `Applied`, `Interview`, `Rejected`, `No Reply after applied` cannot be changed by scrape, import, or reset.
`Pending Review` can still receive scores. Automation does not move its status. Your own triage (Apply, Watch, Passed, Skip, Applied) moves it in one step.

**Salary.** Keyword card is AUD 160k–250k. Bank card uses the Seek company URL: 150k–250k, 31 days, full-time, All Sydney NSW. LinkedIn and Indeed have no max bucket.

**Boards.** Same role on two sites stays two rows. Group them by eye in Inbox.
        """
    )
    counts = _counts()
    if counts:
        st.markdown("**Current register**")
        chip_html = " ".join(
            f'<span class="status-chip" style="background:#e2e8f0;color:#334155;">{k} {v}</span>'
            for k, v in counts.items()
        )
        st.markdown(chip_html, unsafe_allow_html=True)
    st.info("Start on **Scrape** if the New pile is empty; otherwise go to **Score** or **Inbox**.")


def page_inbox() -> None:
    counts = _counts()
    st.subheader("3 · Inbox")
    st.caption(
        "Human decisions live here. Import never moves Passed / Applied / Interview. "
        "Unlock only when you intend to change a locked row."
    )
    if counts:
        chip_html = " ".join(
            f'<span class="status-chip" style="background:#e2e8f0;color:#334155;">{k} {v}</span>'
            for k, v in counts.items()
        )
        st.markdown(chip_html, unsafe_allow_html=True)

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            preset = st.selectbox("Preset", list(PRESETS.keys()), index=0)
        with c2:
            cluster = st.selectbox("Board", ["(all)", "linkedin", "seek", "efinancialcareers", "indeed", "glassdoor"])
        with c3:
            lane = st.selectbox(
                "Lane",
                [
                    "(all)",
                    "ci_ops",
                    "business_improvement",
                    "operating_model",
                    "payments_ops",
                    "methods_224712",
                    "process_methods",
                    "procedures",
                    "specialisation",
                    "bank_employer",
                    "automation_as_method",
                    "transformation_ops",
                    "ai_governance",
                    "AI Enablement",
                    "platform",
                    "other",
                    "custom",
                ],
            )
        with c4:
            text = st.text_input("Search title / company / ref_id")
        mode = st.selectbox("Scrape mode", ["(all)", "ANZSCO 224712", "banks", "AI Enablement"])
        override = st.multiselect(
            "Status filter (overrides preset if set)",
            list(CANONICAL_STATUSES),
            default=[],
        )
    statuses = override or PRESETS[preset]

    db = _db()
    try:
        rows = db.query_jobs(
            status=statuses,
            cluster=None if cluster == "(all)" else cluster,
            lane=None if lane == "(all)" else lane,
            text=text or None,
        )
    finally:
        db.close()

    if mode != "(all)":
        rows = [r for r in rows if (_meta(r).get("search_mode") or "") == mode]

    st.write(f"**{len(rows)}** row(s)")
    if not rows:
        st.info("No rows match. Try All, or clear the search box.")
        return

    unlock = st.checkbox("Unlock protected / reviewed status", value=False)
    if unlock:
        st.warning("Unlock is on — protected statuses can be changed.")

    table = []
    for r in rows:
        meta = _meta(r)
        full_desc = r.get("description") or ""
        table.append(
            {
                "status": r.get("status"),
                "score": meta.get("score"),
                "fit": meta.get("fit_224712_score"),
                "decision": meta.get("score_decision"),
                "title": r.get("title"),
                "company": r.get("company"),
                "keyword": meta.get("keyword"),
                "lane": meta.get("lane"),
                "mode": meta.get("search_mode"),
                "cluster": r.get("cluster"),
                "ref_id": r.get("ref_id"),
                "first_seen": r.get("first_seen_at"),
                "description": full_desc,
            }
        )
    df = pd.DataFrame(table)
    event = st.dataframe(
        df,
        hide_index=True,
        use_container_width=True,
        on_select="rerun",
        selection_mode="multi-row",
        key="inbox_table",
        column_config={
            "description": st.column_config.TextColumn(
                "description",
                width=220,
                help="Preview only — full text is exported.",
            ),
            "status": st.column_config.TextColumn("status", width="small"),
        },
    )

    selected_indices = event.selection.rows if event and hasattr(event, "selection") else []
    selected_rows = [rows[i] for i in selected_indices]

    if selected_rows:
        with st.container(border=True):
            st.caption(f"**{len(selected_rows)}** row(s) selected")
            multi_status = st.selectbox("Set status for selected", ACTIONS, key="multi_status")
            confirm = st.checkbox("Confirm status change for selected rows", key="multi_confirm")
            if st.button("Update selected rows", type="primary", disabled=not confirm):
                ok = locked_n = 0
                db = _db()
                try:
                    for r in selected_rows:
                        try:
                            db.set_status(r["base_url"], r["ref_id"], multi_status, force=unlock, by=BY_USER)
                            ok += 1
                        except ProtectedStatusError:
                            locked_n += 1
                finally:
                    db.close()
                st.success(f"updated={ok} locked={locked_n}")
                st.rerun()

    st.download_button(
        "Download selected rows (CSV, full description)" if selected_rows else "Download filtered rows (CSV, full description)",
        (pd.DataFrame([
            {
                "status": r.get("status"),
                "score": _meta(r).get("score"),
                "fit": _meta(r).get("fit_224712_score"),
                "decision": _meta(r).get("score_decision"),
                "title": r.get("title"),
                "company": r.get("company"),
                "keyword": _meta(r).get("keyword"),
                "lane": _meta(r).get("lane"),
                "mode": _meta(r).get("search_mode"),
                "cluster": r.get("cluster"),
                "ref_id": r.get("ref_id"),
                "first_seen": r.get("first_seen_at"),
                "description": r.get("description") or "",
            }
            for r in (selected_rows or rows)
        ]).to_csv(index=False).encode("utf-8")),
        file_name="inbox_export.csv",
        mime="text/csv",
    )

    with st.expander("Open row detail", expanded=False):
        labels = [
            f"{r.get('status')} · {r.get('title')} · {r.get('company')} · {r.get('ref_id')}"
            for r in rows
        ]
        pick = st.selectbox("Open row", labels, index=0)
        row = rows[labels.index(pick)]
        meta = _meta(row)
        locked = status_blocks_status_write(row.get("status"))

        st.markdown(f"### {row.get('title')}")
        st.markdown(
            f"**{row.get('company')}** · {row.get('location') or ''} · "
            f"`{row.get('cluster')}` `{row.get('ref_id')}` · status **{row.get('status')}**"
        )
        if row.get("link"):
            st.markdown(f"[Open listing]({row.get('link')})")
        if locked:
            st.warning(
                f"Status {row.get('status')} is locked against scrape/import. "
                "Passed → Applied and Applied → Interview / Rejected do not need Unlock. "
                "Tick Unlock only to move a locked row somewhere else."
            )

        left, right = st.columns((3, 2))
        with left:
            st.text_area("Description", row.get("description") or "", height=280)
        with right:
            st.markdown("**Score**")
            st.write(
                {
                    "score": meta.get("score"),
                    "fit_224712": meta.get("fit_224712_score"),
                    "decision": meta.get("score_decision"),
                    "lane": meta.get("score_lane") or meta.get("lane"),
                    "keyword": meta.get("keyword"),
                }
            )
            st.markdown("**Reason**")
            st.write(meta.get("score_reason") or "—")
            sig = meta.get("score_signals") or {}
            if sig:
                st.markdown("**Signals**")
                st.write(sig)

        cols = st.columns(len(ACTIONS))
        for i, action in enumerate(ACTIONS):
            if cols[i].button(action, key=f"act_{action}_{row.get('ref_id')}"):
                _set_status(row, action, force=unlock)


    with st.expander("Bulk by ref_id list"):
        bulk_ids = st.text_area("ref_id list (comma or newline)", height=80)
        bulk_status = st.selectbox("Bulk status", ACTIONS, key="bulk_status")
        if st.button("Apply bulk status"):
            ids = [p.strip() for chunk in bulk_ids.splitlines() for p in chunk.split(",") if p.strip()]
            ok = miss = locked_n = 0
            db = _db()
            try:
                for rid in ids:
                    matches = [m for m in db.find_by_ref_id(rid) if str(m.get("ref_id")) == rid]
                    if not matches:
                        miss += 1
                        continue
                    for m in matches:
                        try:
                            db.set_status(m["base_url"], m["ref_id"], bulk_status, force=unlock, by=BY_USER)
                            ok += 1
                        except ProtectedStatusError:
                            locked_n += 1
            finally:
                db.close()
            st.success(f"updated={ok} locked={locked_n} missed={miss}")
            st.rerun()


def _set_status(row: dict, status: str, force: bool) -> None:
    db = _db()
    try:
        db.set_status(row["base_url"], row["ref_id"], status, force=force, by=BY_USER)
        st.success(f"{row.get('ref_id')} → {normalize_status(status)}")
        st.rerun()
    except ProtectedStatusError as e:
        st.error(str(e))
    finally:
        db.close()


def _launch_pipeline(*args: str) -> Path:
    """Start pipeline.py in its own session so it outlives this Streamlit rerun (and a server restart)."""
    log_dir = ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    log = log_dir / f"ui_{args[0]}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    with log.open("ab") as fh:
        subprocess.Popen(
            [sys.executable, str(ROOT / "pipeline.py"), *args],
            cwd=str(ROOT), stdout=fh, stderr=subprocess.STDOUT, start_new_session=True,
        )
    return log


def _local_time(iso: str) -> str:
    if not iso:
        return ""
    return datetime.fromisoformat(iso).astimezone().strftime("%d %b %H:%M:%S %Z")


@st.fragment(run_every=5)
def _run_progress() -> None:
    import orchestrator

    store = orchestrator.RunStore()
    try:
        runs = store.latest(1)
        live = orchestrator.live_run(store)
    finally:
        store.close()
    if not runs:
        st.info("No runs yet.")
        return
    run = runs[0]
    state = run.state if live or run.state in orchestrator.TERMINAL else f"{run.state} (owner process gone)"
    st.markdown(f"**Run `{run.run_id}`**: {state}. Started {_local_time(run.started_at)}"
                + (f", finished {_local_time(run.finished_at)}" if run.finished_at else ""))
    if run.error:
        st.error(run.error)
    streams = run.detail.get("streams", {})
    if streams:
        rows = []
        for name, card in streams.items():
            live_card = orchestrator.card_progress(ROOT / card["log"]) if card.get("log") else {}
            running = card.get("state") == "running"
            rows.append({
                "Card": name,
                "State": card.get("state"),
                "Attempt": card.get("attempts"),
                "Progress %": live_card.get("pct", 0.0),
                "Query": f"{live_card.get('keyword_i', 0)}/{live_card.get('keyword_n', 0)}",
                "Board": live_card.get("board", ""),
                "ETA": live_card.get("eta", "") if running else "",
                "New jobs": live_card.get("new_jobs", 0) if running else card.get("new_jobs", 0),
                "Seconds": card.get("seconds", ""),
                "Log": card.get("log", ""),
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    if "packs" in run.detail:
        st.caption(
            f"Packed {run.detail.get('packed_jobs', 0)} of {run.detail.get('eligible_jobs', 0)} New/Apply/Watch jobs "
            f"into {len(run.detail['packs'])} pack(s); {run.detail.get('already_in_other_packs', 0)} already wait in other packs."
        )
    scoring = run.detail.get("scoring")
    if scoring:
        st.caption(
            f"Scoring: {scoring.get('state')}. Archived {scoring.get('archived', 0)} pack(s), "
            f"imported {scoring.get('imported_jobs', 0)} job(s). Log: {scoring.get('log', '')}"
        )
    if run.state in orchestrator.TERMINAL:
        st.caption(f"Resume a failed run from its failed step: `python pipeline.py run-all --resume {run.run_id}`")


def page_run_all() -> None:
    import orchestrator

    st.subheader("0 · Run all")
    st.markdown(
        """
One click runs the whole pipeline in the background:

1. Scrape every search card at once (**Bank-only**, **ANZSCO 224712**, **AI Enablement**), one browser process per card.
2. Pack New / Apply / Watch jobs from the database into `exports/packs/run_<id>_*.json`.
3. Run the Fit + ANZSCO scorer. It imports the scores and moves each pack to `exports/packs/OLD`.

The run keeps going if you close this page. Progress refreshes every 5 seconds.
        """
    )
    left, mid, right = st.columns(3)
    limit = left.number_input("Jobs per query", min_value=1, max_value=200, value=50)
    parallel = mid.number_input("Cards at once", min_value=1, max_value=3, value=3)
    max_queries = right.number_input("Queries per card (0 = all)", min_value=0, max_value=100, value=0)
    store = orchestrator.RunStore()
    try:
        live = orchestrator.live_run(store)
    finally:
        store.close()
    if st.button("Run all categories", type="primary", disabled=live is not None):
        args = ["run-all", "--limit", str(limit), "--parallel", str(parallel)]
        if max_queries:
            args += ["--max-queries", str(max_queries)]
        log = _launch_pipeline(*args)
        st.success(f"Started. Orchestrator log: {log.relative_to(ROOT)}")
    if live is not None:
        st.caption(f"Run {live.run_id} is in progress. Wait for it to finish before you start another.")
    st.markdown("---")
    _run_progress()


def page_score() -> None:
    st.subheader("2 · Score")
    st.markdown(
        """
**One-click auto-score (recommended after Scrape):** packs New / Apply / Watch into ≤100-row slices, runs the JEV scorer (Fit to candidate, ANZSCO 224712, financial services), imports scores (0→Skip, >0→Pending Review), then archives input JSON to `exports/packs/OLD` and CSV to `exports/packs/CSV/OLD_CSV`.

Manual path remains available below.
        """
    )
    if st.button("🚀 Run one-click auto-score (New/Apply/Watch)", type="primary"):
        log = _launch_pipeline("auto-score")
        st.success(f"Started in the background. Progress is on the 0 · Run all page. Log: {log.relative_to(ROOT)}")

    st.markdown("---")
    st.markdown("#### Manual pack + Chat import")
    _ensure_dirs()
    left, right = st.columns(2)
    with left:
        status = st.selectbox("Pack status", ["New", "Watch", "Apply", "Pending Review"], index=0)
        cap = st.number_input("Slice size", min_value=10, max_value=5000, value=1000, step=50)
    with right:
        db = _db()
        try:
            n = len(db.query_jobs(status=status))
        finally:
            db.close()
        st.metric(f"{status} rows", n)
        st.caption(f"{(n + cap - 1) // cap if n else 0} slice(s) at this cap")

    if st.button("Build pack"):
        db = _db()
        try:
            rows = [_pack_row(r) for r in db.query_jobs(status=status)]
        finally:
            db.close()
        if not rows:
            st.warning("Nothing to pack.")
        else:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            written = []
            for i in range(0, len(rows), int(cap)):
                chunk = rows[i : i + int(cap)]
                name = f"score_pack_{stamp}_s{i // int(cap) + 1}_n{len(chunk)}.json"
                path = PACK_DIR / name
                path.write_text(json.dumps(chunk, indent=2, ensure_ascii=False), encoding="utf-8")
                written.append(path)
            st.success(f"Wrote {len(rows)} jobs in {len(written)} file(s) under exports/packs/")
            st.json([str(p.name) for p in written])
            st.download_button(
                "Download slice 1",
                written[0].read_text(encoding="utf-8"),
                file_name=written[0].name,
                mime="application/json",
            )

    st.markdown("#### Import Chat JSON")
    uploaded = st.file_uploader("scores.json", type=["json", "txt"])
    pasted = st.text_area("…or paste JSON", height=180)
    apply_status = st.checkbox("Also write Apply/Watch/Skip onto unlocked rows", value=False)
    st.caption("Leave the box unchecked. Locked rows (Passed / Applied / Interview) are never moved.")
    if st.button("Import scores"):
        pasted_raw = pasted.strip()
        uploaded_raw = ""
        if uploaded is not None:
            uploaded_raw = uploaded.getvalue().decode("utf-8", errors="replace").strip()
        raw = pasted_raw or uploaded_raw
        if not raw:
            st.error("Provide a file or paste.")
            return
        if pasted_raw and uploaded_raw:
            st.caption("Paste box used. Clear the uploader if you meant the file.")
        SCORE_DIR.mkdir(parents=True, exist_ok=True)
        dest = SCORE_DIR / "scores.json"
        dest.write_text(raw, encoding="utf-8")
        cmd = [sys.executable, str(ROOT / "import_scores.py"), str(dest), "--db", str(resolve_db_path())]
        if apply_status:
            cmd.append("--apply-status")
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
        log = "\n".join(part for part in (proc.stdout, proc.stderr) if part and part.strip())
        st.code(log or "(no output)")
        if proc.returncode == 0:
            st.success("Import finished. Review status in Inbox.")
        elif "Updated " in (proc.stdout or "") and "Updated 0 " not in (proc.stdout or ""):
            st.warning(f"Import wrote some rows, then exited {proc.returncode}. See the log.")
        else:
            st.error(f"import exited {proc.returncode}. The log above is the reason, not the score values.")

    st.markdown("#### 224712 fit CSV drop")
    st.markdown(
        """
Drop one or more local CSVs from the 224712 batch. Match is `ref_id`.

- `ANZSCO_224712_SCORE` = 0 → **Skip** (skipped by JEV; Passed is only your own pass)
- `ANZSCO_224712_SCORE` > 0 → **Pending Review** (pending human review)

`Applied` / `Interview` / `Rejected` are left alone unless you tick unlock.
        """
    )
    fit_files = st.file_uploader(
        "Fit CSVs",
        type=["csv"],
        accept_multiple_files=True,
        key="fit_csv_drop",
    )
    unlock_live = st.checkbox(
        "Also move rows you already decided (Passed, Pending Review, Skip, Applied, Interview, Rejected)",
        value=False,
        key="fit_csv_unlock",
    )
    if st.button("Apply fit CSVs", key="fit_csv_apply"):
        if not fit_files:
            st.error("Drop at least one CSV.")
            return
        summary = _apply_fit_csvs(fit_files, unlock_live=unlock_live)
        st.write(summary["counts"])
        if summary["log"]:
            st.code("\n".join(summary["log"][:80]))
        if summary["counts"]["updated"]:
            st.success(f"Updated {summary['counts']['updated']} row(s). Check Inbox.")
        else:
            st.warning("No rows updated. See the log.")


def page_scrape() -> None:
    st.subheader("1 · Scrape")
    st.markdown(
        """
This page **is** the scrape. You do not need the CLI for a normal run.

A real Chrome window opens (Playwright). Streamlit waits until the crawl finishes.
Known `ref_id`s are not fetched again. `Passed` / `Applied` / `Interview` never change.
Indeed skips au.indeed.com (Cloudflare Turnstile) and uses the mobile GraphQL search. Identity is still `jk`. Glassdoor (off by default; ANZSCO 224712 and AI Enablement only when enabled) uses the in-page BFF after a Playwright session; identity is `jl`. A blocked board does not stop the others.
        """
    )
    week = st.selectbox(
        "Search card",
        ["ANZSCO 224712", "AI Enablement"],
        index=0,
        help="ANZSCO 224712 = recall net (224712 wording plus business improvement / operating model / CI titles). Duty filter is Score, not this page. AI Enablement is the new AI-focused card.",
    )
    extra = st.text_input("Extra query (optional)", help="Added on top of the week card, not instead of it.")
    limit = st.number_input("Cards per query per board", min_value=5, max_value=50, value=50)
    boards = st.multiselect(
        "Boards",
        ["linkedin", "seek", "efinancialcareers", "indeed", "glassdoor"],
        default=["linkedin", "seek", "efinancialcareers", "indeed"],
    )
    st.caption("Salary: Seek/eFC 160k–250k. LinkedIn, Indeed, and Glassdoor keep unknown salary (no reliable max). Glassdoor is off by default (403 on every query on 25 Oct 2026).")
    headless = st.checkbox(
        "Headless (no Chrome window)",
        value=True,
        help="Streamlit often cannot attach a visible browser. Tick this. Untick only when you run python job_scraper.py in a terminal.",
    )
    if st.button("Start scrape", type="primary"):
        if not boards:
            st.error("Pick at least one board.")
            return
        cmd = [
            sys.executable,
            str(ROOT / "job_scraper.py"),
            "--week",
            week,
            "--limit",
            str(limit),
            "--boards",
            ",".join(boards),
        ]
        if extra.strip():
            cmd.extend(["--query", extra.strip()])
        if headless:
            cmd.append("--headless")
        st.code(" ".join(cmd))
        before = _counts()
        status = st.empty()
        bar = st.progress(0)
        meta = st.empty()
        log_box = st.empty()
        lines: list[str] = []
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=env,
        )
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.rstrip("\n")
            lines.append(line)
            if line.startswith("PROGRESS_JSON "):
                try:
                    payload = json.loads(line[len("PROGRESS_JSON ") :])
                    pct = float(payload.get("pct") or 0) / 100.0
                    bar.progress(min(1.0, max(0.0, pct)))
                    status.markdown(
                        f"**{payload.get('phase', '')}** · "
                        f"keyword **{payload.get('keyword_i')}/{payload.get('keyword_n')}** "
                        f"`{payload.get('query') or '—'}` · "
                        f"board **{payload.get('board_i')}/{payload.get('board_n')}** "
                        f"`{payload.get('board') or '—'}`"
                    )
                    meta.caption(
                        f"Started {payload.get('started_at')} · "
                        f"elapsed {payload.get('elapsed')} · "
                        f"ETA {payload.get('eta')} · "
                        f"step {payload.get('step')}/{payload.get('steps')} · "
                        f"new {payload.get('new_jobs')} · "
                        f"log {payload.get('log_file')}"
                    )
                except Exception:
                    pass
            elif line.startswith("PROGRESS "):
                status.code(line[len("PROGRESS ") :])
            log_box.text_area("Live log", "\n".join(lines[-120:]), height=360)
        rc = proc.wait()
        log = "\n".join(lines).strip()
        log_dir = ROOT / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "scrape_last.txt"
        log_path.write_text(log or f"(empty log, exit {rc})", encoding="utf-8")
        st.caption(f"UI copy also written to {log_path}. Timestamped scraper log is under logs/scrape_YYYYMMDD_HHMMSS.log")
        after = _counts()
        st.write({"status before": before, "status after": after})
        if rc == 0:
            bar.progress(1.0)
            st.success("Scrape finished. New rows are in Inbox → Work queue.")
        else:
            st.error(f"scrape exited {rc}. Scroll the log above; the real error is not the status JSON.")


def _parse_ts(raw: str | None) -> datetime | None:
    if not raw:
        return None
    text = str(raw).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


_applied_at = applied_at_of


def _auto_promote_no_reply() -> int:
    """Move Applied rows with days_open > 14 to No Reply after applied. Returns count updated."""
    db = _db()
    try:
        return len(db.promote_no_reply())
    finally:
        db.close()


def page_analytics() -> None:
    promoted = _auto_promote_no_reply()
    if promoted:
        st.info(f"Auto-promoted {promoted} Applied row(s) to No Reply after applied (days_open > 14).")
    st.subheader("4 · Analytics")
    st.markdown(
        "Filter the register, then read charts and the Applied follow-up list. "
        "`Rejected` = applied and closed out. `applied_at` is stamped the first time you press Applied. "
        "Applied rows with days_open > 14 are auto-moved to No Reply after applied (still shown in tracker)."
    )
    db = _db()
    try:
        rows = db.query_jobs()
        totals = db.status_counts()
    finally:
        db.close()

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        f_status = st.multiselect(
            "Status",
            list(CANONICAL_STATUSES),
            default=[],
        )
    with c2:
        boards = sorted({r.get("cluster") or "" for r in rows if r.get("cluster")})
        f_board = st.multiselect("Board", boards, default=[])
    with c3:
        lanes = sorted(
            {
                str((_meta(r).get("score_lane") or _meta(r).get("lane") or "")).strip()
                for r in rows
                if (_meta(r).get("score_lane") or _meta(r).get("lane"))
            }
        )
        f_lane = st.multiselect("Lane", lanes, default=[])
    with c4:
        f_days = st.selectbox("First seen", ["All", "7 days", "30 days", "90 days"], index=0)

    cutoff = None
    if f_days != "All":
        cutoff = datetime.now(timezone.utc) - timedelta(days=int(f_days.split()[0]))

    filtered = []
    for r in rows:
        if f_status and r.get("status") not in f_status:
            continue
        if f_board and r.get("cluster") not in f_board:
            continue
        lane = str((_meta(r).get("score_lane") or _meta(r).get("lane") or "")).strip()
        if f_lane and lane not in f_lane:
            continue
        if cutoff:
            seen = _parse_ts(r.get("first_seen_at"))
            if seen and seen < cutoff:
                continue
        filtered.append(r)

    live = totals.get("Applied", 0) + totals.get("Interview", 0) + totals.get("No Reply after applied", 0)
    apply_watch = totals.get("Apply", 0) + totals.get("Watch", 0)
    m1, m2, m3, m4, m5, m6, m7 = st.columns(7)
    m1.metric("Filtered rows", len(filtered))
    m2.metric("New (all)", totals.get("New", 0))
    m3.metric("Apply/Watch", apply_watch)
    m4.metric("Pending Review", totals.get("Pending Review", 0))
    m5.metric("Applied (all)", totals.get("Applied", 0))
    m6.metric("Interview (all)", totals.get("Interview", 0))
    m7.metric("Rejected (all)", totals.get("Rejected", 0))
    st.caption(f"Live pipeline (Applied + Interview + No Reply): {live}. Charts below use the filters.")

    if not filtered:
        st.info("No rows match these filters.")
        return

    status_df = (
        pd.DataFrame([{"status": r.get("status") or "?"} for r in filtered])
        .value_counts()
        .reset_index(name="n")
    )
    board_df = (
        pd.DataFrame([{"board": r.get("cluster") or "?"} for r in filtered])
        .value_counts()
        .reset_index(name="n")
    )
    lane_df = (
        pd.DataFrame(
            [
                {
                    "lane": (_meta(r).get("score_lane") or _meta(r).get("lane") or "?")
                }
                for r in filtered
            ]
        )
        .value_counts()
        .reset_index(name="n")
    )
    kw_df = (
        pd.DataFrame([{"keyword": _meta(r).get("keyword") or "?"} for r in filtered])
        .value_counts()
        .reset_index(name="n")
    )

    ch1, ch2 = st.columns(2)
    with ch1:
        st.markdown("**Status**")
        st.bar_chart(status_df.set_index("status"))
    with ch2:
        st.markdown("**Board**")
        st.bar_chart(board_df.set_index("board"))
    ch3, ch4 = st.columns(2)
    with ch3:
        st.markdown("**Lane**")
        st.bar_chart(lane_df.set_index("lane"))
    with ch4:
        st.markdown("**Keyword**")
        st.bar_chart(kw_df.set_index("keyword"))

    week_rows = []
    for r in filtered:
        dt = _parse_ts(r.get("first_seen_at"))
        if not dt:
            continue
        week_rows.append({"week": dt.date().isoformat()[:7], "n": 1})
    if week_rows:
        by_month = pd.DataFrame(week_rows).groupby("week", as_index=False)["n"].sum()
        st.markdown("**First seen by month**")
        st.bar_chart(by_month.set_index("week"))

    st.markdown("### Applied tracker")
    st.caption(
        "Rows in Applied / Interview / Rejected / No Reply after applied. Days open = now minus first Applied stamp. "
        "Estimated = Applied before this stamp existed (uses last_seen). No Reply rows stay here for follow-up."
    )
    follow = []
    now = datetime.now(timezone.utc)
    for r in rows:
        if r.get("status") not in {"Applied", "Interview", "Rejected", "No Reply after applied"}:
            continue
        applied, source = _applied_at(r)
        days = (now - applied).days if applied else None
        follow.append(
            {
                "status": r.get("status"),
                "days_open": days,
                "applied_at": applied.isoformat() if applied else "",
                "stamp": source,
                "follow_up": (
                    "overdue 14d+"
                    if days is not None and days >= 14 and r.get("status") == "Applied"
                    else "check 7d+"
                    if days is not None and days >= 7 and r.get("status") == "Applied"
                    else "live"
                    if r.get("status") == "Interview"
                    else "closed"
                    if r.get("status") == "Rejected"
                    else "ok"
                ),
                "title": r.get("title"),
                "company": r.get("company"),
                "cluster": r.get("cluster"),
                "ref_id": r.get("ref_id"),
                "link": r.get("link"),
            }
        )
    if follow:
        follow_df = pd.DataFrame(follow).sort_values(
            by=["status", "days_open"], ascending=[True, False], na_position="last"
        )
        st.dataframe(follow_df, hide_index=True, use_container_width=True)
        overdue = sum(1 for x in follow if x["follow_up"] == "overdue 14d+")
        st.metric("Applied with no interview stamp, 14+ days", overdue)
    else:
        st.info("No Applied / Interview / Rejected rows yet. Stamp Applied in Inbox.")


def _load_banks() -> list[dict]:
    path = ROOT / "database" / "banks_sydney.json"
    return json.loads(path.read_text(encoding="utf-8"))


def page_banks() -> None:
    st.subheader("1b · Bank jobs")
    st.markdown(
        """
Employer scrape, not a second occupation. Same `jobs.sqlite`, same Inbox and export.

Seek uses the company filter you already run by hand:
`/{slug}-jobs/in-All-Sydney-NSW/full-time/at-this-company?daterange=31&salaryrange=150000-250000&salarytype=annual`.

Indeed matches the employer name after the GraphQL search. Rows are stamped `search_mode=banks` and `lane=bank_employer`.
Occupation fit is still the 224712 duty test on **Score**. A teller ad at ANZ is in this pull; it should not survive scoring.
        """
    )
    banks = _load_banks()
    labels = [b["name"] for b in banks]
    picked = st.multiselect("Banks", labels, default=labels)
    limit = st.number_input("Cards per bank per board", min_value=5, max_value=50, value=25)
    boards = st.multiselect("Boards", ["seek", "indeed"], default=["seek", "indeed"])
    st.caption(f"{len(picked)} banks × {len(boards) or 0} boards. Known ref_ids are skipped. Locked rows are not overwritten.")
    headless = st.checkbox("Headless (no Chrome window)", value=True)
    if st.button("Start bank scrape", type="primary"):
        if not picked or not boards:
            st.error("Pick at least one bank and one board.")
            return
        cmd = [
            sys.executable,
            str(ROOT / "job_scraper.py"),
            "--week",
            "banks",
            "--banks",
            ",".join(picked),
            "--limit",
            str(limit),
            "--boards",
            ",".join(boards),
        ]
        if headless:
            cmd.append("--headless")
        st.code(" ".join(cmd))
        before = _counts()
        status = st.empty()
        bar = st.progress(0)
        meta = st.empty()
        log_box = st.empty()
        lines: list[str] = []
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=env,
        )
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.rstrip("\n")
            lines.append(line)
            if line.startswith("PROGRESS_JSON "):
                try:
                    payload = json.loads(line[len("PROGRESS_JSON ") :])
                    pct = float(payload.get("pct") or 0) / 100.0
                    bar.progress(min(1.0, max(0.0, pct)))
                    status.markdown(
                        f"**{payload.get('phase', '')}** · "
                        f"bank **{payload.get('keyword_i')}/{payload.get('keyword_n')}** "
                        f"`{payload.get('query') or '—'}` · "
                        f"board **{payload.get('board_i')}/{payload.get('board_n')}** "
                        f"`{payload.get('board') or '—'}`"
                    )
                    meta.caption(
                        f"elapsed {payload.get('elapsed')} · ETA {payload.get('eta')} · "
                        f"new {payload.get('new_jobs')} · log {payload.get('log_file')}"
                    )
                except Exception:
                    pass
            log_box.text_area("Live log", "\n".join(lines[-120:]), height=360)
        rc = proc.wait()
        log = "\n".join(lines).strip()
        log_dir = ROOT / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "scrape_last.txt").write_text(log, encoding="utf-8")
        after = _counts()
        st.write({"before": before, "after": after, "exit": rc})
        if rc != 0:
            st.error(f"scrape exited {rc}")
        else:
            st.success("Bank scrape finished. New rows are in Inbox with the other boards.")


def main() -> None:
    st.set_page_config(
        page_title="Job pipeline",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(
        """
        <style>
        /* Clean typography and spacing */
        .stApp { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        h1, h2, h3 { font-weight: 600; letter-spacing: -0.01em; }
        /* Status-aware captions */
        .status-chip { 
            display: inline-block; padding: 2px 8px; border-radius: 12px; 
            font-size: 0.75rem; font-weight: 500; margin-right: 4px;
        }
        /* Primary action emphasis */
        .stButton > button[kind="primary"] { font-weight: 600; }
        /* Tighter sections */
        .block-container { padding-top: 1.5rem; }
        /* Sidebar polish */
        [data-testid="stSidebar"] { background: #f8fafc; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.title("Job pipeline")
    counts = _counts()
    page = st.sidebar.radio(
        "Stage",
        [
            "How it works",
            "0 · Run all",
            "1 · Scrape",
            "1b · Bank jobs",
            "2 · Score",
            "3 · Inbox",
            "4 · Analytics",
        ],
    )
    if counts:
        st.sidebar.markdown("**Register**")
        chip_html = " ".join(
            f'<span class="status-chip" style="background:#e2e8f0;color:#334155;">{k} {v}</span>'
            for k, v in counts.items()
        )
        st.sidebar.markdown(chip_html, unsafe_allow_html=True)
    st.sidebar.caption(str(resolve_db_path().resolve()))
    if page == "How it works":
        page_home()
    elif page == "0 · Run all":
        page_run_all()
    elif page == "1 · Scrape":
        page_scrape()
    elif page == "1b · Bank jobs":
        page_banks()
    elif page == "2 · Score":
        page_score()
    elif page == "3 · Inbox":
        page_inbox()
    else:
        page_analytics()


if __name__ == "__main__":
    main()
