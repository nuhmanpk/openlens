from __future__ import annotations

from typing import List

from ..types import Page, Word
from .base import Reader


class DoctrReader(Reader):
    """docTR OCR: strong word-level detection and recognition, with boxes.

    ``pip install 'openlens[doctr]'``. Weights are downloaded on first use.
    """

    name = "doctr"

    def __init__(self, det_arch: str = "fast_base", reco_arch: str = "parseq"):
        try:
            from doctr.models import ocr_predictor
        except ImportError as e:  # pragma: no cover
            raise ImportError("docTR support needs python-doctr: pip install 'openlens[doctr]'") from e
        self.model = ocr_predictor(det_arch=det_arch, reco_arch=reco_arch, pretrained=True)

    def read(self, page: Page) -> List[Word]:
        import numpy as np

        result = self.model([np.asarray(page.image)])
        W, H = page.image.size
        words: List[Word] = []
        line_id = 0
        for block in result.pages[0].blocks:
            for line in block.lines:
                line_id += 1
                for w in line.words:
                    (x0, y0), (x1, y1) = w.geometry
                    words.append(
                        Word(
                            text=w.value,
                            bbox=(x0 * W, y0 * H, x1 * W, y1 * H),
                            conf=float(w.confidence),
                            page=page.index,
                            line=line_id,
                            source=self.name,
                        )
                    )
        return words
