"""Financial services roster: the known banks and insurers in database/banks_sydney.json.

jev_scorer.py uses roster_match first. JEV judges the employer only when the roster does not match.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_EXTRA_NAMES = {
    "NAB": ["National Australia Bank"],
    "Commonwealth Bank": ["CommBank", "CBA"],
    "J.P. Morgan": ["JPMorgan", "JP Morgan", "J.P.Morgan"],
    "Bank of America": ["BofA"],
    "Macquarie Group": ["Macquarie Bank"],
}


_NOT_FINANCIAL = re.compile(r"\b(school|university|college|council|hospital)\b", re.IGNORECASE)


def load_bank_names(path: Path) -> list[str]:
    """Roster names plus known aliases. The short indeed_match tokens are left out on purpose
    ("Macquarie" alone also names a university)."""
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    names: list[str] = []
    for row in rows:
        name = (row.get("name") or "").strip()
        if name:
            names.append(name)
            names.extend(_EXTRA_NAMES.get(name, []))
    return sorted(set(names))


def roster_match(company: str, bank_names: list[str]) -> bool:
    """True when the company name starts with a roster name, as a whole word.
    Names of 4 characters or fewer must match case exactly, so "ING" does not match
    "Ingham" and "ANZ" in "Dulux ANZ" is not a bank."""
    company = (company or "").strip()
    if _NOT_FINANCIAL.search(company):
        return False
    for name in bank_names:
        pattern = "^" + re.escape(name) + r"(?![A-Za-z0-9])"
        flags = re.IGNORECASE if len(name) > 4 else 0
        if re.search(pattern, company, flags):
            return True
    return False
