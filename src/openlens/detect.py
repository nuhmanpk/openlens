"""Find objects by name, with boxes (open-vocabulary detection).

``pip install 'openlens[detect]'`` uses OWLv2 through ``transformers`` (Apache-2.0).
Any callable ``(image, labels, threshold) -> [(label, score, (x0, y0, x1, y1)), ...]``
can be passed as ``detector`` instead, for example a wrapper around your own model
or API.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .evidence import box

DEFAULT_MODEL = "google/owlv2-base-patch16-ensemble"

DetectorFn = Callable[[object, Sequence[str], float], List[Tuple[str, float, Tuple[float, float, float, float]]]]


@dataclass
class Detection:
    label: str
    score: float
    page: int
    """1-based page number."""
    bbox: Tuple[float, float, float, float]

    def to_dict(self) -> dict:
        return {"label": self.label, "score": round(self.score, 3), "page": self.page, "bbox": box(self.bbox)}


class HFDetector:
    """Zero-shot object detection with a Hugging Face model (OWLv2 by default)."""

    _loaded: Dict[str, object] = {}

    def __init__(self, model: str = DEFAULT_MODEL, device: Optional[str] = None):
        self.model = model
        self.device = device

    def _pipe(self):
        if self.model not in HFDetector._loaded:
            try:
                from transformers import pipeline
            except ImportError as e:  # pragma: no cover
                raise ImportError("object detection needs transformers: pip install 'openlens[detect]'") from e
            kw = {"device": self.device} if self.device else {}
            HFDetector._loaded[self.model] = pipeline("zero-shot-object-detection", model=self.model, **kw)
        return HFDetector._loaded[self.model]

    def __call__(self, image, labels: Sequence[str], threshold: float):
        out = []
        for r in self._pipe()(image, candidate_labels=list(labels), threshold=threshold):
            b = r["box"]
            out.append((r["label"], float(r["score"]), (b["xmin"], b["ymin"], b["xmax"], b["ymax"])))
        return out


_default: Optional[HFDetector] = None


def detect(doc, labels: Sequence[str], *, pages=None, threshold: float = 0.2, detector: Optional[DetectorFn] = None) -> List[Detection]:
    global _default
    if detector is None:
        if _default is None:
            _default = HFDetector()
        detector = _default
    out: List[Detection] = []
    for p in doc._select(pages):
        for label, score, bb in detector(p.image, labels, threshold):
            if score >= threshold:
                out.append(Detection(label, float(score), p.index + 1, tuple(float(v) for v in bb)))
    out.sort(key=lambda d: -d.score)
    return out
