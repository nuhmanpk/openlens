from __future__ import annotations

from typing import List

from ..types import Page, Word
from .base import Reader


class TesseractReader(Reader):
    """Tesseract OCR with word boxes and confidences."""

    name = "tesseract"

    def __init__(self, lang: str = "eng", psm: int = 3, config: str = ""):
        try:
            import pytesseract  # noqa: F401
        except ImportError as e:  # pragma: no cover
            raise ImportError("Tesseract support needs pytesseract: pip install 'openlens[tesseract]'") from e
        self.lang = lang
        self.config = f"--psm {psm} {config}".strip()

    can_reread = True

    def read_region(self, page: Page, bbox) -> str:
        """OCR a crop as a single text line, upscaled. Catches small digits and faint text."""
        import pytesseract
        from PIL import Image, ImageFilter, ImageOps

        x0, y0, x1, y1 = (int(round(v)) for v in bbox)
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(page.image.width, x1), min(page.image.height, y1)
        if x1 - x0 < 4 or y1 - y0 < 4:
            return ""
        crop = page.image.crop((x0, y0, x1, y1)).convert("L")
        crop = ImageOps.autocontrast(crop.filter(ImageFilter.MedianFilter(3)))
        # Trim to the ink so isolated short tokens (a lone digit in a table cell) fill the crop.
        ink = crop.point(lambda v: 255 if v < 140 else 0).getbbox()
        if ink is None:
            return ""
        h = y1 - y0
        crop = crop.crop((max(0, ink[0] - h // 2), 0, min(crop.width, ink[2] + h // 2), crop.height))
        scale = max(1.0, 64.0 / h)
        crop = crop.resize((int(crop.width * scale), int(crop.height * scale)), Image.LANCZOS)
        crop = ImageOps.expand(crop, border=16, fill=255)
        for psm in (7, 8, 10):  # line, word, single character
            text = pytesseract.image_to_string(crop, lang=self.lang, config=f"--psm {psm}").strip()
            if text:
                return text
        return ""

    def read(self, page: Page) -> List[Word]:
        import pytesseract

        d = pytesseract.image_to_data(
            page.image, lang=self.lang, config=self.config, output_type=pytesseract.Output.DICT
        )
        words: List[Word] = []
        for i, text in enumerate(d["text"]):
            text = (text or "").strip()
            conf = float(d["conf"][i])
            if not text or conf < 0:
                continue
            x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
            words.append(
                Word(
                    text=text,
                    bbox=(x, y, x + w, y + h),
                    conf=max(0.0, min(1.0, conf / 100.0)),
                    page=page.index,
                    line=d["block_num"][i] * 1_000_000 + d["par_num"][i] * 1_000 + d["line_num"][i],
                    source=self.name,
                )
            )
        return words
