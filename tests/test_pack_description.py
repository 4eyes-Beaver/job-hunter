"""A pack must carry the full job description that the database holds."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from job_db import JobDB

REPO = Path(__file__).resolve().parents[1]
LONG_AD = "Map current processes and write procedures. " * 120


def make_db(tmp_path: Path) -> Path:
    path = tmp_path / "jobs.sqlite"
    with JobDB(str(path)) as db:
        db.ingest_many([{"source": "Seek", "title": "Process Analyst", "company": "Bank A",
                         "location": "Sydney NSW", "link": "https://www.seek.com.au/job/81234567",
                         "description": LONG_AD}])
    return path


def test_pipeline_pack_keeps_the_full_description(tmp_path: Path):
    db = make_db(tmp_path)
    for name in ("pipeline.py", "job_db.py"):
        shutil.copy(REPO / name, tmp_path / name)
    out = subprocess.run([sys.executable, "pipeline.py", "--db", str(db), "pack"],
                         cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    [pack] = (tmp_path / "exports" / "packs").glob("score_pack_*.json")
    rows = json.loads(pack.read_text(encoding="utf-8"))
    assert rows[0]["description"] == LONG_AD


def test_export_score_pack_keeps_the_full_description(tmp_path: Path):
    db = make_db(tmp_path)
    out = tmp_path / "pack.json"
    subprocess.run([sys.executable, str(REPO / "export_score_pack.py"), "--db", str(db), "--out", str(out)],
                   check=True, capture_output=True, text=True, timeout=60)
    assert json.loads(out.read_text(encoding="utf-8"))[0]["description"] == LONG_AD
