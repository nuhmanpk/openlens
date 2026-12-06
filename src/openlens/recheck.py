"""Targeted re-read: give disputed tokens a second, closer look.

Page-wide OCR misses things a closer look finds: single digits in table cells,
faint or small print. For every token the reader could not find, openlens
crops the spot where it should be (between its matched neighbours on the same
row), upscales it and reads it again. Only disputed tokens are re-read, so the
cost stays small.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from .text import alnum_key, confusable_key
from .types import FAITHFUL, Label, Page, Span

#: Most re-reads per page (keeps worst-case cost bounded on garbage input).
MAX_PER_PAGE = 60


def _row_overlap(a, b) -> float:
    ov = min(a[3], b[3]) - max(a[1], b[1])
    h = min(a[3] - a[1], b[3] - b[1])
    return ov / h if h > 0 else 0.0


def _region(prev: Optional[Span], nxt: Optional[Span], page: Page):
    """Where a token between two matched neighbours should be on the page."""
    pb = prev.bbox if prev is not None else None
    nb = nxt.bbox if nxt is not None else None
    if pb and nb and _row_overlap(pb, nb) > 0.5 and nb[0] > pb[2]:
        h = max(pb[3] - pb[1], nb[3] - nb[1])
        return (pb[2], min(pb[1], nb[1]) - h * 0.3, nb[0], max(pb[3], nb[3]) + h * 0.3)
    ref = pb or nb
    if ref is None:
        return None
    h = ref[3] - ref[1]
    if pb:  # to the right of the previous word, rest of the row
        return (pb[2], pb[1] - h * 0.3, min(page.width, pb[2] + h * 25), pb[3] + h * 0.3)
    return (max(0, nb[0] - h * 25), nb[1] - h * 0.3, nb[0], nb[3] + h * 0.3)


def recheck(spans: List[Span], pages: List[Page], reader) -> int:
    """Re-read regions for unsupported tokens; mark those found. Returns how many were rescued."""
    if not getattr(reader, "can_reread", False):
        return 0
    by_page: Dict[int, Page] = {p.index: p for p in pages if p.image is not None}
    out = [s for s in spans if s.label is not Label.OMITTED]
    budget: Dict[int, int] = {}
    cache: Dict[tuple, str] = {}
    rescued = 0
    for k, s in enumerate(out):
        if s.label is not Label.UNSUPPORTED or s.page not in by_page:
            continue
        if getattr(by_page[s.page], "text_words", None) and getattr(reader, "name", "") == "auto":
            continue  # page was read from its text layer: exact, nothing to re-read
        if budget.get(s.page, 0) >= MAX_PER_PAGE:
            continue
        prev = next((x for x in reversed(out[:k]) if x.label in FAITHFUL and x.bbox and x.page == s.page), None)
        nxt = next((x for x in out[k + 1 :] if x.label in FAITHFUL and x.bbox and x.page == s.page), None)
        page = by_page[s.page]
        region = _region(prev, nxt, page)
        if region is None:
            continue
        key = (s.page,) + tuple(round(v) for v in region)
        if key not in cache:
            budget[s.page] = budget.get(s.page, 0) + 1
            try:
                cache[key] = reader.read_region(page, region)
            except Exception:  # pragma: no cover - a failed re-read is not fatal
                cache[key] = ""
        found = cache[key]
        if not found:
            continue
        keys = {alnum_key(w) for w in found.split()} | {alnum_key(found)}
        ckeys = {confusable_key(w) for w in found.split()}
        if alnum_key(s.text) in keys or (not s.critical and confusable_key(s.text) in ckeys):
            s.label = Label.CONFIRMED if alnum_key(s.text) in keys else Label.NORMALIZED
            s.reason = "recheck"
            s.evidence = found
            s.bbox = region
            rescued += 1
    return rescued
