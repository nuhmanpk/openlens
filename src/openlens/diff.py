"""Compare two versions of a document, line by line.

    >>> openlens.diff("contract_v1.pdf", "contract_v2.pdf")

Lines are matched on normalized text (case, punctuation and spacing don't count),
so reflowed or re-OCR'd text does not show up as a change. Every change carries
both sides' line ids and boxes; a change in any number, date, amount or ID is
marked ``critical``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional

from .evidence import Line, box
from .text import alnum_key, critical_key, is_critical


@dataclass
class Change:
    op: str
    """``changed``, ``added`` (only in the new document) or ``removed`` (only in the old one)."""
    old: List[Line] = field(default_factory=list)
    new: List[Line] = field(default_factory=list)
    words: List[Dict[str, str]] = field(default_factory=list)
    """For ``changed``: word-level edits ``{"old": ..., "new": ...}``."""
    critical: bool = False

    def to_dict(self) -> dict:
        def side(lines: List[Line]):
            if not lines:
                return None
            return {
                "lines": [ln.id for ln in lines],
                "text": " ".join(ln.text for ln in lines),
                "page": lines[0].page + 1,
                "bbox": box(_union(lines)),
            }

        d: Dict[str, Any] = {"op": self.op}
        if self.old:
            d["old"] = side(self.old)
        if self.new:
            d["new"] = side(self.new)
        if self.words:
            d["words"] = self.words
        if self.critical:
            d["critical"] = True
        return d


def _union(lines: List[Line]):
    from .text import union_bbox

    return union_bbox(ln.bbox for ln in lines)


@dataclass
class DiffReport:
    old: str
    new: str
    changes: List[Change] = field(default_factory=list)

    @property
    def same(self) -> bool:
        return not self.changes

    @property
    def counts(self) -> Dict[str, int]:
        c = {"changed": 0, "added": 0, "removed": 0, "critical": 0}
        for ch in self.changes:
            c[ch.op] += 1
            c["critical"] += ch.critical
        return c

    def to_dict(self) -> dict:
        return {
            "old": self.old,
            "new": self.new,
            "same": self.same,
            "counts": self.counts,
            "changes": [c.to_dict() for c in sorted(self.changes, key=lambda c: not c.critical)],
        }

    def summary(self) -> str:
        if self.same:
            return "no differences"
        c = self.counts
        out = [f"changed {c['changed']}  added {c['added']}  removed {c['removed']}  critical {c['critical']}"]
        for ch in self.changes:
            tag = "!" if ch.critical else " "
            if ch.op == "changed":
                edits = ", ".join(f"{w['old']!r} -> {w['new']!r}" for w in ch.words[:6]) or "(wording)"
                out.append(f"{tag} ~ {ch.old[0].id} -> {ch.new[0].id}: {edits}")
            elif ch.op == "added":
                out.append(f"{tag} + {ch.new[0].id}: {' '.join(ln.text for ln in ch.new)[:100]}")
            else:
                out.append(f"{tag} - {ch.old[0].id}: {' '.join(ln.text for ln in ch.old)[:100]}")
        return "\n".join(out)

    def __str__(self) -> str:
        return self.summary()


def _word_edits(a: str, b: str) -> List[Dict[str, str]]:
    aw, bw = a.split(), b.split()
    sm = SequenceMatcher(a=[alnum_key(w) for w in aw], b=[alnum_key(w) for w in bw], autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            out.append({"old": " ".join(aw[i1:i2]), "new": " ".join(bw[j1:j2])})
    return out


def _critical(edits: List[Dict[str, str]]) -> bool:
    for e in edits:
        ka = sorted(critical_key(t) for t in e["old"].split() if is_critical(t))
        kb = sorted(critical_key(t) for t in e["new"].split() if is_critical(t))
        if ka != kb:
            return True
    return False


def diff(old, new, *, pages=None, reader: str = "auto") -> DiffReport:
    """Line-level comparison of two documents (paths, bytes, or open :class:`~openlens.Doc`)."""
    from .doc import Doc
    from .doc import open as open_doc

    a = old if isinstance(old, Doc) else open_doc(old, reader=reader)
    b = new if isinstance(new, Doc) else open_doc(new, reader=reader)
    la = [ln for ln in a.lines(pages) if alnum_key(ln.text)]
    lb = [ln for ln in b.lines(pages) if alnum_key(ln.text)]
    # compare on joined text so a line split or merged differently still matches word for word
    sm = SequenceMatcher(a=[alnum_key(ln.text) for ln in la], b=[alnum_key(ln.text) for ln in lb], autojunk=False)
    rep = DiffReport(old=getattr(a, "name", "old"), new=getattr(b, "name", "new"))
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        olds, news = la[i1:i2], lb[j1:j2]
        if tag == "replace":
            ta, tb = " ".join(ln.text for ln in olds), " ".join(ln.text for ln in news)
            if alnum_key(ta) == alnum_key(tb):
                continue  # same words, different line breaks
            edits = _word_edits(ta, tb)
            rep.changes.append(Change("changed", olds, news, edits, _critical(edits)))
        elif tag == "delete":
            rep.changes.append(Change("removed", olds, [], [], any(is_critical(w) for ln in olds for w in ln.text.split())))
        else:
            rep.changes.append(Change("added", [], news, [], any(is_critical(w) for ln in news for w in ln.text.split())))
    return rep
