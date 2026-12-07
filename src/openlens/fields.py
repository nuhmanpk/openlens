"""Check extracted fields against the page.

An agent extracts ``{"invoice_number": "INV-0042", "total": "$1,520.00"}`` from a
document. :func:`check_fields` looks for every value on the page and answers, per
field:

``found``     The value is on the page: same characters, or the same number or date
              written differently (``1250`` for ``$1,250.00``, ``2024-03-12`` for
              ``12 March 2024``).
``mismatch``  The page has a different value where this one should be: next to the
              field's label, or a close variant elsewhere (``$1,250.00`` for
              ``$1,520.00``). ``page_value`` says what the page has.
``missing``   Nothing like it on the page.

Nested JSON is flattened (``line_items.0.amount``). ``None``, booleans and empty
strings are skipped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Mapping, Optional, Tuple

from .evidence import Match, PageIndex, box
from .text import alnum_key, is_critical
from .values import MONTHS, equivalent, kind as value_kind, parse_dates, parse_number


@dataclass
class FieldResult:
    key: str
    value: str
    status: str
    """``found``, ``mismatch`` or ``missing``."""
    match: Optional[str] = None
    """How it was found: ``exact``, ``normalized``, ``equivalent`` (found) or ``fuzzy`` (mismatch)."""
    page_value: Optional[str] = None
    """What the page says (for ``mismatch``: the value the page has instead)."""
    page: Optional[int] = None
    """1-based page number."""
    line: Optional[str] = None
    bbox: Optional[Tuple[float, float, float, float]] = None
    note: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "found"

    def to_dict(self) -> dict:
        d: Dict[str, Any] = {"key": self.key, "value": self.value, "status": self.status}
        if self.match:
            d["match"] = self.match
        if self.page_value is not None:
            d["page_value"] = self.page_value
        if self.page is not None:
            d.update(page=self.page, line=self.line, bbox=box(self.bbox))
        if self.note:
            d["note"] = self.note
        return d


@dataclass
class FieldsReport:
    fields: List[FieldResult] = field(default_factory=list)

    @property
    def counts(self) -> Dict[str, int]:
        c = {"found": 0, "mismatch": 0, "missing": 0}
        for f in self.fields:
            c[f.status] = c.get(f.status, 0) + 1
        return c

    @property
    def score(self) -> float:
        """Share of fields found on the page."""
        return 1.0 if not self.fields else self.counts["found"] / len(self.fields)

    @property
    def issues(self) -> List[FieldResult]:
        order = {"mismatch": 0, "missing": 1}
        return sorted((f for f in self.fields if not f.ok), key=lambda f: order.get(f.status, 2))

    @property
    def verdict(self) -> str:
        """``pass`` if every field is on the page, else ``fix``."""
        return "pass" if not self.issues else "fix"

    def passed(self) -> bool:
        return self.verdict == "pass"

    def corrected(self) -> Dict[str, str]:
        """``{key: value}`` with every mismatch replaced by what the page says.
        Missing fields keep their value; check them by hand or re-extract."""
        return {f.key: (f.page_value if f.status == "mismatch" and f.page_value else f.value) for f in self.fields}

    def __getitem__(self, key: str) -> FieldResult:
        for f in self.fields:
            if f.key == key:
                return f
        raise KeyError(key)

    def __iter__(self) -> Iterator[FieldResult]:
        return iter(self.fields)

    def __len__(self) -> int:
        return len(self.fields)

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "score": round(self.score, 4),
            "counts": self.counts,
            "fields": [f.to_dict() for f in self.fields],
        }

    def to_agent(self) -> dict:
        """Compact: verdict, counts, and only the fields that need attention."""
        return {"verdict": self.verdict, "counts": self.counts, "issues": [f.to_dict() for f in self.issues]}

    def summary(self) -> str:
        c = self.counts
        lines = [f"{self.verdict}   found {c['found']}  mismatch {c['mismatch']}  missing {c['missing']}"]
        for f in self.fields:
            where = f" [{f.line}]" if f.line else ""
            if f.status == "found":
                lines.append(f"  ok        {f.key} = {f.value!r}{where}")
            elif f.status == "mismatch":
                lines.append(f"  MISMATCH  {f.key} = {f.value!r}, page says {f.page_value!r}{where}")
            else:
                lines.append(f"  MISSING   {f.key} = {f.value!r}")
            if f.note:
                lines.append(f"            {f.note}")
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.summary()


# --- flattening ---------------------------------------------------------------


def flatten(obj: Any, prefix: str = "") -> Iterator[Tuple[str, str]]:
    """``{"a": {"b": [1, 2]}}`` -> ``("a.b.0", "1"), ("a.b.1", "2")``."""
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            yield from flatten(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from flatten(v, f"{prefix}.{i}" if prefix else str(i))
    elif obj is None or isinstance(obj, bool):
        return
    else:
        s = _fmt(obj).strip()
        if s:
            yield prefix, s


def _fmt(v: Any) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def label_of(key: str) -> str:
    """``"line_items.0.unitPrice"`` -> ``"unit price"``."""
    parts = [p for p in key.split(".") if not p.isdigit()]
    last = parts[-1] if parts else key
    last = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", last)
    return re.sub(r"[_\-]+", " ", last).strip().lower()


# --- the check ------------------------------------------------------------------


def check_fields(doc, fields: Mapping, *, pages=None) -> FieldsReport:
    indexes = [doc.index(p) for p in doc._select(pages)]
    out = FieldsReport()
    for key, value in flatten(fields):
        out.fields.append(check_field(indexes, key, value))
    return out


def check_field(indexes: List[PageIndex], key: str, value: str) -> FieldResult:
    from .evidence import search

    cands = search(indexes, value, k=8, min_score=0.5)
    exact = [m for m in cands if m.exact]
    equiv = _equivalents(indexes, value) if not exact else []
    label = _label(indexes, key)
    at_label = _value_at(indexes, label, value) if label else None
    hits = exact + equiv

    if hits:
        pick = min(hits, key=lambda m: _dist(label, m)) if label else hits[0]
        if (
            label is not None
            and at_label is not None
            and not _overlaps(at_label, pick)
            and _same_kind(value, at_label.text)
            and not _same_value(value, at_label.text)
        ):
            return _result(
                key, value, "mismatch", at_label, "fuzzy",
                note=f"value appears at {pick.line}, but the {label.text!r} label at {label.line} has {at_label.text!r}",
            )
        return _result(key, value, "found", pick, pick.kind if pick.kind != "fuzzy" else "normalized")

    if at_label is not None and (_same_kind(value, at_label.text) or _sim(value, at_label.text) >= 0.5):
        return _result(key, value, "mismatch", at_label, "fuzzy", note=f"next to the {label.text!r} label")
    close = [m for m in cands if m.score >= 0.6 and (m.critical_mismatch or m.score >= 0.75)]
    if close and label is not None:
        close.sort(key=lambda m: _dist(label, m))
    if close:
        return _result(key, value, "mismatch", close[0], "fuzzy")
    return FieldResult(key=key, value=value, status="missing")


def _result(key, value, status, m: Match, match: str, note: str = "") -> FieldResult:
    return FieldResult(
        key=key,
        value=value,
        status=status,
        match=match,
        page_value=_trim(m.text),
        page=m.page + 1,
        line=m.line,
        bbox=m.bbox,
        note=note,
    )


def _trim(s: str) -> str:
    return s.strip().strip(":;,")


def _sim(a: str, b: str) -> float:
    from rapidfuzz.distance import Levenshtein

    return Levenshtein.normalized_similarity(alnum_key(a), alnum_key(b))


def _same_value(a: str, b: str) -> bool:
    return alnum_key(a) == alnum_key(b) or equivalent(a, b)


def _same_kind(a: str, b: str) -> bool:
    ka, kb = value_kind(a), value_kind(b)
    return ka == kb and ka != "text"


def _equivalents(indexes: List[PageIndex], value: str) -> List[Match]:
    """Page spans of 1-4 words that are the same number or date as ``value``."""
    is_date = bool(parse_dates(value))
    if not is_date and parse_number(value) is None:
        return []
    out = []
    sizes = (1, 2, 3, 4) if is_date else (1, 2)
    for ix in indexes:
        n = len(ix.words)
        for a in range(n):
            for size in sizes:
                b = a + size
                if b > n:
                    break
                t = _trim(ix.span_text(a, b))
                if t and equivalent(value, t):
                    out.append(ix.match(a, b, 1.0, "equivalent"))
                    break
    return out


def _label(indexes: List[PageIndex], key: str) -> Optional[Match]:
    from .evidence import search

    lab = label_of(key)
    if len(alnum_key(lab)) < 2:
        return None
    need = 2 if len(lab.split()) >= 2 else 1
    hits = [m for m in search(indexes, lab, k=3, min_score=0.75) if m.bbox and m.words[1] - m.words[0] >= need]
    return hits[0] if hits else None


def _value_at(indexes: List[PageIndex], label: Match, value: str) -> Optional[Match]:
    """The words right of the label on its row, or else on the line below it."""
    ix = next((i for i in indexes if i.page == label.page), None)
    if ix is None or label.bbox is None:
        return None
    n = max(1, len(value.split()))
    lb = label.bbox
    h = max(1.0, lb[3] - lb[1])
    a0, b0 = label.words
    right = [
        j for j, w in enumerate(ix.words)
        if not a0 <= j < b0 and w.bbox and _row_overlap(lb, w.bbox) > 0.5 and w.bbox[0] >= lb[2] - 2 and w.bbox[0] - lb[2] < h * 30
    ]
    right = [j for j in right if alnum_key(ix.words[j].text)]
    if right:
        right.sort(key=lambda j: ix.words[j].bbox[0])
        right = _skip_label_rest(ix, right, value)
        if right:
            return _run(ix, _take(ix, right, value, n))
    below = [
        j for j, w in enumerate(ix.words)
        if w.bbox
        and -h * 0.4 <= w.bbox[1] - lb[3] < h * 2.5
        and _row_overlap(lb, w.bbox) < 0.5
        and w.bbox[0] < lb[2] + h * 4
        and w.bbox[2] > lb[0] - h * 2
    ]
    if below:
        top = min(ix.words[j].bbox[1] for j in below)
        row = sorted((j for j in below if ix.words[j].bbox[1] - top < h * 0.5), key=lambda j: ix.words[j].bbox[0])
        # only words under the label's column, up to the next gap
        return _run(ix, _take(ix, row, value, n))
    return None


def _take(ix: PageIndex, js: List[int], value: str, n: int) -> List[int]:
    """The first ``n`` words; for a date, the longest run of up to 4 words that reads as one."""
    if parse_dates(value):
        for size in (4, 3, 2, 1):
            run = js[:size]
            if len(run) == size and parse_dates(_trim(" ".join(ix.words[j].text for j in run))):
                return run
    return js[:n]


def _skip_label_rest(ix: PageIndex, js: List[int], value: str) -> List[int]:
    """Drop the rest of a multi-word label ("Total" + "due:") before the value."""
    for k, j in enumerate(js[:4]):
        if ix.words[j].text.endswith(":"):
            return js[k + 1 :]
    if is_critical(value):
        for k, j in enumerate(js[:4]):
            t = ix.words[j].text
            if is_critical(t) or t.strip(".,").lower() in MONTHS:
                return js[k:]
        return []  # the row holds other labels, not a value: look below instead
    return js


def _run(ix: PageIndex, js: List[int]) -> Match:
    if js == list(range(js[0], js[0] + len(js))):
        return ix.match(js[0], js[-1] + 1, 0.0, "fuzzy")
    m = ix.match(js[0], js[0] + 1, 0.0, "fuzzy")
    from .text import union_bbox

    m.text = " ".join(ix.words[j].text for j in js)
    m.bbox = union_bbox(ix.words[j].bbox for j in js)
    return m


def _row_overlap(a, b) -> float:
    ov = min(a[3], b[3]) - max(a[1], b[1])
    h = min(a[3] - a[1], b[3] - b[1])
    return ov / h if h > 0 else 0.0


def _overlaps(a: Match, b: Match) -> bool:
    """Same page and the boxes overlap: the found value *is* the value at the label."""
    if a.page != b.page or a.bbox is None or b.bbox is None:
        return False
    x = min(a.bbox[2], b.bbox[2]) - max(a.bbox[0], b.bbox[0])
    y = min(a.bbox[3], b.bbox[3]) - max(a.bbox[1], b.bbox[1])
    return x > 0 and y > 0


def _near(label: Match, m: Match) -> bool:
    if label.page != m.page or label.bbox is None or m.bbox is None:
        return False
    lb, b = label.bbox, m.bbox
    h = max(1.0, lb[3] - lb[1])
    same_row = _row_overlap(lb, b) > 0.5 and b[0] >= lb[0]
    below = 0 <= b[1] - lb[3] < h * 2.5 and b[0] < lb[2] + h * 4
    return same_row or below


def _dist(label: Optional[Match], m: Match) -> float:
    if label is None or label.bbox is None or m.bbox is None:
        return 0.0
    if label.page != m.page:
        return 1e9
    lb, b = label.bbox, m.bbox
    return abs(b[1] - lb[1]) * 3 + abs(b[0] - lb[2])
