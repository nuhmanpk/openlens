"""Verification report: scores, JSON, image overlays and a self-contained HTML view."""

from __future__ import annotations

import base64
import html
import io
import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Union

from .types import FAITHFUL, Label, Page, Span

#: Penalty per token. REWRITTEN is scaled by the reader's confidence (see ``_penalty``).
PENALTY = {
    Label.CONFIRMED: 0.0,
    Label.NORMALIZED: 0.0,
    Label.REWRITTEN: 1.0,
    Label.UNSUPPORTED: 1.0,
}

COLORS = {
    Label.CONFIRMED: "#16A34A",
    Label.NORMALIZED: "#65A30D",
    Label.REWRITTEN: "#F59E0B",
    Label.UNSUPPORTED: "#E11D48",
    Label.OMITTED: "#6366F1",
}


def _penalty(s: Span) -> float:
    if s.label is Label.REWRITTEN and not s.critical:
        # A rewrite against a shaky OCR reading is weaker evidence of a model error.
        return 0.25 + 0.75 * s.reader_conf
    return PENALTY.get(s.label, 0.0)


@dataclass
class Report:
    text: str
    spans: List[Span]
    pages: List[Page] = field(default_factory=list, repr=False)
    reader: str = ""
    witnesses: List[str] = field(default_factory=list)
    timings: Dict[str, float] = field(default_factory=dict)

    # --- numbers ----------------------------------------------------------

    @property
    def output_spans(self) -> List[Span]:
        return [s for s in self.spans if s.label is not Label.OMITTED]

    @property
    def counts(self) -> Dict[str, int]:
        c = Counter(s.label.value for s in self.output_spans)
        c["omitted"] = sum(len(s.text.split()) for s in self.spans if s.label is Label.OMITTED)
        return {lab.value: c.get(lab.value, 0) for lab in Label}

    @property
    def score(self) -> float:
        """Faithfulness in [0, 1]: how much of the model output the page supports."""
        out = self.output_spans
        if not out:
            return 1.0
        return max(0.0, 1.0 - sum(_penalty(s) for s in out) / len(out))

    @property
    def coverage(self) -> float:
        """Share of page words that made it into the model output."""
        c = self.counts
        matched = c["confirmed"] + c["normalized"] + c["rewritten"]
        total = matched + c["omitted"]
        return 1.0 if total == 0 else matched / total

    @property
    def issues(self) -> List[Span]:
        """Everything that is not faithful, most serious first: changed or invented critical
        tokens, then other changed or invented words, then dropped page text."""
        order = {Label.UNSUPPORTED: 0, Label.REWRITTEN: 1, Label.OMITTED: 2}
        bad = [s for s in self.spans if s.label not in FAITHFUL]
        return sorted(bad, key=lambda s: (s.label is Label.OMITTED, not s.critical, order.get(s.label, 9)))

    @property
    def unsupported(self) -> List[Span]:
        return [s for s in self.spans if s.label is Label.UNSUPPORTED]

    @property
    def rewritten(self) -> List[Span]:
        return [s for s in self.spans if s.label is Label.REWRITTEN]

    @property
    def omitted(self) -> List[Span]:
        return [s for s in self.spans if s.label is Label.OMITTED]

    def page_scores(self) -> Dict[int, float]:
        by: Dict[int, List[Span]] = {}
        for s in self.output_spans:
            by.setdefault(s.page if s.page is not None else -1, []).append(s)
        return {p: 1.0 - sum(_penalty(s) for s in v) / len(v) for p, v in sorted(by.items())}

    def passed(self, min_score: float = 0.95, allow_critical: bool = False) -> bool:
        """True if faithfulness >= ``min_score`` and (unless ``allow_critical``) no number,
        date, amount, ID, email or URL was changed, invented or dropped."""
        if not allow_critical and any(s.critical and s.label not in FAITHFUL for s in self.spans):
            return False
        return self.score >= min_score

    # --- serialization ----------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "score": round(self.score, 4),
            "coverage": round(self.coverage, 4),
            "counts": self.counts,
            "verdict": self.verdict(),
            "page_scores": {str(k + 1): round(v, 4) for k, v in self.page_scores().items() if k >= 0},
            "reader": self.reader,
            "witnesses": self.witnesses,
            "timings_ms": {k: round(v * 1000, 2) for k, v in self.timings.items()},
            "spans": [s.to_dict() for s in self.spans],
            "text": self.text,
        }

    # --- for agents ----------------------------------------------------------

    def verdict(self, min_score: float = 0.95) -> str:
        """``pass`` (faithful enough, nothing critical changed), ``fix`` (usable after the
        fixes in :meth:`fixes`) or ``reject`` (less than half the output is supported)."""
        if self.passed(min_score):
            return "pass"
        return "reject" if self.score < 0.5 else "fix"

    def fixes(self, drop_unsupported: bool = True) -> List[dict]:
        """Edits that make the output match the page, as character ranges of :attr:`text`:
        ``{"op": "replace", "start", "end", "text", "was"}`` for changed words and
        ``{"op": "delete", "start", "end", "was"}`` for unsupported ones. Dropped page
        text cannot be placed by offset; it is in :attr:`omitted`."""
        out: List[dict] = []
        for s in self.output_spans:
            if s.start is None:
                continue
            if s.label is Label.REWRITTEN and s.evidence:
                prev = out[-1] if out else None
                if prev and prev["op"] == "replace" and prev["text"] == s.evidence and s.start - prev["end"] <= 1:
                    prev["end"] = s.end
                    prev["was"] = self.text[prev["start"] : s.end]
                    continue
                out.append({"op": "replace", "start": s.start, "end": s.end, "text": s.evidence, "was": s.text})
            elif s.label is Label.UNSUPPORTED and drop_unsupported:
                prev = out[-1] if out else None
                if prev and prev["op"] == "delete" and not self.text[prev["end"] : s.start].strip():
                    prev["end"] = s.end
                    prev["was"] = self.text[prev["start"] : s.end]
                    continue
                out.append({"op": "delete", "start": s.start, "end": s.end, "was": s.text})
        return out

    def corrected_text(self, drop_unsupported: bool = True) -> str:
        """The model output with :meth:`fixes` applied: changed words put back to what the
        page says and (by default) unsupported words removed. Markup is kept."""
        t = self.text
        for f in sorted(self.fixes(drop_unsupported), key=lambda f: -f["start"]):
            a, b = f["start"], f["end"]
            if f["op"] == "replace":
                t = t[:a] + f["text"] + t[b:]
            else:
                # take one adjacent space with the deleted run
                if b < len(t) and t[b] == " ":
                    b += 1
                elif a > 0 and t[a - 1] == " ":
                    a -= 1
                t = t[:a] + t[b:]
        return t

    def feedback(self, max_items: int = 8) -> str:
        """A short note an agent can act on (or put in a re-try prompt). ``""`` if it passed."""
        if self.verdict() == "pass":
            return ""
        parts = []
        for s in self.issues[:max_items]:
            pg = f" (p{s.page + 1})" if s.page is not None else ""
            if s.label is Label.REWRITTEN:
                parts.append(f"wrote {s.text!r} but the page says {s.evidence!r}{pg}")
            elif s.label is Label.UNSUPPORTED:
                parts.append(f"{s.text!r} is not on the page{pg}")
            else:
                parts.append(f"left out {s.text!r}{pg}")
        more = len(self.issues) - max_items
        tail = f"; and {more} more" if more > 0 else ""
        return "Not faithful to the page: " + "; ".join(parts) + tail + "."

    def to_agent(self, max_issues: int = 25, min_score: float = 0.95) -> dict:
        """Compact JSON for an agent: verdict, scores, the worst issues with page
        evidence and a fix for each, and a one-line feedback note."""
        fixes = {(f["start"]): f for f in self.fixes()}
        issues = []
        for s in self.issues[:max_issues]:
            d = {"label": s.label.value, "text": s.text}
            if s.evidence and s.label is not Label.OMITTED:
                d["page_text"] = s.evidence
            if s.page is not None:
                d["page"] = s.page + 1
            if s.bbox:
                d["bbox"] = [int(round(v)) for v in s.bbox]
            if s.start is not None:
                d["start"], d["end"] = s.start, s.end
            if s.critical:
                d["critical"] = True
            f = fixes.get(s.start) if s.start is not None else None
            if f:
                d["fix"] = {k: v for k, v in f.items() if k in ("op", "text", "start", "end")}
            issues.append(d)
        out = {
            "verdict": self.verdict(min_score),
            "score": round(self.score, 4),
            "coverage": round(self.coverage, 4),
            "counts": self.counts,
            "critical": sum(1 for s in self.output_spans if s.critical and s.label not in FAITHFUL),
            "issues": issues,
        }
        if len(self.issues) > max_issues:
            out["more_issues"] = len(self.issues) - max_issues
        fb = self.feedback()
        if fb:
            out["feedback"] = fb
        return out

    def to_json(self, path: Union[str, Path, None] = None, indent: int = 2) -> str:
        s = json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)
        if path:
            Path(path).write_text(s, encoding="utf-8")
        return s

    def summary(self) -> str:
        c = self.counts
        crit = sum(1 for s in self.output_spans if s.critical and s.label not in FAITHFUL)
        lines = [
            f"faithfulness {self.score:.1%}   coverage {self.coverage:.1%}",
            f"  confirmed {c['confirmed']}  normalized {c['normalized']}  rewritten {c['rewritten']}"
            f"  unsupported {c['unsupported']}  omitted {c['omitted']}"
            + (f"   critical issues {crit}" if crit else ""),
        ]
        for s in self.issues[:10]:
            if not s.evidence or s.label is Label.OMITTED:
                ev = ""
            elif s.label is Label.UNSUPPORTED:
                ev = f" (in place of: {s.evidence!r})"
            else:
                ev = f" (page: {s.evidence!r})"
            tag = "!" if s.critical else " "
            lines.append(f" {tag}{s.label.value:<11} {s.text!r}{ev}")
        if len(self.issues) > 10:
            lines.append(f"  ... {len(self.issues) - 10} more")
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.summary()

    def __repr__(self) -> str:
        return f"<Report score={self.score:.3f} coverage={self.coverage:.3f} spans={len(self.spans)}>"

    # --- visuals ----------------------------------------------------------

    def overlay(self, page: int = 0, issues_only: bool = False):
        """The page image with every verdict drawn as a box. Returns a PIL image."""
        from PIL import Image, ImageDraw

        pg = next((p for p in self.pages if p.index == page), None)
        if pg is None or pg.image is None:
            raise ValueError(f"no image for page {page}")
        base = pg.image.convert("RGBA")
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        for s in self.spans:
            if s.page != page or s.bbox is None:
                continue
            if issues_only and s.label in FAITHFUL:
                continue
            r, g, b = _rgb(COLORS[s.label])
            x0, y0, x1, y1 = s.bbox
            fill_a = 40 if s.label in FAITHFUL else 70
            draw.rectangle([x0 - 1, y0 - 1, x1 + 1, y1 + 1], fill=(r, g, b, fill_a), outline=(r, g, b, 230), width=2)
        return Image.alpha_composite(base, layer).convert("RGB")

    def save_overlays(self, directory: Union[str, Path], issues_only: bool = False) -> List[Path]:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        out = []
        for p in self.pages:
            if p.image is None:
                continue
            path = d / f"page-{p.index + 1:03d}.png"
            self.overlay(p.index, issues_only=issues_only).save(path)
            out.append(path)
        return out

    def to_html(self, path: Union[str, Path, None] = None, max_image_width: int = 1400) -> str:
        from .html_report import render

        s = render(self, max_image_width=max_image_width)
        if path:
            Path(path).write_text(s, encoding="utf-8")
        return s


def _rgb(hex_: str):
    hex_ = hex_.lstrip("#")
    return tuple(int(hex_[i : i + 2], 16) for i in (0, 2, 4))


def image_data_uri(im, max_width: int) -> str:
    if im.width > max_width:
        im = im.resize((max_width, round(im.height * max_width / im.width)))
    buf = io.BytesIO()
    im.convert("RGB").save(buf, format="JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def esc(s: Optional[str]) -> str:
    return html.escape(s or "", quote=True)
