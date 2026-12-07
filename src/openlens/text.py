"""Tokenization and normalization.

Model output is tokenized with character offsets kept, so every verdict can be
mapped back to the exact characters the model wrote. Markdown and HTML markup
is blanked out (replaced by spaces of equal length) before tokenizing, which
keeps offsets valid without comparing formatting against the page.
"""

from __future__ import annotations

import re
import unicodedata
from typing import List

from .types import Token, Word

# --- markup removal -------------------------------------------------------

_HTML_TAG = re.compile(r"<[^>\n]{1,200}>")
_HTML_ENTITY = re.compile(r"&(?:nbsp|amp|lt|gt|quot|#\d+);")
_MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK_TARGET = re.compile(r"(?<=\])\([^)\s]*\)")
_MD_TABLE_RULE = re.compile(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-*:?\s*\|?\s*$", re.M)
_MD_HRULE = re.compile(r"^\s*(?:[-*_]\s*){3,}$", re.M)
_MD_FENCE = re.compile(r"^\s*```.*$", re.M)
_MD_LINE_PREFIX = re.compile(r"^(\s*)(#{1,6}\s|>\s?|[-*+]\s)", re.M)
_LIST_NUMBER = re.compile(r"^\d{1,3}[.)]$")

# Characters stripped from the edges of tokens because they are markup, not text.
_EDGE_MARKUP = "*_`|#~[]"


def _blank(m: re.Match) -> str:
    return " " * (m.end() - m.start())


def strip_markup(text: str) -> str:
    """Replace markdown/HTML markup with spaces. Output has the same length as input."""
    out = text
    for pat in (_MD_IMAGE, _MD_LINK_TARGET, _HTML_TAG, _MD_TABLE_RULE, _MD_HRULE, _MD_FENCE):
        out = pat.sub(_blank, out)
    out = _HTML_ENTITY.sub(_blank, out)

    def _prefix(m: re.Match) -> str:
        return m.group(1) + " " * len(m.group(2))

    out = _MD_LINE_PREFIX.sub(_prefix, out)
    assert len(out) == len(text)
    return out


# --- tokenization ---------------------------------------------------------

_WORD = re.compile(r"\S+")


def tokenize_output(text: str, markup: bool = True) -> List[Token]:
    """Split model output into tokens, keeping offsets into ``text``.

    Hyphenated line breaks (``exam-\\nple``) are joined into a single token.
    """
    clean = strip_markup(text) if markup else text
    tokens: List[Token] = []
    for m in _WORD.finditer(clean):
        s, e = m.start(), m.end()
        while s < e and clean[s] in _EDGE_MARKUP:
            s += 1
        while e > s and clean[e - 1] in _EDGE_MARKUP:
            e -= 1
        if s == e:
            continue
        tok = Token(text[s:e], s, e)
        if _LIST_NUMBER.match(tok.text) and clean[: s].rstrip(" \t")[-1:] in ("", "\n"):
            tok.optional = True  # "1." at line start: list marker or printed section number
        tokens.append(tok)
    return _join_hyphenated_tokens(tokens, text)


def _join_hyphenated_tokens(tokens: List[Token], text: str) -> List[Token]:
    out: List[Token] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if (
            i + 1 < len(tokens)
            and t.text.endswith("-")
            and len(t.text) > 1
            and t.text[-2].isalpha()
            and "\n" in text[t.end : tokens[i + 1].start]
            and tokens[i + 1].text[:1].islower()
        ):
            n = tokens[i + 1]
            out.append(Token(t.text[:-1] + n.text, t.start, n.end))
            i += 2
            continue
        out.append(t)
        i += 1
    return out


def join_hyphenated_words(words: List[Word]) -> List[Word]:
    """Join page words split by a hyphen at the end of a line."""
    out: List[Word] = []
    i = 0
    while i < len(words):
        w = words[i]
        if (
            i + 1 < len(words)
            and w.text.endswith("-")
            and len(w.text) > 1
            and w.text[-2].isalpha()
            and (words[i + 1].line != w.line or words[i + 1].page != w.page)
            and words[i + 1].text[:1].islower()
        ):
            n = words[i + 1]
            out.append(
                Word(
                    text=w.text[:-1] + n.text,
                    bbox=_union(w.bbox, n.bbox) if w.page == n.page else w.bbox,
                    conf=min(w.conf, n.conf),
                    page=w.page,
                    line=w.line,
                    source=w.source,
                )
            )
            i += 2
            continue
        out.append(w)
        i += 1
    return out


def _union(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def union_bbox(boxes):
    out = None
    for b in boxes:
        out = _union(out, b)
    return out


# --- normalization --------------------------------------------------------

_TRANSLATE = str.maketrans(
    {
        "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
        "“": '"', "”": '"', "„": '"', "″": '"',
        "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
        " ": " ", "­": "",
    }
)

_PUNCT_EDGES = "\"'()[]{}<>.,;:!?¿¡"


def norm(s: str) -> str:
    """Loose form used to decide whether two tokens say the same thing.

    Folds unicode compatibility forms (ligatures, full-width), smart quotes and
    dashes, case, and punctuation at the token edges.
    """
    s = unicodedata.normalize("NFKC", s).translate(_TRANSLATE).casefold()
    s = s.strip(_PUNCT_EDGES)
    return s


def norm_strict(s: str) -> str:
    """Form used to decide CONFIRMED: only unicode compatibility and quote styles are folded."""
    return unicodedata.normalize("NFKC", s).translate(_TRANSLATE)


# --- critical tokens ------------------------------------------------------

_EMAIL = re.compile(r"^[\w.+-]+@[\w-]+\.[\w.-]+$")
_URL = re.compile(r"^(?:https?://|www\.)\S+$", re.I)
_DIGIT = re.compile(r"\d")


def is_critical(s: str) -> bool:
    """Numbers, dates, money, IDs, emails and URLs: tokens that must match exactly."""
    s = norm_strict(s).strip(_PUNCT_EDGES)
    if not s:
        return False
    return bool(_DIGIT.search(s) or _EMAIL.match(s) or _URL.match(s))


def critical_key(s: str) -> str:
    """The part of a critical token that must be identical: its alphanumerics, case-folded."""
    s = norm_strict(s).casefold()
    return "".join(ch for ch in s if ch.isalnum() or ch in "@")


# --- OCR confusions -------------------------------------------------------

_CONFUSABLE_MULTI = (("rn", "m"), ("ri", "n"), ("cl", "d"), ("vv", "w"), ("li", "h"))
_CONFUSABLE = str.maketrans({"0": "o", "1": "l", "i": "l", "|": "l", "!": "l", "5": "s", "8": "b", "6": "b", "2": "z"})


def alnum_key(s: str) -> str:
    """Letters and digits only, case-folded. Equal keys differ only in spacing/punctuation."""
    s = norm_strict(s).casefold()
    return "".join(ch for ch in s if ch.isalnum())


def confusable_key(s: str) -> str:
    """Fold characters OCR engines commonly confuse (0/O, 1/l/I, rn/m, ...)."""
    s = "".join(ch for ch in unicodedata.normalize("NFKD", alnum_key(s)) if not unicodedata.combining(ch))
    s = s.translate(_CONFUSABLE)
    for a, b in _CONFUSABLE_MULTI:
        s = s.replace(a.translate(_CONFUSABLE), b)
    return s


# --- OCR merges -------------------------------------------------------------

_GLUE = re.compile(r"(?<=[^\W\d_])([.\-'\u2019,;:]+)(?=[^\W\d_])")


def split_ocr_merges(words: List[Word]) -> List[Word]:
    """Split OCR words glued through punctuation ("should..Later.occured").

    Only OCR output is split (confidence below 1). Emails, URLs and anything
    with digits are left alone. Real hyphenated words split here are re-joined
    by the aligner's 1:2 merge rule, so splitting is safe in both directions.
    """
    out: List[Word] = []
    for w in _split_glued_values(words):
        t = w.text
        if w.conf >= 1.0 or "@" in t or "://" in t or t.lower().startswith("www.") or _DIGIT.search(t):
            out.append(w)
            continue
        parts, last = [], 0
        for m in _GLUE.finditer(t):
            parts.append(t[last : m.end(1)])  # keep the punctuation on the left part
            last = m.end(1)
        parts.append(t[last:])
        parts = [p for p in parts if p]
        if len(parts) == 1:
            out.append(w)
            continue
        total = sum(len(p) for p in parts)
        x = w.bbox[0] if w.bbox else 0.0
        width = (w.bbox[2] - w.bbox[0]) if w.bbox else 0.0
        for p in parts:
            bbox = None
            if w.bbox:
                pw = width * len(p) / total
                bbox = (x, w.bbox[1], x + pw, w.bbox[3])
                x += pw
            out.append(Word(text=p, bbox=bbox, conf=w.conf, page=w.page, line=w.line, source=w.source))
    return out


_LABEL_GLUE = re.compile(r"^([^\W\d_][^\s:]{0,30}:)(\S+)$")
_MONTH_GLUE = re.compile(r"^([A-Za-z]{3,9}\.?)(\d{1,2}(?:st|nd|rd|th)?,?(?:\d{4})?)$")
_DAY_YEAR_GLUE = re.compile(r"^(\d{1,2}(?:st|nd|rd|th)?,)(\d{4})$")


def _split_word(w: Word, parts: List[str]) -> List[Word]:
    total = sum(len(p) for p in parts) or 1
    x = w.bbox[0] if w.bbox else 0.0
    width = (w.bbox[2] - w.bbox[0]) if w.bbox else 0.0
    out = []
    for p in parts:
        bbox = None
        if w.bbox:
            pw = width * len(p) / total
            bbox = (x, w.bbox[1], x + pw, w.bbox[3])
            x += pw
        out.append(Word(text=p, bbox=bbox, conf=w.conf, page=w.page, line=w.line, source=w.source))
    return out


def _split_glued_values(words: List[Word]) -> List[Word]:
    """Split OCR words that glue a label to its value or a month to its day:
    ``Tax:$7,308.30`` -> ``Tax:`` ``$7,308.30``; ``September17,2023`` -> ``September`` ``17,`` ``2023``."""
    from .values import MONTHS

    out: List[Word] = []
    for w in words:
        t = w.text
        if w.conf >= 1.0 or "://" in t or "@" in t:
            out.append(w)
            continue
        parts = [t]
        m = _LABEL_GLUE.match(t)
        if m and not m.group(2).startswith("/"):
            parts = [m.group(1), m.group(2)]
        res = []
        for p in parts:
            m = _MONTH_GLUE.match(p)
            if m and m.group(1).rstrip(".").lower() in MONTHS:
                res.extend([m.group(1), m.group(2)])
            else:
                res.append(p)
        final = []
        for p in res:
            m = _DAY_YEAR_GLUE.match(p)
            final.extend([m.group(1), m.group(2)] if m else [p])
        out.extend(_split_word(w, final) if len(final) > 1 else [w])
    return out
