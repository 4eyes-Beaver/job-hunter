"""Match tier rule at the edges, in Python and in the SQL the register filters and sorts with."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from match_tier import TIER_HIGH, TIER_MID, match_tier, rank_sql, tier_sql  # noqa: E402

EDGES = [
    (61, 61, "top"),
    (60, 61, "highlight"),
    (61, 60, "highlight"),
    (61, 0, "highlight"),
    (0, 61, "highlight"),
    (61, None, "highlight"),
    (60, 60, "review"),
    (41, 41, "review"),
    (40, 41, "below"),
    (41, 40, "below"),
    (40, 40, "below"),
    (None, None, "below"),
    (None, 50, "below"),
    (100, 100, "top"),
]


def test_limits_are_the_named_constants():
    assert (TIER_HIGH, TIER_MID) == (60, 40)


@pytest.mark.parametrize("anzsco,fit,tier", EDGES)
def test_match_tier_edges(anzsco, fit, tier):
    assert match_tier(anzsco, fit) == tier


def test_sql_gives_the_same_tier_and_ranks_top_first():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t (a REAL, f REAL)")
    conn.executemany("INSERT INTO t VALUES (?, ?)", [(a, f) for a, f, _ in EDGES])
    expr = tier_sql("a", "f")
    got = [r[0] for r in conn.execute(f"SELECT {expr} FROM t ORDER BY rowid")]
    assert got == [t for _, _, t in EDGES]
    ranked = [r[0] for r in conn.execute(f"SELECT {expr} FROM t ORDER BY {rank_sql(expr)} DESC, rowid")]
    assert ranked[0] == "top" and ranked[-1] == "below"
