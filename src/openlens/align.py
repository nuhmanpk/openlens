"""Align model output against page evidence and label every token.

The alignment runs in three passes:

1. **Anchor.** A longest-matching-blocks diff over normalized tokens pins down
   everything the model copied faithfully, in reading order.
2. **Moves.** Runs of 3+ tokens the model placed in a different order (columns,
   sidebars, tables read row-vs-column) are found anywhere on the page.
3. **Gaps.** What is left between anchors is aligned with dynamic programming
   that allows 1:1 substitutions and 1:2 / 2:1 splits and merges
   ("can not" vs "cannot"). Each pair is then labelled.
"""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Dict, List, Optional, Sequence, Tuple

from rapidfuzz.distance import Levenshtein

from .text import alnum_key, confusable_key, critical_key, is_critical, norm, norm_strict, union_bbox
from .types import Label, Span, Token, Word

#: Minimum character similarity for two tokens to count as "the same word, changed".
REWRITE_THRESHOLD = 0.5
#: Minimum run length for an out-of-order block to count as moved rather than coincidental.
MOVE_MIN_RUN = 3
#: Look-alike characters (0/O, 1/l, rn/m) only excuse a difference when the reader
#: was this unsure about the word. Above it, the reader probably read it right.
CONFUSABLE_MAX_CONF = 0.93
#: Stricter bar for numbers, dates, IDs: only a very unsure reading excuses them.
CONFUSABLE_MAX_CONF_CRITICAL = 0.6
#: Gaps bigger than this many DP cells are split before aligning.
MAX_DP_CELLS = 40_000


def _sim(a: str, b: str) -> float:
    """Normalized Levenshtein similarity, with a floor for abbreviations ("Corp" ~ "Corporation")."""
    s = Levenshtein.normalized_similarity(a, b)
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    if len(short) >= 3 and long_.startswith(short) and s < 0.6:
        s = 0.6
    elif s < 0.6 and _shape(a) == _shape(b) and any(ch.isdigit() for ch in a):
        # Same format, different digits ("6" vs "8", "$1,250" vs "$7,250"): the same field, changed.
        s = 0.6
    return s


def _shape(s: str) -> str:
    return "".join("9" if ch.isdigit() else ("a" if ch.isalpha() else ch) for ch in s)


# A pairing: candidate indices <-> reference indices.
Pair = Tuple[Tuple[int, ...], Tuple[int, ...]]


def align(
    cand: Sequence[Token],
    ref: Sequence[Word],
    *,
    strict: bool = False,
    rewrite_threshold: float = REWRITE_THRESHOLD,
) -> List[Span]:
    """Label every candidate token against the reference words.

    Returns spans in candidate order, followed by ``OMITTED`` spans in page order.
    Tokens that are only punctuation are skipped.
    """
    ci = [i for i, t in enumerate(cand) if norm(t.text)]
    ri = [j for j, w in enumerate(ref) if norm(w.text)]
    cn = [norm(cand[i].text) for i in ci]
    rn = [norm(ref[j].text) for j in ri]

    pairs: List[Pair] = []
    c_used = [False] * len(ci)
    r_used = [False] * len(ri)

    # 1. anchors
    sm = SequenceMatcher(None, cn, rn, autojunk=False)
    gaps: List[Tuple[range, range]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                pairs.append(((i1 + k,), (j1 + k,)))
                c_used[i1 + k] = r_used[j1 + k] = True
        else:
            gaps.append((range(i1, i2), range(j1, j2)))

    # 2. moved blocks
    _find_moves(cn, rn, gaps, c_used, r_used, pairs)

    boxed = any(ref[j].bbox is not None for j in ri)
    anchors: Dict[int, int] = {}

    def _pair(p: Pair) -> None:
        pairs.append(p)
        for i in p[0]:
            c_used[i] = True
            anchors[i] = p[1][0]
        for j in p[1]:
            r_used[j] = True

    for cidx, ridx in pairs:
        for i in cidx:
            anchors[i] = ridx[0]

    # 3. layout: exact matches near where the neighbours sit on the page (tables, forms)
    if boxed:
        _spatial_pass(cn, rn, ref, ri, c_used, r_used, anchors, _pair, fuzzy=False, thr=rewrite_threshold)

    # 4. gaps
    for crange, rrange in gaps:
        a = [i for i in crange if not c_used[i]]
        b = [j for j in rrange if not r_used[j]]
        if not a or not b:
            continue
        for p in _align_gap(a, b, cn, rn, rewrite_threshold):
            if boxed and not _near_anchors(p, ref, ri, anchors, len(cn)):
                continue
            _pair(p)

    # 5. layout again: changed words on the same row as their neighbours
    if boxed:
        _spatial_pass(cn, rn, ref, ri, c_used, r_used, anchors, _pair, fuzzy=True, thr=rewrite_threshold)

    unsupported_ctx: Dict[int, List[int]] = {}
    for crange, rrange in gaps:
        left_b = [j for j in rrange if not r_used[j]]
        if left_b:
            for i in crange:
                if not c_used[i]:
                    unsupported_ctx[i] = left_b

    # --- build spans ---
    by_cand: Dict[int, Span] = {}
    for cidx, ridx in pairs:
        words = [ref[ri[j]] for j in ridx]
        toks = [cand[ci[i]] for i in cidx]
        for span in _label_pair(toks, words, strict, rewrite_threshold):
            by_cand[span.start] = span  # start offset is unique per token

    anchor_of = _nearest_anchor_lookup(pairs, len(ci))
    for i in range(len(ci)):
        if c_used[i]:
            continue
        t = cand[ci[i]]
        if t.optional:
            continue
        ctx = unsupported_ctx.get(i, [])
        if ctx:
            ev_words = [ref[ri[j]] for j in ctx]
            evidence = " ".join(w.text for w in ev_words)
            bbox = union_bbox(w.bbox for w in ev_words if w.page == ev_words[0].page)
            page = ev_words[0].page
            reason = "substituted"
        else:
            evidence, reason = None, "no_evidence"
            near = anchor_of(i)
            w = ref[ri[near]] if near is not None else None
            bbox = w.bbox if w is not None else None
            page = w.page if w is not None else None
        by_cand[t.start] = Span(
            label=Label.UNSUPPORTED,
            text=t.text,
            start=t.start,
            end=t.end,
            evidence=evidence,
            page=page,
            bbox=bbox,
            critical=is_critical(t.text),
            reason=reason,
        )

    spans = [by_cand[cand[i].start] for i in ci if cand[i].start in by_cand]
    spans.extend(_omitted_spans(ref, ri, r_used))
    return spans


# --------------------------------------------------------------------------


def _row_overlap(a, b) -> float:
    """Vertical overlap of two boxes relative to the shorter one."""
    ov = min(a[3], b[3]) - max(a[1], b[1])
    h = min(a[3] - a[1], b[3] - b[1])
    return ov / h if h > 0 else 0.0


def _layout_distance(anchor_box, box) -> float:
    """Small for words on the same row close by; large across rows. In line heights."""
    lh = max(anchor_box[3] - anchor_box[1], 1.0)
    if _row_overlap(anchor_box, box) > 0.5:
        dx = max(0.0, box[0] - anchor_box[2], anchor_box[0] - box[2])
        return dx / lh / 50.0  # same row: horizontal gaps barely matter
    dy = abs((box[1] + box[3]) - (anchor_box[1] + anchor_box[3])) / 2 / lh
    return 1.0 + dy


def _neighbour_boxes(i: int, n: int, anchors: Dict[int, int], ref, ri, reach: int = 4):
    """Boxes of the closest anchored candidate tokens before and after i."""
    out = []
    for step in (-1, 1):
        k = i + step
        while 0 <= k < n and abs(k - i) <= reach:
            if k in anchors:
                w = ref[ri[anchors[k]]]
                if w.bbox is not None:
                    out.append((w.page, w.bbox))
                break
            k += step
    return out


def _near_anchors(p: Pair, ref, ri, anchors, n: int, max_dist: float = 4.0) -> bool:
    """A DP pairing is kept only if its page word sits near the candidate's neighbours."""
    w = ref[ri[p[1][0]]]
    if w.bbox is None:
        return True
    nb = _neighbour_boxes(p[0][0], n, anchors, ref, ri)
    if not nb:
        return True
    return min((_layout_distance(b, w.bbox) if pg == w.page else 99.0) for pg, b in nb) <= max_dist


def _spatial_pass(cn, rn, ref, ri, c_used, r_used, anchors, pair, fuzzy: bool, thr: float) -> None:
    n = len(cn)
    by_text: Dict[str, List[int]] = {}
    if not fuzzy:
        for j, t in enumerate(rn):
            if not r_used[j]:
                by_text.setdefault(t, []).append(j)
    max_dist = 1.0 if fuzzy else 4.0
    for i in range(n):
        if c_used[i]:
            continue
        nb = _neighbour_boxes(i, n, anchors, ref, ri)
        if not nb:
            continue
        if fuzzy:
            pages = {pg for pg, _ in nb}
            cands = [j for j in range(len(rn)) if not r_used[j] and ref[ri[j]].page in pages
                     and ref[ri[j]].bbox is not None and _sim(cn[i], rn[j]) >= thr]
        else:
            cands = [j for j in by_text.get(cn[i], ()) if not r_used[j] and ref[ri[j]].bbox is not None]
        best, best_d = None, max_dist
        for j in cands:
            w = ref[ri[j]]
            d = min((_layout_distance(b, w.bbox) if pg == w.page else 99.0) for pg, b in nb)
            if fuzzy:
                d += (1.0 - _sim(cn[i], rn[j])) * 0.5
            if d <= best_d:
                best, best_d = j, d
        if best is not None:
            pair(((i,), (best,)))


def _find_moves(cn, rn, gaps, c_used, r_used, pairs) -> None:
    """Pair runs of MOVE_MIN_RUN+ tokens that appear on the page out of order."""
    n = MOVE_MIN_RUN
    index: Dict[Tuple[str, ...], List[int]] = {}
    for j in range(len(rn) - n + 1):
        if not any(r_used[j : j + n]):
            index.setdefault(tuple(rn[j : j + n]), []).append(j)
    if not index:
        return
    for crange, _ in gaps:
        i = crange.start
        while i <= crange.stop - n:
            if any(c_used[i : i + n]):
                i += 1
                continue
            best_j, best_len = None, 0
            for j in index.get(tuple(cn[i : i + n]), ()):
                if any(r_used[j : j + n]):
                    continue
                k = 0
                while (
                    i + k < crange.stop
                    and j + k < len(rn)
                    and not c_used[i + k]
                    and not r_used[j + k]
                    and cn[i + k] == rn[j + k]
                ):
                    k += 1
                if k > best_len:
                    best_j, best_len = j, k
            if best_j is None or best_len < n:
                i += 1
                continue
            for k in range(best_len):
                pairs.append(((i + k,), (best_j + k,)))
                c_used[i + k] = r_used[best_j + k] = True
            i += best_len


def _align_gap(a: List[int], b: List[int], cn, rn, thr: float) -> List[Pair]:
    """DP alignment of a gap. Allows 1:1, 1:2 and 2:1 pairings; skipping is free."""
    if len(a) * len(b) > MAX_DP_CELLS:
        # Split the larger side in half and align the halves proportionally.
        if len(a) >= len(b):
            h = len(a) // 2
            hb = round(len(b) * h / len(a))
        else:
            hb = len(b) // 2
            h = round(len(a) * hb / len(b))
        return _align_gap(a[:h], b[:hb], cn, rn, thr) + _align_gap(a[h:], b[hb:], cn, rn, thr)

    n, m = len(a), len(b)
    NEG = float("-inf")
    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    back: List[List[Optional[Tuple[int, int]]]] = [[None] * (m + 1) for _ in range(n + 1)]

    def gain(s: float) -> float:
        # Positive only above threshold, so weak pairs never beat skipping.
        return (s - thr) / (1 - thr) if s >= thr else NEG

    for x in range(n + 1):
        for y in range(m + 1):
            if x == 0 and y == 0:
                continue
            best, arg = NEG, None
            if x > 0 and score[x - 1][y] > best:
                best, arg = score[x - 1][y], (1, 0)
            if y > 0 and score[x][y - 1] > best:
                best, arg = score[x][y - 1], (0, 1)
            if x > 0 and y > 0:
                g = gain(_sim(cn[a[x - 1]], rn[b[y - 1]]))
                if score[x - 1][y - 1] + g > best:
                    best, arg = score[x - 1][y - 1] + g, (1, 1)
            if x > 0 and y > 1:
                g = gain(_sim(cn[a[x - 1]], rn[b[y - 2]] + rn[b[y - 1]]))
                if g != NEG and score[x - 1][y - 2] + g + 0.01 > best:
                    best, arg = score[x - 1][y - 2] + g + 0.01, (1, 2)
            if x > 1 and y > 0:
                g = gain(_sim(cn[a[x - 2]] + cn[a[x - 1]], rn[b[y - 1]]))
                if g != NEG and score[x - 2][y - 1] + g + 0.01 > best:
                    best, arg = score[x - 2][y - 1] + g + 0.01, (2, 1)
            score[x][y], back[x][y] = best, arg

    out: List[Pair] = []
    x, y = n, m
    while x > 0 or y > 0:
        dx, dy = back[x][y]
        if dx and dy:
            out.append((tuple(a[x - dx : x]), tuple(b[y - dy : y])))
        x, y = x - dx, y - dy
    out.reverse()
    return out


def _label_pair(toks: List[Token], words: List[Word], strict: bool, thr: float) -> List[Span]:
    c_raw = "".join(t.text for t in toks)
    r_raw = "".join(w.text for w in words)
    evidence = " ".join(w.text for w in words)
    c_n, r_n = norm(c_raw), norm(r_raw)
    sim = _sim(c_n, r_n)
    critical = is_critical(c_raw) or is_critical(r_raw)
    conf = min(w.conf for w in words)
    bbox = union_bbox(w.bbox for w in words if w.page == words[0].page)

    reason = ""
    both_numeric = c_raw.strip("$€£%.,:;()").replace(",", "").replace(".", "").isdigit() and \
        r_raw.strip("$€£%.,:;()").replace(",", "").replace(".", "").isdigit()
    if len(toks) == 1 and len(words) == 1 and norm_strict(c_raw) == norm_strict(r_raw):
        label = Label.CONFIRMED
    elif alnum_key(c_raw) == alnum_key(r_raw) and alnum_key(c_raw):
        label = Label.NORMALIZED
        reason = "spacing" if len(toks) != len(words) else ""
    elif (
        not both_numeric
        and conf < (CONFUSABLE_MAX_CONF_CRITICAL if critical else CONFUSABLE_MAX_CONF)
        and confusable_key(c_raw) == confusable_key(r_raw)
    ):
        # Looks the same to an OCR engine (ID vs 1D, rn vs m). Not evidence of a model error.
        label = Label.NORMALIZED
        reason = "ocr_confusable"
    elif critical:
        if critical_key(c_raw) == critical_key(r_raw):
            label = Label.NORMALIZED
        else:
            label = Label.UNSUPPORTED if strict else Label.REWRITTEN
            reason = "critical_mismatch"
    elif c_n == r_n:
        label = Label.NORMALIZED
        if len(toks) != len(words):
            reason = "spacing"
    elif sim >= thr:
        label = Label.REWRITTEN
        if conf < 0.5:
            reason = "low_reader_confidence"
    else:  # pragma: no cover - DP never pairs below threshold
        label = Label.UNSUPPORTED

    return [
        Span(
            label=label,
            text=t.text,
            start=t.start,
            end=t.end,
            evidence=evidence,
            page=words[0].page,
            bbox=bbox,
            similarity=sim,
            critical=critical,
            reader_conf=conf,
            reason=reason,
        )
        for t in toks
    ]


def _nearest_anchor_lookup(pairs: List[Pair], n_cand: int):
    """Return f(i) -> reference index of the closest paired candidate before (or after) i."""
    anchor: List[Optional[int]] = [None] * n_cand
    for cidx, ridx in pairs:
        for i in cidx:
            anchor[i] = ridx[0]
    # Linear pre-pass: closest anchored index to the left and to the right of each i.
    left: List[Optional[int]] = [None] * n_cand
    right: List[Optional[int]] = [None] * n_cand
    last = None
    for i in range(n_cand):
        if anchor[i] is not None:
            last = i
        left[i] = last
    last = None
    for i in range(n_cand - 1, -1, -1):
        if anchor[i] is not None:
            last = i
        right[i] = last

    def f(i: int) -> Optional[int]:
        lo, hi = left[i], right[i]
        if lo is None and hi is None:
            return None
        if hi is None or (lo is not None and i - lo <= hi - i):
            return anchor[lo]
        return anchor[hi]

    return f


def _omitted_spans(ref: Sequence[Word], ri: List[int], r_used: List[bool]) -> List[Span]:
    spans: List[Span] = []
    run: List[Word] = []

    def flush():
        if run:
            spans.append(
                Span(
                    label=Label.OMITTED,
                    text=" ".join(w.text for w in run),
                    evidence=" ".join(w.text for w in run),
                    page=run[0].page,
                    bbox=union_bbox(w.bbox for w in run),
                    critical=any(is_critical(w.text) for w in run),
                    reader_conf=min(w.conf for w in run),
                )
            )
            run.clear()

    prev_line = None
    for j, used in enumerate(r_used):
        w = ref[ri[j]]
        if used:
            flush()
            prev_line = None
            continue
        line = (w.page, w.line)
        if run and line != prev_line:
            flush()
        run.append(w)
        prev_line = line
    flush()
    return spans
