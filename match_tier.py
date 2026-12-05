"""Match tier from the two scores. The UI copy is web/src/domain/tier.ts (matchTier).

Both scores are on 0-100:
  ANZSCO 224712 score: jev_scorer.decide writes 0-100 (0 for reject).
  Fit to candidate: JEV answers a 0-4 level; jev_scorer.decide stores level x 25, so 0-100.
  Older imports (fit CSVs) are already 0-100.
A missing score counts as not above any limit.

Tiers, checked in this order:
  top        both scores > TIER_HIGH
  highlight  either score > TIER_HIGH
  review     both scores > TIER_MID
  below      everything else
"""
from __future__ import annotations

from typing import Literal, Optional

TIER_HIGH = 60.0
TIER_MID = 40.0
Tier = Literal["top", "highlight", "review", "below"]
TIERS: tuple[Tier, ...] = ("top", "highlight", "review", "below")
RANK: dict[Tier, int] = {"top": 3, "highlight": 2, "review": 1, "below": 0}


def _above(score: Optional[float], limit: float) -> bool:
    return score is not None and score > limit


def match_tier(anzsco: Optional[float], fit: Optional[float]) -> Tier:
    if _above(anzsco, TIER_HIGH) and _above(fit, TIER_HIGH):
        return "top"
    if _above(anzsco, TIER_HIGH) or _above(fit, TIER_HIGH):
        return "highlight"
    if _above(anzsco, TIER_MID) and _above(fit, TIER_MID):
        return "review"
    return "below"


def tier_sql(anzsco: str, fit: str) -> str:
    """The same rule as match_tier in SQL. A NULL comparison is not true, like _above."""
    a, f = f"({anzsco})", f"({fit})"
    return (f"(CASE WHEN {a} > {TIER_HIGH} AND {f} > {TIER_HIGH} THEN 'top'"
            f" WHEN {a} > {TIER_HIGH} OR {f} > {TIER_HIGH} THEN 'highlight'"
            f" WHEN {a} > {TIER_MID} AND {f} > {TIER_MID} THEN 'review' ELSE 'below' END)")


def rank_sql(tier_expr: str) -> str:
    return "(CASE " + tier_expr + " " + " ".join(f"WHEN '{t}' THEN {r}" for t, r in RANK.items()) + " END)"
