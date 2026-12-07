"""Ground quotes and free-text answers in the page.

:func:`check_quotes` checks that each quote is on the page word for word.

:func:`ground` takes an agent's answer in plain prose, pulls out the claims that
can be checked mechanically (quoted text, numbers, amounts, dates, IDs, emails,
URLs) and looks for each on the page. A claim with no support is either made up
or derived (a sum, a converted unit): either way, the agent should know.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

from .align import align
from .evidence import Match, PageIndex, box, search
from .text import alnum_key, is_critical, norm, tokenize_output
from .types import Label
from .values import MONTHS, kind as value_kind


# --- quotes ---------------------------------------------------------------------


@dataclass
class QuoteResult:
    quote: str
    status: str
    """``verbatim`` (on the page, up to case/punctuation/spacing), ``close`` (on the page
    with some words changed: see ``diff``) or ``absent``."""
    score: float = 0.0
    page_text: Optional[str] = None
    page: Optional[int] = None
    line: Optional[str] = None
    bbox: Optional[Tuple[float, float, float, float]] = None
    diff: List[Dict[str, str]] = field(default_factory=list)
    """For ``close``: ``[{"quote": "1,520", "page": "1,250"}, ...]``."""

    @property
    def ok(self) -> bool:
        return self.status == "verbatim"

    def to_dict(self) -> dict:
        d: Dict[str, Any] = {"quote": self.quote, "status": self.status, "score": round(self.score, 3)}
        if self.page is not None:
            d.update(page=self.page, line=self.line, bbox=box(self.bbox), page_text=self.page_text)
        if self.diff:
            d["diff"] = self.diff
        return d


@dataclass
class QuotesReport:
    quotes: List[QuoteResult] = field(default_factory=list)

    @property
    def counts(self) -> Dict[str, int]:
        c = {"verbatim": 0, "close": 0, "absent": 0}
        for q in self.quotes:
            c[q.status] += 1
        return c

    @property
    def verdict(self) -> str:
        return "pass" if all(q.ok for q in self.quotes) else "fix"

    def passed(self) -> bool:
        return self.verdict == "pass"

    def __iter__(self) -> Iterator[QuoteResult]:
        return iter(self.quotes)

    def __len__(self) -> int:
        return len(self.quotes)

    def __getitem__(self, i: int) -> QuoteResult:
        return self.quotes[i]

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, "counts": self.counts, "quotes": [q.to_dict() for q in self.quotes]}

    def to_agent(self) -> dict:
        return {"verdict": self.verdict, "counts": self.counts, "issues": [q.to_dict() for q in self.quotes if not q.ok]}

    def summary(self) -> str:
        c = self.counts
        lines = [f"{self.verdict}   verbatim {c['verbatim']}  close {c['close']}  absent {c['absent']}"]
        for q in self.quotes:
            where = f" [{q.line}]" if q.line else ""
            lines.append(f"  {q.status:<9} {_short(q.quote)!r}{where}")
            for d in q.diff:
                lines.append(f"            quote {d.get('quote', '')!r} / page {d.get('page', '')!r}")
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.summary()


def _short(s: str, n: int = 70) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


def check_quotes(doc, quotes: Sequence[str], *, pages=None) -> QuotesReport:
    indexes = [doc.index(p) for p in doc._select(pages)]
    return QuotesReport([check_quote(indexes, q) for q in quotes])


def check_quote(indexes: List[PageIndex], quote: str) -> QuoteResult:
    hits = search(indexes, quote, k=1, min_score=0.5)
    if not hits:
        return QuoteResult(quote=quote, status="absent")
    m = hits[0]
    if alnum_key(quote) == alnum_key(m.text):
        status, diff = "verbatim", []
    else:
        diff = _diff(quote, indexes, m)
        if not diff:
            status = "verbatim"
        elif m.score >= 0.8 or (m.score >= 0.6 and len(diff) <= max(1, len(quote.split()) // 4)):
            status = "close"
        else:
            return QuoteResult(quote=quote, status="absent", score=m.score, page_text=m.text, page=m.page + 1, line=m.line, bbox=m.bbox)
    return QuoteResult(
        quote=quote, status=status, score=m.score, page_text=m.text, page=m.page + 1, line=m.line, bbox=m.bbox, diff=diff
    )


def _diff(quote: str, indexes: List[PageIndex], m: Match) -> List[Dict[str, str]]:
    ix = next(i for i in indexes if i.page == m.page)
    a, b = m.words
    spans = align(tokenize_output(quote), ix.words[a:b])
    out: List[Dict[str, str]] = []
    for s in spans:
        if s.label is Label.REWRITTEN:
            out.append({"quote": s.text, "page": s.evidence or ""})
        elif s.label is Label.UNSUPPORTED:
            out.append({"quote": s.text, "page": ""})
        elif s.label is Label.OMITTED:
            out.append({"quote": "", "page": s.text})
    return _merge(out)


def _merge(diff: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Join neighbouring one-sided edits ("Thank" + "you" -> "Thank you")."""
    out: List[Dict[str, str]] = []
    for d in diff:
        if out and not d["page"] and not out[-1]["page"]:
            out[-1]["quote"] += " " + d["quote"]
        elif out and not d["quote"] and not out[-1]["quote"]:
            out[-1]["page"] += " " + d["page"]
        else:
            out.append(dict(d))
    return out


# --- free-text answers -------------------------------------------------------------

_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
_DATE_RE = re.compile(
    r"\b(?:\d{4}-\d{1,2}-\d{1,2}"
    r"|\d{1,2}(?:st|nd|rd|th)?\s+(?:" + _MONTH + r")\.?,?\s+\d{4}"
    r"|(?:" + _MONTH + r")\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4})\b",
    re.I,
)
_QUOTE_RE = re.compile(r"[\"“”]([^\"“”\n]{3,400})[\"“”]")


@dataclass
class Claim:
    text: str
    kind: str
    """``quote``, ``date``, ``number``, ``id``, ``email`` or ``url``."""
    start: int
    end: int
    """Character offsets into the answer."""
    status: str = "unsupported"
    """``supported`` or ``unsupported``."""
    evidence: Optional[Match] = None
    nearest: Optional[Match] = None
    """For an unsupported claim: the most similar thing on the page, if any."""

    @property
    def ok(self) -> bool:
        return self.status == "supported"

    def to_dict(self) -> dict:
        d: Dict[str, Any] = {"claim": self.text, "kind": self.kind, "status": self.status, "start": self.start, "end": self.end}
        if self.evidence is not None:
            d["evidence"] = self.evidence.evidence()
        if self.nearest is not None:
            d["nearest"] = self.nearest.evidence()
        return d


@dataclass
class GroundReport:
    answer: str
    claims: List[Claim] = field(default_factory=list)

    @property
    def counts(self) -> Dict[str, int]:
        sup = sum(c.ok for c in self.claims)
        return {"supported": sup, "unsupported": len(self.claims) - sup}

    @property
    def score(self) -> float:
        return 1.0 if not self.claims else self.counts["supported"] / len(self.claims)

    @property
    def unsupported(self) -> List[Claim]:
        return [c for c in self.claims if not c.ok]

    @property
    def verdict(self) -> str:
        return "pass" if not self.unsupported else "fix"

    def passed(self) -> bool:
        return self.verdict == "pass"

    def cited(self) -> str:
        """The answer with a ``[p1:l4]`` citation after each supported claim."""
        out, pos = [], 0
        for c in sorted(self.claims, key=lambda c: c.end):
            if not c.ok or c.evidence is None or c.end < pos:
                continue
            end = c.end
            if c.kind == "quote" and end < len(self.answer) and self.answer[end] in "\"”":
                end += 1
            out.append(self.answer[pos:end])
            out.append(f" [{c.evidence.line}]")
            pos = end
        out.append(self.answer[pos:])
        return "".join(out)

    def feedback(self) -> str:
        """One short note an agent can act on, or ``""`` if everything checks out."""
        if not self.unsupported:
            return ""
        parts = []
        for c in self.unsupported:
            if c.nearest is not None:
                parts.append(f"{c.text!r} is not on the page (closest: {c.nearest.text!r} at {c.nearest.line})")
            else:
                parts.append(f"{c.text!r} is not on the page")
        return "Unsupported: " + "; ".join(parts) + ". Fix these or say they are derived."

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "score": round(self.score, 4),
            "counts": self.counts,
            "claims": [c.to_dict() for c in self.claims],
            "cited": self.cited(),
        }

    def to_agent(self) -> dict:
        d = {"verdict": self.verdict, "counts": self.counts, "issues": [c.to_dict() for c in self.unsupported]}
        if self.unsupported:
            d["feedback"] = self.feedback()
        return d

    def summary(self) -> str:
        c = self.counts
        lines = [f"{self.verdict}   supported {c['supported']}  unsupported {c['unsupported']}"]
        for cl in self.claims:
            if cl.ok:
                lines.append(f"  ok           {cl.text!r} [{cl.evidence.line if cl.evidence else '?'}]")
            else:
                near = f" (closest: {cl.nearest.text!r} [{cl.nearest.line}])" if cl.nearest else ""
                lines.append(f"  UNSUPPORTED  {cl.text!r}{near}")
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.summary()


def extract_claims(answer: str) -> List[Claim]:
    """Checkable claims in ``answer``: quoted text, dates, and critical tokens."""
    claims: List[Claim] = []
    taken: List[Tuple[int, int]] = []

    def free(a: int, b: int) -> bool:
        return not any(a < y and x < b for x, y in taken)

    for m in _QUOTE_RE.finditer(answer):
        q = m.group(1).strip()
        if len(q.split()) >= 2 or is_critical(q):
            claims.append(Claim(q, "quote", m.start(1), m.end(1)))
            taken.append((m.start(), m.end()))
    for m in _DATE_RE.finditer(answer):
        if free(m.start(), m.end()):
            claims.append(Claim(m.group(0), "date", m.start(), m.end()))
            taken.append((m.start(), m.end()))
    for t in tokenize_output(answer):
        if t.optional or not free(t.start, t.end):
            continue
        s, e = t.start, t.end
        txt = answer[s:e]
        # trailing sentence punctuation is not part of the value
        while txt and txt[-1] in ".,;:!?)]}\"'”’" and not (txt[-1] == "." and re.search(r"\d\.\d+$", txt)):
            txt, e = txt[:-1], e - 1
        while txt and txt[0] in "([{\"'“‘":
            txt, s = txt[1:], s + 1
        if not txt or not is_critical(txt):
            continue
        k = value_kind(txt)
        claims.append(Claim(txt, k if k != "text" else "id", s, e))
        taken.append((s, e))
    claims.sort(key=lambda c: c.start)
    return claims


def ground(doc, answer: str, *, pages=None) -> GroundReport:
    from .fields import _equivalents

    indexes = [doc.index(p) for p in doc._select(pages)]
    report = GroundReport(answer=answer, claims=extract_claims(answer))
    for c in report.claims:
        if c.kind == "quote":
            q = check_quote(indexes, c.text)
            if q.ok:
                c.status = "supported"
                c.evidence = _match_from(q)
            elif q.page is not None:
                c.nearest = _match_from(q)
            continue
        hits = search(indexes, c.text, k=5, min_score=0.5)
        exact = [m for m in hits if m.exact]
        if not exact and c.kind in ("date", "number"):
            exact = _equivalents(indexes, c.text)
        if exact:
            c.status, c.evidence = "supported", exact[0]
        elif hits:
            same = [m for m in hits if value_kind(m.text.strip(".,:;")) == c.kind] or hits
            if same[0].score >= 0.6:
                c.nearest = same[0]
    return report


def _match_from(q: QuoteResult) -> Match:
    return Match(text=q.page_text or "", page=(q.page or 1) - 1, bbox=q.bbox, line=q.line or "", score=q.score, kind="normalized")
