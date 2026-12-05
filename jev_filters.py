"""Hard skip filters for the JEV scorer. Plain code: no LLM, no network, same answer every time.

Three filters. A hit makes jev_scorer give the job decision "reject" with ANZSCO 0, so the score
import sets the status to Skip. The reason starts with "Hard skip:" and is stored as jev_reason.
A job that a filter skips is not sent to JEV.

  salary    the ad states a salary and the TOP of it is under MIN_SALARY_AUD.
            No stated salary, "competitive", an open-ended "$150K+" or commission pay: no skip.
  contract  the ad says contract, fixed-term, temporary, casual, maternity cover, a day rate ...
  visa      the ad needs Australian citizenship or permanent residency, says no sponsorship,
            or needs a security clearance (baseline, NV1, NV2, TSPV). Sa holds a 482 visa.

"Must have the right to work in Australia" is ambiguous. It sets a flag, never a skip.
A flag goes at the end of the JEV reason: "flag: ...".

Settings (environment, read on each call):
  JEV_MIN_SALARY_AUD       default 150000. 0 turns the salary filter off.
  JEV_ALLOW_CONTRACT       default 0. 1 turns the contract filter off.
  JEV_NEEDS_SPONSORSHIP    default 1 (Sa needs a sponsor). 0 turns the visa filter off.

Dry run on a database (no write):
  python jev_filters.py --db database/jobs.sqlite [--samples 5] [--status New,Watch]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MIN_SALARY_AUD = 150_000
HOURS_PER_YEAR = 38 * 52
DAYS_PER_YEAR = 230
PREFIX = "Hard skip: "
ANNUAL_MIN, ANNUAL_MAX = 20_000, 2_000_000


def _flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on", "y")


@dataclass(frozen=True)
class Settings:
    min_salary: int = DEFAULT_MIN_SALARY_AUD
    allow_contract: bool = True
    needs_sponsorship: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        raw = (os.environ.get("JEV_MIN_SALARY_AUD") or "").strip().replace(",", "")
        try:
            floor = int(float(raw)) if raw else DEFAULT_MIN_SALARY_AUD
        except ValueError:
            floor = DEFAULT_MIN_SALARY_AUD
        return cls(min_salary=max(0, floor),
                   allow_contract=_flag("JEV_ALLOW_CONTRACT", True),
                   needs_sponsorship=_flag("JEV_NEEDS_SPONSORSHIP", True))


_FOREIGN = {"usd", "us$", "nzd", "nz$", "gbp", "£", "eur", "€", "sgd", "cad", "c$", "hkd", "hk$", "inr", "php"}
_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_TOKEN = re.compile(
    rf"(?P<cur>A\$|AU\$|AUD|US\$|USD|NZ\$|NZD|GBP|EUR|SGD|HKD|HK\$|CAD|C\$|\$|£|€)?\s?(?P<num>{_NUM})"
    r"(?P<suf>\s?[kK]\b|\s?(?:[mM]|million|billion|bn|mil)\b)?(?P<plus>\+)?", re.I)
_RANGE = re.compile(r"\s*(?:-|–|—|\bup\s+to\b|\bto\b|\band\b)\s*", re.I)
_FOREIGN_AFTER = re.compile(r"^\s?(?:USD|NZD|GBP|EUR|SGD|CAD|HKD)\b", re.I)

_PERIODS = (
    ("hour", re.compile(r"per\s*(?:hour|hr)\b|an\s+hour\b|/\s*h(?:ou)?r\b|\bp\.?\s?h\.?(?=\s|$|[,;)])|\bhourly\b|\bph\b", re.I)),
    ("day", re.compile(r"per\s*day\b|a\s+day\b|/\s*day\b|\bp\.?\s?d\.?(?=\s|$|[,;)])|\bdaily\b|\bday\s+rate\b", re.I)),
    ("week", re.compile(r"per\s*week\b|a\s+week\b|/\s*w(?:ee)?k\b|\bweekly\b|\bp\.?\s?w\.?(?=\s|$|[,;)])", re.I)),
    ("month", re.compile(r"per\s*month\b|a\s+month\b|/\s*mo(?:nth)?\b|\bmonthly\b", re.I)),
    ("year", re.compile(r"per\s*annum\b|\bp\.\s?a\b\.?|\bpa\b|per\s*year\b|per\s*yr\b|a\s+year\b|/\s*y(?:ea)?r\b|\bannual(?:ly)?\b"
                        r"|\+\s*super|plus\s+super|(?:incl(?:usive|uding|\.)?|inc\.?)\s*(?:of\s+)?super|\bsuper(?:annuation)?\b", re.I)),
)
_BEFORE_PERIODS = (
    ("hour", re.compile(r"(?:hourly|hour)\s+rate[^$\d]{0,20}$", re.I)),
    ("day", re.compile(r"(?:daily|day)\s+rate[^$\d]{0,20}$", re.I)),
)
_SAL_WORDS = re.compile(r"\bsalary\b|remuneration|\bpackage\b|\bpay\b|\bpaying\b|\brate\b|\bbase\b|compensation|\bOTE\b|\bearn|\bwage|"
                        r"\bincome\b|total\s+reward|\bband\b|salary\s+range|\bgrade\b|\bsuper\b", re.I)
_NEG_WORDS = re.compile(r"budget|revenue|turnover|portfolio|funding|\bfund\b|\bgrant|\bsales\b|profit|\bassets?\b|\baum\b|raised|valuation|"
                        r"invest|saving|\bspend|\bworth\b|capital|\bloans?\b|\bARR\b|customers|clients|users|travell?ers|nights|members|"
                        r"employees|\bstaff\b|\bpeople\b|properties|stores|locations|\bsites\b|transactions|bookings|vehicles|campers|"
                        r"countries|\bexperience\b|\byears\b|\bFTE\b|\bhc\b", re.I)
_OPEN_BEFORE = re.compile(r"(?:\bfrom|\bmin(?:imum)?(?:\s+of)?|\bstarting(?:\s+at|\s+from)?|\bat\s+least|\bover|\babove|\bupwards\s+of|\b(?:base|salary)\s+from)\s*$", re.I)
_VARIABLE = re.compile(r"commission|\bOTE\b|on[- ]target|uncapped|performance[- ]based", re.I)


@dataclass
class Salary:
    lo: float
    hi: float
    raw: str
    open_ended: bool = False
    variable: bool = False


@dataclass
class SalaryResult:
    found: bool = False
    top: float | None = None
    raw: str = ""
    items: list[Salary] = field(default_factory=list)
    note: str = ""


def _to_value(num: str, suf: str) -> float | None:
    v = float(num.replace(",", ""))
    s = (suf or "").strip().lower()
    if s == "k":
        return v * 1000
    if s:
        return None
    return v


def _period_after(text: str, end: int) -> str | None:
    window = text[end:end + 40]
    best: tuple[int, str] | None = None
    for name, rx in _PERIODS:
        m = rx.search(window)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), name)
    return best[1] if best else None


def _annual(value: float, period: str | None, has_k: bool) -> float | None:
    """The yearly figure, or None when the number is not a clear salary."""
    if period == "hour":
        return value * HOURS_PER_YEAR if 10 <= value <= 1000 else None
    if period == "day":
        return value * DAYS_PER_YEAR if 100 <= value <= 5000 else None
    if period == "week":
        return value * 52 if 300 <= value <= 20000 else None
    if period == "month":
        return value * 12 if 1500 <= value <= 150000 else None
    return value if ANNUAL_MIN <= value <= ANNUAL_MAX else None


def parse_salaries(text: str, forced_context: bool = False) -> list[Salary]:
    """Every salary figure in text, as a yearly AUD range. Money that is not pay (budgets, counts) is left out.

    forced_context: the text is a salary field, so a bare number counts.
    """
    out: list[Salary] = []
    if not text:
        return out
    pos = 0
    for m in _TOKEN.finditer(text):
        if m.start() < pos:
            continue
        if m.start() > 0 and (text[m.start() - 1].isalnum() or text[m.start() - 1] in "._") and not m.group("cur"):
            continue
        cur = (m.group("cur") or "").lower()
        suf = m.group("suf") or ""
        first = _to_value(m.group("num"), suf)
        end, hi_tok, hi_val = m.end(), None, None
        sep = _RANGE.match(text, m.end())
        if sep:
            m2 = _TOKEN.match(text, sep.end())
            if m2 and (not m2.group("cur") or (m2.group("cur") or "").lower() not in _FOREIGN):
                hi_tok = m2
                end = m2.end()
                hi_val = _to_value(m2.group("num"), m2.group("suf") or "")
        pos = end
        if cur in _FOREIGN or _FOREIGN_AFTER.match(text[end:end + 8]):
            continue
        if first is None or (hi_tok is not None and hi_val is None):
            continue
        has_k = bool(suf.strip()) or bool(hi_tok is not None and (hi_tok.group("suf") or "").strip())
        lo, hi = first, hi_val if hi_tok is not None else first
        if hi_tok is not None and not suf.strip() and lo < 1000 and (hi_tok.group("suf") or "").strip().lower() == "k":
            lo *= 1000
        raw_start = m.start()
        raw = text[raw_start:end].strip()
        before = text[max(0, raw_start - 80):raw_start]
        after = text[end:end + 60]
        period = _period_after(text, end)
        if period is None:
            for name, rx in _BEFORE_PERIODS:
                if rx.search(before[-40:]):
                    period = name
                    break
        has_dollar = cur in ("$", "a$", "au$", "aud")
        positive = forced_context or period is not None or bool(_SAL_WORDS.search(before[-60:])) or bool(_SAL_WORDS.search(after[:30]))
        if not positive and has_dollar and has_k:
            positive = True
        if not has_dollar and not has_k and not forced_context and period is None and not re.search(r"salary\W{0,4}$", before[-14:], re.I):
            continue
        if not positive:
            continue
        if period is None and _NEG_WORDS.search(after[:30]) or (period is None and _NEG_WORDS.search(before[-30:]) and not has_k):
            continue
        a_lo, a_hi = _annual(lo, period, has_k), _annual(hi, period, has_k)
        if a_lo is None or a_hi is None:
            continue
        if a_lo > a_hi:
            a_lo, a_hi = a_hi, a_lo
        last_plus = (hi_tok.group("plus") if hi_tok is not None else m.group("plus"))
        single = hi_tok is None
        open_ended = bool(last_plus) or (single and bool(_OPEN_BEFORE.search(before[-25:])))
        variable = bool(_VARIABLE.search(text[max(0, raw_start - 40):end + 80]))
        out.append(Salary(a_lo, a_hi, raw, open_ended, variable))
    return out


def salary_result(job: dict) -> SalaryResult:
    """Read the structured salary first, then the title and description. The top is the highest figure found."""
    items: list[Salary] = []
    field_text = str(job.get("salary") or "")
    if field_text and not field_text.lower().startswith("row("):
        items += parse_salaries("Salary: " + field_text, forced_context=True)
    foreign = bool(re.search(r"\b(?:USD|NZD|GBP|EUR|SGD|CAD|HKD)\b|US\$|NZ\$|£|€", field_text, re.I))
    try:
        hi = float(job.get("maxSalary") or 0)
        lo = float(job.get("minSalary") or 0)
    except (TypeError, ValueError):
        hi = lo = 0.0
    if not foreign and ANNUAL_MIN <= hi <= ANNUAL_MAX and lo <= hi:
        items.append(Salary(lo if lo >= ANNUAL_MIN else hi, hi, f"${int(lo):,}-${int(hi):,}" if lo else f"${int(hi):,}"))
    items += parse_salaries(f"{job.get('title') or ''}\n{job.get('description') or ''}")
    if not items:
        return SalaryResult()
    note = ""
    if any(i.open_ended for i in items):
        note = "open-ended figure"
    elif any(i.variable for i in items):
        note = "commission or OTE pay"
    top_item = max(items, key=lambda i: i.hi)
    return SalaryResult(True, None if note else top_item.hi, top_item.raw, items, note)


def _money(v: float) -> str:
    return f"${v:,.0f}"


_MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
_FIN_TERM = r"(?!\s+(?:deposits?|loans?|rates?|investments?|income|securities|mortgages?|products?|funding|debt|interest|bonds?|instruments?|annuit))"
_CONTRACT_TEXT = [
    ("contract", re.compile(r"\b(?:term|employment(?:\s+type|\s+status)?|work\s+type|job\s+type|contract\s+type|type\s+of\s+employment|engagement|tenure|position\s+type|role\s+type|status)\s*[:–—-]\s*(?:[\w/-]+,?\s+){0,3}?(?:temporary|temp|contract(?:or)?|casual|fixed[- ]term|maximum[- ]term|max[- ]term|term)\b", re.I)),
    ("temporary", re.compile(r"\btemporary\s*[-–—:,]\s*(?:until|to|through|for|up\s+to|\d)", re.I)),
    ("temporary", re.compile(r"\b(?:temporary|temp)[,\s]+(?:role|position|contract|assignment|basis|employment|appointment|opportunity|opportunities|vacancy|cover|engagement|secondment|(?:full|part)[- ]?time)\b", re.I)),
    ("temporary", re.compile(r"\bon\s+a\s+(?:temporary|fixed[- ]term|contract|casual)\s+basis\b|\bis\s+(?:a\s+)?(?:temporary|casual|fixed[- ]term)\s+(?:role|position|appointment|opportunity|engagement)\b", re.I)),
    ("temporary", re.compile(r"\btemp(?:orary)?[\s-]*to[\s-]*perm(?:anent)?\b", re.I)),
    ("fixed-term", re.compile(r"\b(?:fixed|max(?:imum)?)[- ]term\b" + _FIN_TERM, re.I)),
    ("fixed-term", re.compile(r"\b(?:\d+|one|two|three|four|six|nine|twelve|eighteen)[- ]?(?:month|mth|week|year)s?\s+(?:(?:fixed|max(?:imum)?)[- ]term|temporary|maternity\s+(?:leave\s+)?(?:cover|relief|contract)|parental\s+leave\s+(?:cover|contract))\b", re.I)),
    ("contract", re.compile(r"\b(?:\d+|one|two|three|four|six|nine|twelve|eighteen)\+?[- ]?(?:month|mth|week|year)s?\s+(?:rolling\s+|initial\s+)?(?:full[- ]?time\s+|part[- ]?time\s+)?contract\b", re.I)),
    ("contract", re.compile(r"\b(?:initial|short[- ]term|rolling|interim)\s+contract\b|(?<!long-)(?<!long )\bterm\s+contract\b", re.I)),
    ("contract", re.compile(r"\bcontract\s+(?:role|position|opportunity|basis|assignment|engagement|term|period|rate|duration|only|ends?|extension|to\s+perm(?:anent)?|with\s+(?:a\s+)?possible)\b", re.I)),
    ("contract", re.compile(r"\bcontract\s+until\b|\bcontract[- ]to[- ](?:perm|hire)\b|\bday\s+rate\s+contract\b", re.I)),
    ("contract", re.compile(r"\b(?:independent|freelance|self[- ]employed)\s+contractor\b|\bas\s+a\s+contractor\b|\bwe\s+are\s+(?:looking|seeking)\s+for\s+a\s+contractor\b", re.I)),
    ("contract", re.compile(r"\bday\s+rate\b|\bdaily\s+rate\b|\binside\s+IR35\b|\bumbrella\s+company\b", re.I)),
    ("casual", re.compile(r"\bcasual\s+(?:role|position|basis|employment|employee|worker|staff|opportunity|contract|shifts?)\b|\bon\s+a\s+casual\b|\bas\s+a\s+casual\b", re.I)),
    ("cover", re.compile(r"\b(?:maternity|parental|long[- ]service|secondment)\s+(?:leave\s+)?(?:cover|relief|contract|backfill|replacement)\b|\bbackfill\s+for\b", re.I)),
    ("temporary", re.compile(rf"\buntil\s+(?:\d{{1,2}}(?:st|nd|rd|th)?\s+)?{_MONTHS}\s+(?:\d{{1,2}},?\s+)?20\d\d\s*\(?(?:with|and|then|subject|potential)\b", re.I)),
]
_CONTRACT_TITLE = re.compile(r"\(\s*(?:contract|temp(?:orary)?|casual|fixed[- ]term|FTC)\s*\)|[-–—|/,]\s*(?:\d+\s*(?:month|mth)s?\s+)?(?:contract|temp(?:orary)?|casual|fixed[- ]term|FTC)\s*$|"
                             r"\b(?:casual|temp(?:orary)?|fixed[- ]term|FTC)\s*$|^\s*(?:temporary|casual)\s+\w|^\s*contract\s*[-–—:|(]|\bseasonal\s+casual\b|\bcasual\s+(?:registered|enrolled|nurse|educator|carer|assistant)\b|"
                             r"\b\d+[- ]?(?:month|mth)s?\s+contract\b|\bcontract\s*\(\s*\d+", re.I)
_MIXED = re.compile(r"\b(?:contract|temporary|temp|casual)\s*,\s*(?:\w+\s*,?\s*)?(?:and|or)\s+(?:permanent|perm|ongoing)\b|\b(?:permanent|perm|ongoing|full[- ]time)\s*(?:or|/|and|&)\s*(?:fixed[- ]term\s*)?(?:contract|temporary|temp|casual)\b|\b(?:contract|temporary|temp|casual)\s*(?:or|/|and|&)\s*(?:permanent|perm|ongoing|full[- ]time)\b", re.I)
_NEGATED = re.compile(r"(?:\bnot\s+(?:a|an)?|\bno\b|\bnon[- ]|\bnever\b|\brather\s+than|\binstead\s+of|\bwithout|\bnot\s+offer\w*)\W*$", re.I)
_POOL = re.compile(r"talent\s+pool|\bfuture\b|may\s+(?:arise|be\s+created|become|be\s+used)|similar\s+(?:future\s+)?roles|contact(?:ed)?\s+for", re.I)
_PERMANENT_NEAR = re.compile(r"\b(?:permanent|perm|ongoing)\b", re.I)
_STRUCT_CONTRACT = re.compile(r"contract|temp|casual|fixed|seasonal|freelance|part[- ]?time|intern|apprentice|volunteer", re.I)


@dataclass
class Hit:
    kind: str
    reason: str
    evidence: str = ""


def _clean(s: str, n: int = 60) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    s = s.replace(";", ",").replace(". ", " ")
    return s[:n]


def _context(text: str, m: re.Match, left: int = 20, right: int = 30) -> str:
    return _clean(text[max(0, m.start() - left):m.end() + right], 80)


def contract_hit(job: dict) -> tuple[Hit | None, str | None]:
    """(hit, flag). A hit is a skip. A flag is a note for the reason text."""
    for key in ("employment_type", "position_type", "work_type"):
        val = str(job.get(key) or "")
        m = _STRUCT_CONTRACT.search(val)
        if m:
            return Hit("contract", f"contract or not full-time permanent ({key} {_clean(val, 30)!r})", val), None
    title = str(job.get("title") or "")
    text = f"{title}\n{job.get('description') or ''}"
    mixed = _MIXED.search(text)
    if _CONTRACT_TITLE.search(title):
        return Hit("contract", f"contract or temporary (title {_clean(title, 50)!r})", title), None
    for label, rx in _CONTRACT_TEXT:
        for m in rx.finditer(text):
            if _NEGATED.search(text[max(0, m.start() - 16):m.start()]):
                continue
            if _POOL.search(text[max(0, m.start() - 90):m.end() + 40]):
                continue
            near = text[max(0, m.start() - 60):m.start()].rsplit("\n", 1)[-1]
            if _PERMANENT_NEAR.search(near) and label != "contract" or mixed and mixed.start() - 40 <= m.start() <= mixed.end():
                return None, f"permanent and contract wording together ({_clean(near + m.group(0), 50)!r}): check"
            return Hit("contract", f"{label} role ({_context(text, m)!r})", m.group(0)), None
    if mixed:
        return None, f"permanent or contract ({_clean(mixed.group(0), 40)!r}): check"
    return None, None


_CIT = re.compile(r"\b(?:citizen(?:s|ship)?|permanent\s+resident(?:s)?|permanent\s+residency|(?:australian|aus|nz)\s+PR\b|\bPR\s+(?:holders?|status)|citizen\s*(?:or|/|and|&)\s*PR\b|\bPR\s*(?:or|/|and|&)\s*(?:australian\s+)?citizen)", re.I)
_REQ = re.compile(r"\bmust\b|\bonly\b|\brequired?\b|\brequirement|\bessential\b|\bmandatory\b|\bneed(?:s|ed)?\b|\beligib|\brestricted\b|\blimited\s+to\b|\bopen\s+to\b|"
                  r"\bhold\b|\bholder|\bcriteria\b|\bprerequisite|\bcondition\s+of\b|\bto\s+apply\b|\bcan\s+apply\b|\bapplicants?\s+(?:are|must|who)|\bavailable\s+to\b|\bbe\s+an?\b|\bbring\b|\bqualifications?\b|\bselection\s+criteria\b", re.I)
_CIT_SOFT = re.compile(r"\bvisa\b|work\s*rights|right\s+to\s+work|(?:eligible|able|entitled|authori[sz]ed)\s+to\s+work|sponsor|\bprefer|\bdesirable\b|\badvantage\b|"
                       r"\bwelcome|\bencourag|\bbonus\b|\bnice\s+to\s+have\b|\bbeneficial\b|\bhighly\s+regarded\b|\bor\s+equivalent\b|\bwho\s+(?:are|have)\s+(?:the\s+)?right\b", re.I)
_CIT_PHRASE_HARD = re.compile(r"\b(?:citizen(?:s|ship)?|permanent\s+resident(?:s)?|PR)\s+only\b|\bonly\s+(?:australian\s+)?(?:citizen|permanent\s+resident|PR\b)|"
                              r"\b(?:australian|aus|nz|new\s+zealand)\s+citizens?\s*(?:or|/|and|&)\s*(?:australian\s+|aus\s+)?(?:permanent\s+resident|PR\b)s?\s+(?:only|are\s+eligible|required)", re.I)
_CLEARANCE = re.compile(r"\b(?:baseline|NV[12]|negative\s+vector(?:\s*[12])?|positive\s+vector|TSPV|top\s*secret|AGSVA)\b[^.\n]{0,40}\b(?:security\s+)?clearance|"
                        r"\b(?:security\s+)?clearance\b[^.\n]{0,25}\b(?:baseline|NV[12]|negative\s+vector|positive\s+vector|TSPV|top\s*secret)\b|"
                        r"\baustralian\s+government\s+security\s+clearance|\b(?:hold|obtain|maintain|have)\s+(?:an?\s+)?(?:active\s+|current\s+)?(?:NV[12]|baseline)\b", re.I)
_NOSPONSOR = re.compile(
    r"\bno\s+(?:visa\s+)?sponsorship\b|"
    r"\b(?:unable|not\s+able|cannot|can't|can\s?not|won't|will\s+not|do(?:es)?\s+not|don't|doesn't|not\s+in\s+a\s+position|not\s+willing|not\s+prepared)\s+(?:to\s+)?(?:offer\s+|provide\s+|support\s+|consider\s+|be\s+able\s+to\s+)?(?:visa\s+)?sponsor(?:ship)?\b|"
    r"\bsponsorship\s+(?:is\s+|will\s+)?(?:not|unavailable)\s*(?:be\s+)?(?:available|offered|provided|considered|supported)?|"
    r"\bwithout\s+(?:the\s+need\s+for\s+)?(?:visa\s+)?sponsorship|\b(?:not|in)\s*eligible\s+for\s+(?:visa\s+)?sponsorship|"
    r"\b(?:full|unrestricted)(?:\s+and\s+(?:full|unrestricted))?\s+(?:work(?:ing)?\s+rights|rights?\s+to\s+work|work\s+entitlement|work\s+authori[sz]ation)|"
    r"\bvisa\s+holders?\s+(?:are\s+|will\s+be\s+)?(?:not|ineligible)|\btemporary\s+visa\s+holders?\s+(?:are\s+|will\s+be\s+)?(?:not|ineligible)", re.I)
_OFFER = re.compile(r"\b(?:visa\s+)?sponsorship\s+(?:is\s+|may\s+be\s+|will\s+be\s+|can\s+be\s+)?(?:available|offered|provided|supported|possible|considered)\b|"
                    r"\b(?:will|can|able\s+to|happy\s+to|may|open\s+to|willing\s+to|prepared\s+to)\s+(?:consider\s+|offer\s+|provide\s+|support\s+)?(?:visa\s+)?sponsor|"
                    r"\bwe\s+(?:offer|provide|support|can\s+offer)\s+(?:visa\s+)?sponsorship|\b(?:subclass\s+)?482\b|\bTSS\s+visa|"
                    r"\bsponsorship\s+available", re.I)
_OFFER_NEG = re.compile(r"(?:\bno\b|\bnot\b|n't|\bunable\b|\bcannot\b|\bwithout\b|\bnever\b)\W*(?:\w+\W+){0,3}$", re.I)
_RTW = re.compile(r"(?:right|rights|eligible|eligibility|entitle\w*|permission|authori[sz]ed|authori[sz]ation)\s+to\s+work\s+(?:in|within)\s+(?:australia|aus)\b|"
                  r"\b(?:valid|current)\s+work\s*rights|work\s+rights\s+(?:in|for)\s+australia|\b(?:australian|aus)\s+work\s+rights|"
                  r"\bwork\s+rights\b|\bvalid\s+visa\b|\bwork\s+visa\b", re.I)


_EEO = re.compile(r"discriminat|equal\s+opportunit|national\s+origin|nationality|protected\s+(?:class|veteran|status|characteristic)|\brace\b|\breligion\b|"
                  r"\bgender\b|\bsexual\s+orientation|\bmarital\b|diversity|inclusi(?:on|ve)", re.I)


def _sentences(text: str) -> list[str]:
    """Sentences and bullets. A short heading line ("Required Qualifications") joins the line after it."""
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+|;|\u2022|•", text) if s.strip()]
    out: list[str] = []
    for i, part in enumerate(parts):
        out.append(part)
        if i and len(parts[i - 1]) <= 40 and parts[i - 1][-1] not in ".!?":
            out[-1] = parts[i - 1] + " " + part
    return out


def visa_hit(job: dict) -> tuple[Hit | None, str | None]:
    text = f"{job.get('title') or ''}\n{job.get('description') or ''}"
    offered = any(not _OFFER_NEG.search(text[max(0, m.start() - 30):m.start()]) for m in _OFFER.finditer(text))
    soft_flag: str | None = None
    found: Hit | None = None
    for s in _sentences(text):
        m = _NOSPONSOR.search(s)
        if m:
            soft_flag = soft_flag or f"no sponsorship or full work rights stated ({_context(s, m, 25, 25)!r}): check"
        m = _CLEARANCE.search(s)
        if m:
            if re.search(r"\bprefer|desirable|advantage|beneficial|nice\s+to\s+have|highly\s+regarded", s, re.I):
                soft_flag = soft_flag or f"security clearance preferred ({_clean(m.group(0), 40)!r})"
                continue
            found = found or Hit("visa", f"security clearance needs citizenship ({_context(s, m, 20, 25)!r})", m.group(0))
            continue
        if _EEO.search(s):
            continue
        m = _CIT_PHRASE_HARD.search(s)
        c = m or (_CIT.search(s) if _REQ.search(s) else None)
        if c:
            if m is None and _CIT_SOFT.search(s):
                soft_flag = soft_flag or f"citizen or PR mentioned with a softer wording ({_context(s, c, 25, 40)!r}): check"
                continue
            if m is not None and re.search(r"\bprefer|desirable|advantage|welcome|encourag", s[max(0, m.start() - 60):m.end() + 60], re.I):
                soft_flag = soft_flag or f"citizen or PR preferred ({_context(s, c, 25, 40)!r}): check"
                continue
            found = found or Hit("visa", f"citizen or PR only ({_context(s, c, 25, 40)!r})", c.group(0))
            continue
        cm = _CIT.search(s)
        if cm and re.search(r"\bprefer|desirable|advantage|beneficial", s, re.I):
            soft_flag = soft_flag or f"citizen or PR preferred ({_context(s, cm, 25, 40)!r}): check"
            continue
        if _RTW.search(s):
            soft_flag = soft_flag or "needs the right to work in Australia: check sponsorship"
    if found and offered:
        return None, f"restriction ({_clean(found.evidence, 40)!r}) and sponsorship offered: check"
    return found, soft_flag


@dataclass
class Verdict:
    hits: list[Hit] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    @property
    def skip(self) -> bool:
        return bool(self.hits)

    @property
    def reason(self) -> str:
        """For jev_reason. The first part is short because the register grid cuts the text at the first ';'."""
        if not self.hits:
            return ""
        return PREFIX + "; ".join(h.reason for h in self.hits)

    @property
    def flag_text(self) -> str:
        return "flag: " + "; ".join(self.flags) if self.flags else ""


def check(job: dict, settings: Settings | None = None) -> Verdict:
    """Run the three filters on one job dict (title, description, salary fields, employment_type ...)."""
    cfg = settings or Settings.from_env()
    v = Verdict()
    if cfg.min_salary > 0:
        s = salary_result(job)
        if s.found and s.top is not None and s.top < cfg.min_salary:
            v.hits.append(Hit("salary", f"salary {_clean(s.raw, 40)} (top about {_money(s.top)} a year) is under {_money(cfg.min_salary)} AUD", s.raw))
        elif s.found and s.note:
            v.flags.append(f"salary {_clean(s.raw, 30)} has a {s.note}: not skipped")
    if not cfg.allow_contract:
        hit, flag = contract_hit(job)
        if hit:
            v.hits.append(hit)
        elif flag:
            v.flags.append(flag)
    if cfg.needs_sponsorship:
        hit, flag = visa_hit(job)
        if hit:
            v.hits.append(hit)
        elif flag:
            v.flags.append(flag)
    return v


def _job_from_row(r: sqlite3.Row) -> dict:
    try:
        meta = json.loads(r["metadata_json"] or "{}")
    except json.JSONDecodeError:
        meta = {}
    return {"ref_id": r["ref_id"], "title": r["title"], "company": r["company"], "source": r["source"], "description": r["description"] or "",
            "employment_type": meta.get("employment_type") or meta.get("employmentType"), "position_type": meta.get("position_type") or meta.get("positionType"),
            "work_type": meta.get("work_type"), "salary": meta.get("salary") or meta.get("salary_raw"),
            "minSalary": meta.get("minSalary"), "maxSalary": meta.get("maxSalary")}


def dry_run(db_path: str | Path, statuses: list[str] | None = None, samples: int = 5, settings: Settings | None = None) -> dict:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    sql, args = "SELECT * FROM jobs", []
    if statuses:
        sql += f" WHERE status IN ({','.join('?' * len(statuses))})"
        args = statuses
    rows = conn.execute(sql, args).fetchall()
    conn.close()
    out = {"db": str(db_path), "jobs": len(rows), "with_description": 0, "skipped": 0, "by_filter": {}, "by_source": {},
           "flagged": 0, "samples": {"salary": [], "contract": [], "visa": [], "flag": []}, "only_one_filter": {}}
    for r in rows:
        job = _job_from_row(r)
        out["with_description"] += len(job["description"]) >= 200
        v = check(job, settings)
        if v.flags:
            out["flagged"] += 1
            if len(out["samples"]["flag"]) < samples:
                out["samples"]["flag"].append({"ref_id": r["ref_id"], "title": r["title"], "company": r["company"], "source": r["source"], "status": r["status"], "flags": v.flags})
        if not v.skip:
            continue
        out["skipped"] += 1
        out["by_source"][r["source"]] = out["by_source"].get(r["source"], 0) + 1
        for h in v.hits:
            out["by_filter"][h.kind] = out["by_filter"].get(h.kind, 0) + 1
            if len(out["samples"][h.kind]) < samples:
                out["samples"][h.kind].append({"ref_id": r["ref_id"], "title": r["title"], "company": r["company"], "source": r["source"], "status": r["status"], "reason": v.reason})
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Dry run of the JEV hard skip filters on a database. Writes nothing.")
    p.add_argument("--db", required=True)
    p.add_argument("--status", default="", help="Comma list, e.g. New,Watch. Default: all rows.")
    p.add_argument("--samples", type=int, default=5)
    p.add_argument("--json", metavar="OUT", help="Write the full result here.")
    a = p.parse_args(argv)
    res = dry_run(a.db, [s.strip() for s in a.status.split(",") if s.strip()] or None, a.samples)
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{res['jobs']} jobs, {res['skipped']} would be skipped {res['by_filter']}, {res['flagged']} flagged. By source {res['by_source']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
