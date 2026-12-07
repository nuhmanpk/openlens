"""Value equivalence: the same number or date written differently.

Agents normalize what they extract: ``$1,250.00`` becomes ``1250``, ``12 March 2024``
becomes ``2024-03-12``. These are not errors. This module parses numbers and dates
so a value can be matched to the page by meaning, while a changed digit still fails.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Optional, Set, Tuple

_CURRENCY = "$€£¥₹₩₽₺₪฿₫"
_NUM = re.compile(
    r"^[(\-−]?\s*(?:[A-Z]{3}\s)?[" + _CURRENCY + r"]?\s*[\-−]?"
    r"(\d{1,3}(?:[,.'   ]\d{3})+|\d+)([.,]\d+)?\s*%?\s*[" + _CURRENCY + r"]?\s*(?:[A-Z]{3})?\)?$"
)

MONTHS = {
    m: i + 1
    for i, names in enumerate(
        [
            ("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"), ("may",),
            ("june", "jun"), ("july", "jul"), ("august", "aug"), ("september", "sep", "sept"),
            ("october", "oct"), ("november", "nov"), ("december", "dec"),
        ]
    )
    for m in names
}


def parse_number(s: str) -> Optional[Decimal]:
    """``"$1,250.00"`` -> ``Decimal("1250.00")``. European ``1.250,00`` is understood too.
    Returns ``None`` for anything that is not a single number (dates, IDs, phone numbers)."""
    t = s.strip().rstrip(".,;:")
    m = _NUM.match(t)
    if not m:
        return None
    intpart, frac = m.group(1), m.group(2) or ""
    sep = re.findall(r"[,.'   ]", intpart)
    if sep and len(set(sep)) > 1:
        return None
    if sep and frac and frac[0] == sep[0]:
        return None  # "1,250,00": separators collide
    digits = re.sub(r"[,.'   ]", "", intpart)
    if not sep and not frac and len(digits) > 1 and digits.startswith("0"):
        return None  # leading zero: an ID ("0042"), not a quantity
    neg = t.startswith(("-", "−", "(")) or "-" in t[: m.start(1)] or "−" in t[: m.start(1)]
    try:
        v = Decimal(digits + ("." + frac[1:] if frac else ""))
    except InvalidOperation:  # pragma: no cover
        return None
    return -v if neg else v


_D_ISO = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$")
_D_NUM = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2}|\d{4})$")
_D_DMY = re.compile(r"^(\d{1,2})(?:st|nd|rd|th)?[\s\-./]+([a-z]+)\.?,?[\s\-./]+(\d{2}|\d{4})$", re.I)
_D_MDY = re.compile(r"^([a-z]+)\.?[\s\-./]+(\d{1,2})(?:st|nd|rd|th)?,?[\s\-./]+(\d{2}|\d{4})$", re.I)

Date = Tuple[int, int, int]


def _year(y: str) -> int:
    v = int(y)
    return v + (2000 if v < 70 else 1900) if len(y) == 2 else v


def _ok(y: int, m: int, d: int) -> bool:
    return 1 <= m <= 12 and 1 <= d <= 31 and 1000 <= y <= 2999


def parse_dates(s: str) -> Set[Date]:
    """Every reading of ``s`` as a date: ``"03/04/2024"`` is both March 4 and April 3."""
    t = re.sub(r"\s+", " ", s.strip().rstrip(".,;:"))
    out: Set[Date] = set()
    m = _D_ISO.match(t)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if _ok(y, mo, d):
            out.add((y, mo, d))
        return out
    m = _D_NUM.match(t)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), _year(m.group(3))
        for mo, d in ((a, b), (b, a)):
            if _ok(y, mo, d):
                out.add((y, mo, d))
        return out
    m = _D_DMY.match(t)
    if m and m.group(2).lower() in MONTHS:
        y, mo, d = _year(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))
        if _ok(y, mo, d):
            out.add((y, mo, d))
        return out
    m = _D_MDY.match(t)
    if m and m.group(1).lower() in MONTHS:
        y, mo, d = _year(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2))
        if _ok(y, mo, d):
            out.add((y, mo, d))
    return out


def equivalent(a: str, b: str) -> bool:
    """True if ``a`` and ``b`` are the same number or the same date, written differently."""
    da = parse_dates(a)
    if da:
        return bool(da & parse_dates(b))
    na = parse_number(a)
    if na is None:
        return False
    nb = parse_number(b)
    return nb is not None and na == nb


def kind(s: str) -> str:
    """Rough kind of a value: ``date``, ``number``, ``email``, ``url``, ``id`` or ``text``."""
    from .text import _EMAIL, _URL

    t = s.strip()
    if parse_dates(t):
        return "date"
    if parse_number(t) is not None:
        return "number"
    if _EMAIL.match(t):
        return "email"
    if _URL.match(t):
        return "url"
    if re.search(r"\d", t):
        return "id"
    return "text"
