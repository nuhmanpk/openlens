"""Core data types shared across openlens."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Tuple

BBox = Tuple[float, float, float, float]  # x0, y0, x1, y1 in page pixels


class Label(str, Enum):
    """Verdict for a span of model output (or of the page, for ``OMITTED``)."""

    CONFIRMED = "confirmed"
    """Matches the page exactly."""

    NORMALIZED = "normalized"
    """Matches the page up to case, punctuation, whitespace or unicode form."""

    REWRITTEN = "rewritten"
    """The page has something here, but the model wrote different text."""

    UNSUPPORTED = "unsupported"
    """No evidence on the page. Likely invented."""

    OMITTED = "omitted"
    """On the page, missing from the model output."""

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return self.value


#: Labels counted as faithful.
FAITHFUL = frozenset({Label.CONFIRMED, Label.NORMALIZED})


@dataclass
class Word:
    """A word read from the page by a deterministic reader (text layer or OCR)."""

    text: str
    bbox: Optional[BBox] = None
    conf: float = 1.0
    """Reader confidence in [0, 1]. PDF text layers are 1.0."""
    page: int = 0
    line: int = 0
    """Line id, unique within a page. Used to join words hyphenated across lines."""
    source: str = ""


@dataclass
class Token:
    """A word of the model output, with character offsets into the original text."""

    text: str
    start: int
    end: int
    optional: bool = False
    """Markup that may or may not be printed on the page (list numbers). Ignored if unmatched."""


@dataclass
class Span:
    """One verdict: a model token (or a run of page words, for ``OMITTED``)."""

    label: Label
    text: str
    """The model's text. For ``OMITTED``, the page text that was dropped."""
    start: Optional[int] = None
    end: Optional[int] = None
    """Character offsets into the model output. ``None`` for ``OMITTED``."""
    evidence: Optional[str] = None
    """The page text this span was compared against."""
    page: Optional[int] = None
    bbox: Optional[BBox] = None
    similarity: float = 0.0
    """Character similarity between model text and evidence, in [0, 1]."""
    critical: bool = False
    """Number, date, amount, ID, email or URL. These must match exactly."""
    reader_conf: float = 1.0
    """Confidence of the reader that produced the evidence."""
    support: Optional[float] = None
    """Fraction of witness models that agree with this token, if witnesses were used."""
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "label": self.label.value,
            "text": self.text,
            "start": self.start,
            "end": self.end,
            "evidence": self.evidence,
            "page": self.page,
            "bbox": list(self.bbox) if self.bbox else None,
            "similarity": round(self.similarity, 4),
            "critical": self.critical,
            "reader_conf": round(self.reader_conf, 4),
            "support": None if self.support is None else round(self.support, 4),
            "reason": self.reason,
        }


@dataclass
class Page:
    """A page of the source document."""

    index: int
    words: list = field(default_factory=list)
    image: object = None  # PIL.Image.Image, optional
    width: float = 0.0
    height: float = 0.0
    source: str = ""
