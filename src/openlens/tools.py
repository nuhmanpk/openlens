"""openlens as agent tools: one set of JSON schemas and one dispatcher.

The MCP server, the CLI and any framework that takes JSON-schema tools all use
this module, so the tools behave the same everywhere.

    >>> from openlens import tools
    >>> client.messages.create(..., tools=tools.anthropic())       # Anthropic Messages API
    >>> client.chat.completions.create(..., tools=tools.openai())  # OpenAI-compatible APIs
    >>> result = tools.call(block.name, block.input)                # run a tool call -> dict

Every result is JSON-safe. Pages are 1-based; boxes are ``[x0, y0, x1, y1]`` in page
pixels; ``line`` ids look like ``"p1:l4"`` and can be passed back to ``zoom``.
"""

from __future__ import annotations

import base64
from typing import Any, Callable, Dict, List, Optional

_FILE = {"type": "string", "description": "Path to the PDF or image (PNG, JPEG, TIFF, WebP...)."}
_PAGES = {
    "type": "array",
    "items": {"type": "integer", "minimum": 1},
    "description": "1-based page numbers to use. Default: all pages.",
}
_READER = {
    "type": "string",
    "description": "Where page text comes from: auto (PDF text layer, else OCR), pdf, ocr, rapidocr, tesseract, doctr, hf:<model>. Default auto.",
}
_DETAIL = {"type": "boolean", "description": "Return every item, not only the problems. Default false."}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "read_document",
        "description": (
            "Read the text of a PDF or image exactly as printed, line by line. Each line has an id like "
            "'p1:l4' that you can cite, and a pixel box. Use this instead of guessing what a document says. "
            "Uses the PDF text layer when present (exact), otherwise local OCR."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "file": _FILE,
                "pages": _PAGES,
                "max_chars": {"type": "integer", "description": "Stop after this many characters (default 20000)."},
                "boxes": {"type": "boolean", "description": "Include line boxes (default false: text only, fewer tokens)."},
                "reader": _READER,
            },
            "required": ["file"],
        },
    },
    {
        "name": "find_text",
        "description": (
            "Find where some text appears in a document: page, line id, box and a similarity score. "
            "Tolerates OCR noise, case, punctuation and line breaks. A match that differs in a number, "
            "date or ID is flagged critical_mismatch, never reported as exact."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "file": _FILE,
                "query": {"type": "string", "description": "Text to look for."},
                "k": {"type": "integer", "description": "Most matches to return (default 5)."},
                "pages": _PAGES,
                "reader": _READER,
            },
            "required": ["file", "query"],
        },
    },
    {
        "name": "check_fields",
        "description": (
            "Verify values you extracted from a document (JSON object, nested ok) against the page before "
            "using them. Per field: found (on the page; also matches the same number or date written "
            "differently), mismatch (the page has a different value, e.g. next to the field's label: see "
            "page_value), or missing. Returns verdict pass|fix. Call this before you report or save "
            "extracted numbers, dates, amounts, names or IDs."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "file": _FILE,
                "fields": {"type": "object", "description": "The extracted data, e.g. {\"total\": \"$1,250.00\", \"date\": \"2024-03-12\"}."},
                "pages": _PAGES,
                "detail": _DETAIL,
                "reader": _READER,
            },
            "required": ["file", "fields"],
        },
    },
    {
        "name": "check_quotes",
        "description": (
            "Verify that quotes are in the document word for word. Per quote: verbatim, close (with a word "
            "diff against the page) or absent, plus where it is. Use before quoting a document."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "file": _FILE,
                "quotes": {"type": "array", "items": {"type": "string"}},
                "pages": _PAGES,
                "detail": _DETAIL,
                "reader": _READER,
            },
            "required": ["file", "quotes"],
        },
    },
    {
        "name": "check_answer",
        "description": (
            "Check a draft answer about a document before you send it. Finds the checkable facts in the "
            "prose (numbers, amounts, dates, IDs, emails, URLs, quoted text) and looks each up on the page. "
            "Returns unsupported claims with the closest thing the page does say, a feedback note, and the "
            "answer with [p1:l4] citations added after supported facts."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "file": _FILE,
                "answer": {"type": "string"},
                "pages": _PAGES,
                "detail": _DETAIL,
                "reader": _READER,
            },
            "required": ["file", "answer"],
        },
    },
    {
        "name": "check_transcription",
        "description": (
            "Word-level check of a full transcription of a document (e.g. a VLM's markdown) against the page. "
            "Labels words rewritten (page says something else), unsupported (invented) or omitted, scores "
            "faithfulness, and returns fixes plus corrected_text with changed words restored and invented "
            "ones removed. Markdown/HTML formatting is ignored."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "file": _FILE,
                "text": {"type": "string", "description": "The transcription to check."},
                "pages": _PAGES,
                "strict": {"type": "boolean", "description": "Count any changed number/date/ID as unsupported."},
                "max_issues": {"type": "integer", "description": "Most issues to list (default 25)."},
                "reader": _READER,
            },
            "required": ["file", "text"],
        },
    },
    {
        "name": "search_documents",
        "description": (
            "Search many PDFs and images at once (files, folders searched recursively, or globs) for a phrase, "
            "like grep for documents. Returns the best hits with file, page, line id, box and score. "
            "Use reader 'pdf' to skip OCR on large folders."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "paths": {"type": "array", "items": {"type": "string"}, "description": "Files, folders or globs."},
                "query": {"type": "string"},
                "k": {"type": "integer", "description": "Most hits to return (default 20)."},
                "min_score": {"type": "number", "description": "Minimum similarity 0-1 (default 0.75)."},
                "reader": _READER,
            },
            "required": ["paths", "query"],
        },
    },
    {
        "name": "diff_documents",
        "description": (
            "Compare two versions of a document line by line (contract v1 vs v2, two invoices). Returns changed, "
            "added and removed lines with line ids and boxes on both sides, word-level edits, and marks changes "
            "to any number, date, amount or ID as critical. Reflowed text and formatting are not changes."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "old": {"type": "string", "description": "Path to the old version."},
                "new": {"type": "string", "description": "Path to the new version."},
                "reader": _READER,
            },
            "required": ["old", "new"],
        },
    },
    {
        "name": "zoom",
        "description": (
            "Take a closer look at part of a page: returns an upscaled crop image and the text inside it "
            "(re-read with OCR on scanned pages). Target it with a line id ('p1:l4'), a query, or a page "
            "and pixel bbox; with only a page, the whole page."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "file": _FILE,
                "line": {"type": "string", "description": "Line id from read_document or find_text, e.g. 'p1:l4'."},
                "query": {"type": "string", "description": "Zoom on the best match for this text."},
                "page": {"type": "integer", "minimum": 1},
                "bbox": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4},
                "scale": {"type": "number", "description": "Upscale factor (default 2)."},
                "reader": _READER,
            },
            "required": ["file"],
        },
    },
    {
        "name": "detect_objects",
        "description": (
            "Find objects in an image or page by name (open vocabulary: 'signature', 'logo', 'stamp', "
            "'person', 'barcode'...). Returns label, score and box per detection. Needs openlens[detect]."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "file": _FILE,
                "labels": {"type": "array", "items": {"type": "string"}},
                "pages": _PAGES,
                "threshold": {"type": "number", "description": "Minimum score (default 0.2)."},
            },
            "required": ["file", "labels"],
        },
    },
]

_BY_NAME = {t["name"]: t for t in TOOLS}


def detect_available() -> bool:
    try:
        import transformers  # noqa: F401
        import torch  # noqa: F401
    except ImportError:
        return False
    return True


def available() -> List[Dict[str, Any]]:
    """The tools this install can run (``detect_objects`` needs ``openlens[detect]``)."""
    return [t for t in TOOLS if t["name"] != "detect_objects" or detect_available()]


def anthropic(names: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Tool definitions for the Anthropic Messages API."""
    return [dict(t) for t in available() if names is None or t["name"] in names]


def openai(names: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Tool definitions for OpenAI-compatible chat completions APIs."""
    return [
        {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
        for t in available()
        if names is None or t["name"] in names
    ]


# --- dispatch --------------------------------------------------------------------


def _doc(args: Dict[str, Any]):
    from .doc import open as open_doc

    return open_doc(args["file"], reader=args.get("reader") or "auto")


def _read_document(a):
    r = _doc(a).read(a.get("pages"), max_chars=a.get("max_chars", 20000))
    if a.get("boxes"):
        return r.to_dict()
    return {"text": r.text, "truncated": r.truncated}


def _find_text(a):
    doc = _doc(a)
    return {"matches": [m.to_dict() for m in doc.find(a["query"], k=a.get("k", 5), pages=a.get("pages"))]}


def _check_fields(a):
    r = _doc(a).check_fields(a["fields"], pages=a.get("pages"))
    return r.to_dict() if a.get("detail") else r.to_agent()


def _check_quotes(a):
    q = a["quotes"]
    r = _doc(a).check_quotes([q] if isinstance(q, str) else q, pages=a.get("pages"))
    return r.to_dict() if a.get("detail") else r.to_agent()


def _check_answer(a):
    r = _doc(a).ground(a["answer"], pages=a.get("pages"))
    out = r.to_dict() if a.get("detail") else r.to_agent()
    out["cited"] = r.cited()
    return out


def _check_transcription(a):
    r = _doc(a).check(a["text"], pages=a.get("pages"), strict=bool(a.get("strict", False)))
    out = r.to_agent(max_issues=a.get("max_issues", 25))
    if out["verdict"] != "pass":
        out["corrected_text"] = r.corrected_text()
    return out


def _search_documents(a):
    from .search import search

    paths = a["paths"]
    r = search([paths] if isinstance(paths, str) else paths, a["query"], k=a.get("k", 20),
               min_score=a.get("min_score", 0.75), reader=a.get("reader") or "auto")
    return r.to_dict()


def _diff_documents(a):
    from .diff import diff

    return diff(a["old"], a["new"], reader=a.get("reader") or "auto").to_dict()


def _zoom(a):
    z = _doc(a).zoom(a.get("page"), a.get("bbox"), line=a.get("line"), query=a.get("query"), scale=a.get("scale", 2.0))
    out = z.to_dict()
    out["image_png_base64"] = base64.b64encode(z.png()).decode("ascii")
    return out


def _detect_objects(a):
    from .doc import open as open_doc

    doc = open_doc(a["file"])
    labels = a["labels"]
    dets = doc.detect([labels] if isinstance(labels, str) else labels, pages=a.get("pages"), threshold=a.get("threshold", 0.2))
    return {"detections": [d.to_dict() for d in dets]}


HANDLERS: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {
    "read_document": _read_document,
    "find_text": _find_text,
    "check_fields": _check_fields,
    "check_quotes": _check_quotes,
    "check_answer": _check_answer,
    "check_transcription": _check_transcription,
    "search_documents": _search_documents,
    "diff_documents": _diff_documents,
    "zoom": _zoom,
    "detect_objects": _detect_objects,
}


def call(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Run a tool call. Errors come back as ``{"error": {"type", "message"}}``, not
    exceptions, so an agent can read them and recover."""
    fn = HANDLERS.get(name)
    if fn is None:
        return {"error": {"type": "UnknownTool", "message": f"no tool {name!r}; have {sorted(HANDLERS)}"}}
    missing = [k for k in _BY_NAME[name]["input_schema"].get("required", []) if k not in (args or {})]
    if missing:
        return {"error": {"type": "InvalidArguments", "message": f"missing {', '.join(missing)}"}}
    try:
        return fn(dict(args))
    except Exception as e:  # report, don't raise: the caller is a model
        return {"error": {"type": type(e).__name__, "message": str(e)}}
