"""Search across many documents: grep for PDFs and images.

    >>> openlens.search(["contracts/", "scans/*.png"], "termination for convenience")

Directories are walked recursively. Every hit has the file, page, line id and box,
so an agent can cite it or ``zoom`` into it.
"""

from __future__ import annotations

import glob
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Union

EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp", ".gif")


def expand(paths: Union[str, Path, Sequence[Union[str, Path]]], max_files: int = 500) -> List[str]:
    """Files, directories (recursive) and globs -> supported document paths, sorted, de-duplicated."""
    if isinstance(paths, (str, Path)):
        paths = [paths]
    out: List[str] = []
    seen = set()

    def add(p: str) -> None:
        rp = os.path.abspath(p)
        if rp not in seen and p.lower().endswith(EXTENSIONS) and os.path.isfile(p):
            seen.add(rp)
            out.append(p)

    for raw in paths:
        p = os.path.expanduser(str(raw))
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for f in sorted(files):
                    add(os.path.join(root, f))
        elif any(ch in p for ch in "*?["):
            for f in sorted(glob.glob(p, recursive=True)):
                add(f)
        elif os.path.isfile(p):
            if not p.lower().endswith(EXTENSIONS):
                raise ValueError(f"not a PDF or image: {p}")
            add(p)
        else:
            raise FileNotFoundError(f"no such file or directory: {p}")
        if len(out) >= max_files:
            break
    return out[:max_files]


@dataclass
class Hit:
    file: str
    match: object  # evidence.Match

    def to_dict(self) -> dict:
        d = {"file": self.file}
        d.update(self.match.to_dict())
        return d


@dataclass
class SearchResult:
    query: str
    hits: List[Hit] = field(default_factory=list)
    files: int = 0
    errors: List[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = {"query": self.query, "files_searched": self.files, "hits": [h.to_dict() for h in self.hits]}
        if self.errors:
            d["errors"] = self.errors
        return d

    def summary(self) -> str:
        lines = [f"{h.file}:{h.match.line}  {h.match.score:.2f}  {h.match.text}" for h in self.hits]
        lines += [f"{e['file']}: error: {e['message']}" for e in self.errors]
        return "\n".join(lines) if lines else f"no matches in {self.files} files"

    def __iter__(self):
        return iter(self.hits)

    def __len__(self) -> int:
        return len(self.hits)

    def __str__(self) -> str:
        return self.summary()


def search(
    paths: Union[str, Path, Sequence[Union[str, Path]]],
    query: str,
    *,
    k: int = 20,
    per_file: int = 5,
    min_score: float = 0.75,
    reader: str = "auto",
    pages=None,
    max_files: int = 500,
) -> SearchResult:
    """Find ``query`` in every document under ``paths``. Best hits first.

    ``reader="pdf"`` searches only PDF text layers (no OCR: fast on big folders).
    Files that fail to open are reported in ``errors``, not raised.
    """
    from .doc import open as open_doc

    files = expand(paths, max_files=max_files)
    res = SearchResult(query=query, files=len(files))
    for f in files:
        try:
            doc = open_doc(f, reader=reader)
            sel = None
            if pages is not None:
                sel = [p for p in ([pages] if isinstance(pages, int) else pages) if p in doc.page_numbers] or None
                if sel is None:
                    continue
            for m in doc.find(query, k=per_file, min_score=min_score, pages=sel):
                res.hits.append(Hit(f, m))
        except Exception as e:  # one bad file must not end the search
            res.errors.append({"file": f, "type": type(e).__name__, "message": str(e)})
    res.hits.sort(key=lambda h: (-(h.match.exact), -h.match.score))
    res.hits = res.hits[:k]
    return res
