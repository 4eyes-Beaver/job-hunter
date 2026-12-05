"""The apply desk: a sandbox folder that holds the queue for Claude Code.

The app writes only queue.csv and inbox/<id>/. Claude Code writes out/ and Old/ and sets the state
column to drafted or done. The app reads out/ and Old/ and never writes there.

Layout (DESK_DIR, default assets/apply_desk):
  queue.csv           one row per job: uid, ref_id, base_url, company, title, url, added_at, state, recipient
  inbox/<uid>/        jd.md and meta.json
  out/<uid>/          CV pdf, cover letter pdf, linkedin.txt, result.json
  Old/<date>_<uid>/   inbox and out of a finished job
States: queued, grilling, drafted, done (Claude Code moves a row on from queued).
"""
from __future__ import annotations

import csv
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
FIELDS = ["uid", "ref_id", "base_url", "company", "title", "url", "added_at", "state", "recipient"]
STATES = ("queued", "grilling", "drafted", "done")
RECIPIENTS = ("hiring_manager", "recruiter")


def desk_dir() -> Path:
    return Path(os.environ.get("APPLY_DESK_DIR") or ROOT / "assets" / "apply_desk")


def make_uid(base_url: str, ref_id: str) -> str:
    """A folder-safe id that stays unique across boards."""
    host = (urlparse(base_url).hostname or "board").lower()
    host = re.sub(r"^(www|au)\.", "", host).split(".")[0]
    return re.sub(r"[^A-Za-z0-9_-]", "_", f"{host}-{ref_id}")[:80]


def _queue_path() -> Path:
    return desk_dir() / "queue.csv"


def read_queue() -> list[dict]:
    p = _queue_path()
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as f:
        return [dict(r) for r in csv.DictReader(f)]


def _write_queue(rows: list[dict]) -> None:
    p = _queue_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, p)


def find_row(uid: str) -> Optional[dict]:
    return next((r for r in read_queue() if r["uid"] == uid), None)


def enqueue(job: dict, recipient: str = "hiring_manager") -> tuple[str, bool]:
    """Write inbox/<uid>/ and one queue row. Returns (uid, added). added is False when the job is
    already queued and not done: nothing is written then."""
    if recipient not in RECIPIENTS:
        raise ValueError(f"recipient must be one of {RECIPIENTS}")
    description = (job.get("description") or "").strip()
    if not description:
        raise ValueError("The job has no description. Fetch the ad text first.")
    uid = make_uid(job["base_url"], job["ref_id"])
    rows = read_queue()
    old = next((r for r in rows if r["uid"] == uid), None)
    if old and old["state"] != "done":
        return uid, False
    folder = desk_dir() / "inbox" / uid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "jd.md").write_text(
        f"# {job.get('title') or ''}\n\nCompany: {job.get('company') or ''}\n"
        f"Location: {job.get('location') or ''}\nLink: {job.get('link') or ''}\n\n{description}\n", encoding="utf-8")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    meta = {"uid": uid, "ref_id": job["ref_id"], "base_url": job["base_url"], "title": job.get("title") or "",
            "company": job.get("company") or "", "location": job.get("location") or "",
            "link": job.get("link") or "", "recipient": recipient, "added_at": now}
    (folder / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    rows = [r for r in rows if r["uid"] != uid]
    rows.append({"uid": uid, "ref_id": job["ref_id"], "base_url": job["base_url"], "company": meta["company"],
                 "title": meta["title"], "url": meta["link"], "added_at": now, "state": "queued",
                 "recipient": recipient})
    _write_queue(rows)
    return uid, True


def dequeue(uid: str) -> bool:
    """Remove a row that Claude Code has not started (state queued) and its inbox folder."""
    row = find_row(uid)
    if row is None or row["state"] != "queued":
        return False
    _write_queue([r for r in read_queue() if r["uid"] != uid])
    folder = desk_dir() / "inbox" / uid
    for name in ("jd.md", "meta.json"):
        (folder / name).unlink(missing_ok=True)
    try:
        folder.rmdir()
    except OSError:
        pass
    return True


def _done_dir(uid: str) -> Optional[Path]:
    old = desk_dir() / "Old"
    if not old.is_dir():
        return None
    hits = sorted(old.glob(f"*_{uid}"))
    return hits[-1] if hits else None


def status(uid: str) -> dict:
    """What the drawer shows: the row state, the output files and result.json. Read only."""
    row = find_row(uid)
    out_dir = desk_dir() / "out" / uid
    done = _done_dir(uid)
    if not out_dir.is_dir() and done is not None:
        out_dir = done / "out"
    files = sorted(p.name for p in out_dir.iterdir() if p.is_file()) if out_dir.is_dir() else []
    result = None
    rp = out_dir / "result.json"
    if rp.is_file():
        try:
            result = json.loads(rp.read_text(encoding="utf-8"))
        except ValueError:
            result = None
    return {"uid": uid, "state": row["state"] if row else None, "files": files, "result": result,
            "old_dir": done.name if done else None}


def finished_uids() -> list[str]:
    """Rows Claude Code has marked done. The app moves their jobs from In queue to Apply."""
    return [r["uid"] for r in read_queue() if r["state"] == "done"]
