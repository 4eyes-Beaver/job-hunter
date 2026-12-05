#!/usr/bin/env python3
"""
Read jobs.sqlite -> pandas DataFrame -> job.csv

Default filters (override with flags):
  --days 30
  --salary-min 160000
  --permanent-fulltime

Optional Status Filters:
  --status-applied   Filter specifically for status == 'applied'
  --status <val>     Filter for any custom status (e.g. 'interview', 'rejected')

Usage:
  python export_jobs.py                       # normal run (all statuses)
  python export_jobs.py --status-applied      # only status == 'applied'
  python export_jobs.py --status interviewing # only status == 'interviewing'
  python export_jobs.py --no-filter
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

DEFAULT_DB = "database/jobs.sqlite"
DEFAULT_OUT = "job.csv"

SALARY_MIN = 160_000
SALARY_MAX = 250_000
DAYS = 30

CONTRACTISH = re.compile(
    r"\b("
    r"contract(?:or|ing)?|casual|part[-\s]?time|temporary|temp\b|"
    r"fixed[-\s]?term|max(?:imum)?[-\s]?term|secondment|"
    r"\d+\s*[-–]?\s*month(?:s)?\s+(?:max\s+)?term|"
    r"\d+\s*[-–]?\s*month(?:s)?\s+contract"
    r")\b",
    re.I,
)
PERMANENTISH = re.compile(r"\b(permanent|full[-\s]?time|perm\b)\b", re.I)

SALARY_RANGE = re.compile(
    r"(?:"
    r"(?:aud|a\$|\$)\s*"
    r")?"
    r"(\d{2,3}(?:,\d{3})|\d{3}[,.]?\d{3}|\d{2,3}\s?k)"
    r"(?:\s*(?:[-–to]+)\s*"
    r"(?:aud|a\$|\$)?\s*"
    r"(\d{2,3}(?:,\d{3})|\d{3}[,.]?\d{3}|\d{2,3}\s?k))?",
    re.I,
)


def _to_number(token: str) -> int | None:
    if token is None:
        return None
    t = token.lower().replace(",", "").replace(" ", "")
    try:
        if t.endswith("k"):
            return int(float(t[:-1]) * 1000)
        n = int(float(t))
        return n if n >= 1000 else None
    except ValueError:
        return None


def parse_salary(text: str) -> tuple[int | None, int | None, str]:
    """Return (low, high, raw_match). High may equal low for a single figure."""
    if not text:
        return None, None, ""
    best = (None, None, "")
    for m in SALARY_RANGE.finditer(text):
        lo = _to_number(m.group(1))
        hi = _to_number(m.group(2)) if m.group(2) else lo
        if lo is None:
            continue
        if hi is None:
            hi = lo
        if lo > hi:
            lo, hi = hi, lo
        if hi < 40_000:
            continue
        best = (lo, hi, m.group(0).strip())
        if lo >= 80_000:
            break
    return best


def parse_dt(value) -> datetime | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    s = str(value).strip()
    if not s:
        return None
    s = s.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def classify_work_type(row: dict) -> str:
    blob = " ".join(
        str(row.get(k) or "")
        for k in (
            "title",
            "employment_type",
            "position_type",
            "work_type",
            "description",
        )
    )
    if CONTRACTISH.search(blob):
        return "contract_or_temp"
    emp = f"{row.get('employment_type') or ''} {row.get('position_type') or ''} {row.get('work_type') or ''}"
    if re.search(r"full[-\s]?time", emp, re.I) and re.search(r"permanent", emp, re.I):
        return "permanent_fulltime"
    if PERMANENTISH.search(emp) and not CONTRACTISH.search(emp):
        return "permanent_fulltime"
    if PERMANENTISH.search(blob) and not CONTRACTISH.search(blob):
        return "likely_permanent_fulltime"
    return "unknown"


def salary_overlaps(lo: int | None, hi: int | None, vmin: int, vmax: int | None) -> bool | None:
    """True / False / None (unknown). vmax=None means floor only."""
    if lo is None and hi is None:
        return None
    lo = lo or hi
    hi = hi or lo
    if hi < vmin:
        return False
    if vmax is not None and lo > vmax:
        return False
    return True


def load_jobs(db_path: str, status: str | None = None) -> pd.DataFrame:
    path = Path(db_path)
    if not path.exists():
        raise SystemExit(f"Database not found: {path.resolve()}\nRun job_scraper.py first.")

    with sqlite3.connect(path) as conn:
        if status:
            df = pd.read_sql_query(
                "SELECT * FROM jobs WHERE LOWER(status) = LOWER(?)",
                conn,
                params=(status,),
            )
        else:
            df = pd.read_sql_query("SELECT * FROM jobs", conn)

    if df.empty:
        return df

    meta = df["metadata_json"].fillna("{}").apply(
        lambda s: json.loads(s) if isinstance(s, str) and s.strip() else {}
    )
    meta_df = pd.json_normalize(meta)
    meta_df.columns = [f"meta_{c}" for c in meta_df.columns]
    df = pd.concat([df.drop(columns=["metadata_json"]), meta_df], axis=1)

    def pick(*names):
        for n in names:
            if n in df.columns:
                return df[n]
        return pd.Series([None] * len(df))

    df["posted_at"] = pick("meta_posted_at", "meta_postedDate")
    df["employment_type"] = pick("meta_employment_type", "meta_employmentType")
    df["position_type"] = pick("meta_position_type", "meta_positionType")
    df["work_type"] = pick("meta_work_type")
    df["salary_raw"] = pick("meta_salary", "meta_salary_raw")
    df["keyword"] = pick("meta_keyword")
    df["lane"] = pick("meta_lane")
    df["score"] = pick("meta_score")
    df["score_decision"] = pick("meta_score_decision")
    df["score_reason"] = pick("meta_score_reason")

    parsed = df.apply(
        lambda r: parse_salary(
            " ".join(
                str(x) for x in (r.get("salary_raw"), r.get("title"), r.get("description")) if x
            )
        ),
        axis=1,
        result_type="expand",
    )
    parsed.columns = ["salary_min_parsed", "salary_max_parsed", "salary_match"]

    def to_num(series):
        return pd.to_numeric(series, errors="coerce")

    struct_min = to_num(pick("meta_minSalary", "meta_salary_min"))
    struct_max = to_num(pick("meta_maxSalary", "meta_salary_max"))
    parsed["salary_min_parsed"] = struct_min.where(struct_min > 0, parsed["salary_min_parsed"])
    parsed["salary_max_parsed"] = struct_max.where(struct_max > 0, parsed["salary_max_parsed"])
    df = pd.concat([df, parsed], axis=1)

    df["work_class"] = df.apply(lambda r: classify_work_type(r.to_dict()), axis=1)

    cutoff_src = []
    for _, r in df.iterrows():
        cutoff_src.append(parse_dt(r.get("posted_at")) or parse_dt(r.get("first_seen_at")))
    df["sort_date"] = cutoff_src
    return df


def apply_filters(
    df: pd.DataFrame,
    days: int,
    salary_min: int,
    salary_max: int | None,
    permanent_fulltime: bool,
    strict_salary: bool,
    status: str | None = None,
) -> pd.DataFrame:
    if df.empty:
        return df

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)

    out = df.copy()
    reasons = []

    keep = []
    for _, r in out.iterrows():
        why = []

        if status:
            if str(r.get("status") or "").strip().lower() != status.lower():
                why.append(f"status_not_{status}")

        dt = r.get("sort_date")
        if dt is None or dt < cutoff:
            why.append(f"older_than_{days}d_or_no_date")

        if permanent_fulltime and r.get("work_class") == "contract_or_temp":
            why.append("not_permanent_fulltime")

        overlap = salary_overlaps(
            r.get("salary_min_parsed") if pd.notna(r.get("salary_min_parsed")) else None,
            r.get("salary_max_parsed") if pd.notna(r.get("salary_max_parsed")) else None,
            salary_min,
            salary_max,
        )
        if overlap is False:
            why.append("salary_outside_range")
        elif overlap is None and strict_salary:
            why.append("salary_unknown")

        reasons.append(";".join(why))
        keep.append(not why)

    out["filter_fail"] = reasons
    return out.loc[keep].copy()


EXPORT_COLS = [
    "source",
    "cluster",
    "ref_id",
    "keyword",
    "lane",
    "score",
    "score_decision",
    "score_reason",
    "title",
    "company",
    "location",
    "salary_raw",
    "salary_min_parsed",
    "salary_max_parsed",
    "salary_match",
    "employment_type",
    "position_type",
    "work_class",
    "posted_at",
    "first_seen_at",
    "status",
    "link",
    "base_url",
    "description",
]


def main() -> None:
    p = argparse.ArgumentParser(description="Export jobs.sqlite to job.csv")
    p.add_argument("--db", default=DEFAULT_DB)
    p.add_argument("--out", default=DEFAULT_OUT)
    p.add_argument(
        "--status-applied",
        action="store_true",
        help="Filter only jobs with status == 'applied'",
    )
    p.add_argument(
        "--status",
        default=None,
        help="Filter by specific status string (e.g., 'applied', 'interviewing').",
    )
    p.add_argument("--days", type=int, default=DAYS)
    p.add_argument("--salary-min", type=int, default=SALARY_MIN)
    p.add_argument(
        "--salary-max",
        type=int,
        default=SALARY_MAX,
        help="Salary ceiling. Default: 250000. Unknown pay still kept unless --strict-salary.",
    )
    p.add_argument("--permanent-fulltime", action="store_true", default=True)
    p.add_argument("--allow-contract", action="store_true", help="Do not drop contract/part-time")
    p.add_argument("--strict-salary", action="store_true", help="Drop rows with unknown salary")
    p.add_argument("--no-filter", action="store_true", help="Dump every row")
    args = p.parse_args()

    target_status = None
    if not args.no_filter:
        if args.status_applied:
            target_status = "applied"
        elif args.status:
            target_status = args.status

    df = load_jobs(args.db, status=target_status)
    print(f"Loaded {len(df)} rows from {Path(args.db).resolve()}")

    if args.no_filter:
        filtered = df
    else:
        filtered = apply_filters(
            df,
            days=args.days,
            salary_min=args.salary_min,
            salary_max=args.salary_max,
            permanent_fulltime=(args.permanent_fulltime and not args.allow_contract),
            strict_salary=args.strict_salary,
            status=target_status,
        )
        cap = f"${args.salary_max:,}" if args.salary_max else "no max"
        status_info = f"status='{target_status}', " if target_status else "all statuses, "
        print(
            f"Filter: {status_info}last {args.days}d, ${args.salary_min:,}+ ({cap}), "
            f"perm FT, strict_salary={args.strict_salary} -> {len(filtered)} rows"
        )

    cols = [c for c in EXPORT_COLS if c in filtered.columns]
    extra = [c for c in filtered.columns if c not in cols and c != "filter_fail"]
    out_df = filtered[cols + extra]
    out_path = Path(args.out)
    out_df.to_csv(out_path, index=False, encoding="utf-8")
    print(f"Wrote {len(out_df)} rows to {out_path.resolve()}")


if __name__ == "__main__":
    main()