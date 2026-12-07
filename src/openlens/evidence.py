"""Evidence: lines with stable ids, matches, and the search that finds text on a page.

Every piece of evidence openlens returns has the same shape::

    {"page": 1, "line": "p1:l4", "bbox": [x0, y0, x1, y1], "text": "Total due: $3,750.00"}

``page`` is 1-based. ``bbox`` is in pixels of the page image (PDFs are rendered
at ``dpi``, 200 by default). ``line`` ids are stable for a given document and
reader, so an agent can cite them and openlens can resolve them later.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .text import alnum_key, critical_key, is_critical, norm, norm_strict, tokenize_output, union_bbox
from .types import BBox, Word


def box(b: Optional[BBox]) -> Optional[List[int]]:
    return [int(round(v)) for v in b] if b else None


def line_id(page: int, n: int) -> str:
    """``line_id(0, 3) -> "p1:l4"`` (page index and line ordinal are 0-based)."""
    return f"p{page + 1}:l{n + 1}"


def parse_line_id(s: str) -> Tuple[int, int]:
    """``"p1:l4" -> (0, 3)``."""
    try:
        p, ln = s.strip().lower().split(":")
        return int(p.lstrip("p")) - 1, int(ln.lstrip("l")) - 1
    except Exception as e:
        raise ValueError(f"bad line id {s!r}; expected like 'p1:l4'") from e


@dataclass
class Line:
    """A line of page text, in reading order."""

    id: str
    page: int
    """0-based page index."""
    text: str
    bbox: Optional[BBox]
    words: List[int]
    """Indices into the page's word list."""

    def to_dict(self) -> dict:
        return {"line": self.id, "text": self.text, "bbox": box(self.bbox)}


@dataclass
class Match:
    """A place on the page where some text was found."""

    text: str
    """What the page says there."""
    page: int
    """0-based page index."""
    bbox: Optional[BBox]
    line: str
    """Id of the line the match starts on."""
    score: float
    """Similarity to the query, in [0, 1]."""
    kind: str
    """``exact`` (same characters), ``normalized`` (same up to case, punctuation, spacing),
    ``equivalent`` (same number or date, written differently) or ``fuzzy``."""
    words: Tuple[int, int] = (0, 0)
    """Word range ``[start, end)`` on the page."""
    critical_mismatch: bool = False
    """The query and this text differ in a number, date, amount, ID, email or URL."""

    @property
    def exact(self) -> bool:
        return self.kind in ("exact", "normalized", "equivalent") and not self.critical_mismatch

    @property
    def center(self):
        """Centre of the box ``[x, y]`` in page pixels: a click target on screenshots."""
        if not self.bbox:
            return None
        return [int(round((self.bbox[0] + self.bbox[2]) / 2)), int(round((self.bbox[1] + self.bbox[3]) / 2))]

    def evidence(self) -> dict:
        return {"page": self.page + 1, "line": self.line, "bbox": box(self.bbox), "text": self.text}

    def to_dict(self) -> dict:
        d = self.evidence()
        d.update(score=round(self.score, 3), kind=self.kind)
        if self.bbox:
            d["center"] = self.center
        if self.critical_mismatch:
            d["critical_mismatch"] = True
        return d


class PageIndex:
    """Words, lines and a search index for one page."""

    def __init__(self, page: int, words: List[Word]):
        self.page = page
        self.words = words
        self.norms = [norm(w.text) for w in words]
        self.lines: List[Line] = []
        self.word_line: List[int] = []
        order: Dict[object, int] = {}
        for i, w in enumerate(words):
            key = w.line
            if key not in order:
                order[key] = len(self.lines)
                self.lines.append(Line(line_id(page, len(self.lines)), page, "", None, []))
            ln = self.lines[order[key]]
            ln.words.append(i)
            self.word_line.append(order[key])
        for ln in self.lines:
            ln.text = " ".join(words[i].text for i in ln.words)
            ln.bbox = union_bbox(words[i].bbox for i in ln.words)
        # one string of normalized words, with each word's start offset
        self.starts: List[int] = []
        parts, pos = [], 0
        for n in self.norms:
            self.starts.append(pos)
            parts.append(n)
            pos += len(n) + 1
        self.joined = " ".join(parts)

    def span_text(self, a: int, b: int) -> str:
        return " ".join(w.text for w in self.words[a:b])

    def span_bbox(self, a: int, b: int) -> Optional[BBox]:
        return union_bbox(w.bbox for w in self.words[a:b])

    def match(self, a: int, b: int, score: float, kind: str, critical_mismatch: bool = False) -> Match:
        return Match(
            text=self.span_text(a, b),
            page=self.page,
            bbox=self.span_bbox(a, b),
            line=self.lines[self.word_line[a]].id if self.words else "",
            score=score,
            kind=kind,
            words=(a, b),
            critical_mismatch=critical_mismatch,
        )


def _query_tokens(query: str) -> List[str]:
    return [t.text for t in tokenize_output(query, markup=True)]


def _kind(q_raw: str, w_raw: str) -> str:
    if norm_strict(q_raw) == norm_strict(w_raw):
        return "exact"
    if alnum_key(q_raw) == alnum_key(w_raw):
        return "normalized"
    return "fuzzy"


def _critical_mismatch(q_tokens: Sequence[str], window: str) -> bool:
    qc = [critical_key(t) for t in q_tokens if is_critical(t)]
    if not qc:
        return False
    wc = {critical_key(t) for t in window.split() if is_critical(t)}
    return any(k not in wc for k in qc)


def search(
    indexes: Sequence[PageIndex],
    query: str,
    *,
    k: int = 5,
    min_score: float = 0.6,
) -> List[Match]:
    """Find ``query`` on the pages: best matches first, non-overlapping.

    Matching is on word windows around the query's length, scored by normalized
    edit similarity, so it survives OCR noise, line breaks, case and punctuation.
    A window that differs from the query in a number, date or ID is returned with
    ``critical_mismatch=True``, never as an exact match.
    """
    from rapidfuzz import fuzz, process

    q_tokens = _query_tokens(query)
    q_norm = " ".join(n for n in (norm(t) for t in q_tokens) if n)
    if not q_norm:
        return []
    n = len(q_tokens)
    d = max(1, n // 10)
    sizes = sorted({max(1, n - d), n, n + d})
    q_raw = " ".join(q_tokens)

    found: List[Match] = []
    for ix in indexes:
        W = len(ix.words)
        if not W:
            continue
        choices, spans = [], []
        for size in sizes:
            for a in range(0, max(1, W - size + 1)):
                b = min(W, a + size)
                s0 = ix.starts[a]
                s1 = ix.starts[b - 1] + len(ix.norms[b - 1])
                choices.append(ix.joined[s0:s1])
                spans.append((a, b))
        hits = process.extract(q_norm, choices, scorer=fuzz.ratio, limit=max(k * 6, 20), score_cutoff=min_score * 100)
        taken: List[Tuple[int, int]] = []
        ranked = []
        for _, sc, ci in hits:
            a, b = spans[ci]
            raw = ix.span_text(a, b)
            kind = _kind(q_raw, raw)
            cm = _critical_mismatch(q_tokens, raw)
            # exact beats fuzzy at equal score; trim punctuation-only edge words
            ranked.append((sc / 100.0 + (0.01 if kind != "fuzzy" else 0.0) - (0.005 if b - a != n else 0.0), a, b, kind, cm))
        ranked.sort(key=lambda r: -r[0])
        for sc, a, b, kind, cm in ranked:
            if any(a < tb and ta < b for ta, tb in taken):
                continue
            taken.append((a, b))
            found.append(ix.match(a, b, max(min_score, min(1.0, round(sc, 4))), kind, cm))
    found.sort(key=lambda m: (-(m.exact), -m.score))
    return found[:k]


@dataclass
class Reading:
    """What :meth:`Doc.read` returns: page text with line ids."""

    pages: List[dict] = field(default_factory=list)
    truncated: bool = False

    @property
    def text(self) -> str:
        out = []
        for p in self.pages:
            out.append(f"# page {p['page']} ({p['source']}, {p['width']}x{p['height']}px)")
            out.extend(f"[{ln['line']}] {ln['text']}" for ln in p["lines"])
            out.append("")
        if self.truncated:
            out.append("[truncated: pass pages= or a larger max_chars]")
        return "\n".join(out).rstrip() + "\n"

    @property
    def plain(self) -> str:
        """The text without line ids, pages separated by blank lines."""
        return "\n\n".join("\n".join(ln["text"] for ln in p["lines"]) for p in self.pages)

    def to_dict(self) -> dict:
        return {"pages": self.pages, "truncated": self.truncated}

    def __str__(self) -> str:
        return self.text
