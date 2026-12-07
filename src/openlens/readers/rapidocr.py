from __future__ import annotations

from typing import List

from ..types import Page, Word
from .base import Reader


def available() -> bool:
    try:
        import rapidocr  # noqa: F401
    except ImportError:
        return False
    return True


class RapidOCRReader(Reader):
    """RapidOCR (PP-OCR models on ONNX Runtime): word boxes, many languages, no torch.

    ``pip install 'openlens[ocr]'``. Models ship inside the package, so it works offline.
    """

    name = "rapidocr"
    can_reread = True
    _engines: dict = {}  # shared per params: no need to build the same engine twice

    def __init__(self, params: dict = None):
        try:
            from rapidocr import RapidOCR  # noqa: F401
        except ImportError as e:  # pragma: no cover
            raise ImportError("RapidOCR support needs rapidocr: pip install 'openlens[ocr]'") from e
        self.params = {"Global.log_level": "error", **(params or {})}

    @property
    def engine(self):
        key = tuple(sorted((k, str(v)) for k, v in self.params.items()))
        if key not in RapidOCRReader._engines:
            from rapidocr import RapidOCR

            RapidOCRReader._engines[key] = RapidOCR(params=self.params)
        return RapidOCRReader._engines[key]

    def _run(self, image, **kw):
        import numpy as np

        return self.engine(np.asarray(image.convert("RGB")), **kw)

    def read(self, page: Page) -> List[Word]:
        res = self._run(page.image, return_word_box=True)
        words: List[Word] = []
        if not res.txts:
            return words
        for line_no, (line_text, line_conf, line_box) in enumerate(zip(res.txts, res.scores, res.boxes), 1):
            items = res.word_results[line_no - 1] if res.word_results and line_no - 1 < len(res.word_results) else None
            if items:
                for text, conf, box in items:
                    text = (text or "").strip()
                    if not text:
                        continue
                    xs = [pt[0] for pt in box]
                    ys = [pt[1] for pt in box]
                    words.append(_word(text, (min(xs), min(ys), max(xs), max(ys)), conf, page.index, line_no))
            else:
                words.extend(_split_line(line_text, line_box, float(line_conf), page.index, line_no))
        return words

    def read_region(self, page: Page, bbox) -> str:
        from PIL import Image, ImageOps

        x0, y0, x1, y1 = (int(round(v)) for v in bbox)
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(page.image.width, x1), min(page.image.height, y1)
        if x1 - x0 < 4 or y1 - y0 < 4:
            return ""
        crop = page.image.crop((x0, y0, x1, y1))
        scale = max(1.0, 48.0 / (y1 - y0))
        crop = crop.resize((int(crop.width * scale), int(crop.height * scale)), Image.LANCZOS)
        crop = ImageOps.expand(crop, border=12, fill="white")
        res = self._run(crop)
        return " ".join(res.txts or ())


def _word(text, bbox, conf, page, line) -> Word:
    return Word(text=text, bbox=tuple(float(v) for v in bbox), conf=float(conf), page=page, line=line, source="rapidocr")


def _split_line(text: str, box, conf: float, page: int, line: int) -> List[Word]:
    """Split a line box into word boxes by character count (approximate)."""
    xs = [pt[0] for pt in box]
    ys = [pt[1] for pt in box]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    parts = text.split()
    total = max(1, len(text))
    out, pos = [], 0
    for w in parts:
        i = text.index(w, pos)
        a = x0 + (x1 - x0) * i / total
        b = x0 + (x1 - x0) * (i + len(w)) / total
        out.append(_word(w, (a, y0, b, y1), conf, page, line))
        pos = i + len(w)
    return out
