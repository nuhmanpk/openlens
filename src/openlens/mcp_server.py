"""openlens as an MCP server: ``openlens mcp`` (stdio).

``pip install 'openlens[mcp]'``, then add it to any MCP client::

    {"mcpServers": {"openlens": {"command": "openlens", "args": ["mcp"]}}}

Tools, schemas and behaviour are those of :mod:`openlens.tools`. Documents stay
open between calls (keyed by path and modification time), so the second question
about the same file costs only the search.
"""

from __future__ import annotations

import base64
import json
from typing import Any, Dict, List, Optional

from . import tools as T

INSTRUCTIONS = (
    "openlens reads PDFs and images locally and checks claims against the page. "
    "Workflow: read_document (cite line ids like p1:l4) -> answer or extract -> verify with "
    "check_fields / check_quotes / check_answer / check_transcription before you report. "
    "If verdict is 'fix', use page_value / nearest / corrected_text from the result, or zoom to look closer. "
    "Search many files with search_documents; compare versions with diff_documents. "
    "Pages are 1-based; boxes are [x0,y0,x1,y1] page pixels; center is a click point."
)


def _server_class():
    try:
        from mcp.server.mcpserver import MCPServer, Image  # mcp >= 2

        return MCPServer, Image
    except ImportError:
        pass
    try:
        from mcp.server.fastmcp import FastMCP, Image  # mcp 1.x

        return FastMCP, Image
    except ImportError as e:
        raise ImportError("the MCP server needs the mcp package: pip install 'openlens[mcp]'") from e


def _desc(name: str) -> str:
    return T._BY_NAME[name]["description"]


class OpenlensError(Exception):
    """Raised inside a tool so the client gets ``isError`` with a readable message."""


def _run(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    out = T.call(name, {k: v for k, v in args.items() if v is not None})
    if "error" in out:
        e = out["error"]
        raise OpenlensError(f"{e['type']}: {e['message']}")
    return out


def build_server():
    """Create the server object (without running it)."""
    from . import __version__

    Server, Image = _server_class()
    try:
        mcp = Server("openlens", instructions=INSTRUCTIONS, version=str(__version__))
    except TypeError:  # older SDKs
        mcp = Server("openlens", instructions=INSTRUCTIONS)

    @mcp.tool(description=_desc("read_document"))
    def read_document(
        file: str, pages: Optional[List[int]] = None, max_chars: int = 20000, boxes: bool = False, reader: str = "auto"
    ) -> Dict[str, Any]:
        return _run("read_document", dict(file=file, pages=pages, max_chars=max_chars, boxes=boxes, reader=reader))

    @mcp.tool(description=_desc("find_text"))
    def find_text(file: str, query: str, k: int = 5, pages: Optional[List[int]] = None, reader: str = "auto") -> Dict[str, Any]:
        return _run("find_text", dict(file=file, query=query, k=k, pages=pages, reader=reader))

    @mcp.tool(description=_desc("check_fields"))
    def check_fields(
        file: str, fields: Dict[str, Any], pages: Optional[List[int]] = None, detail: bool = False, reader: str = "auto"
    ) -> Dict[str, Any]:
        return _run("check_fields", dict(file=file, fields=fields, pages=pages, detail=detail, reader=reader))

    @mcp.tool(description=_desc("check_quotes"))
    def check_quotes(
        file: str, quotes: List[str], pages: Optional[List[int]] = None, detail: bool = False, reader: str = "auto"
    ) -> Dict[str, Any]:
        return _run("check_quotes", dict(file=file, quotes=quotes, pages=pages, detail=detail, reader=reader))

    @mcp.tool(description=_desc("check_answer"))
    def check_answer(
        file: str, answer: str, pages: Optional[List[int]] = None, detail: bool = False, reader: str = "auto"
    ) -> Dict[str, Any]:
        return _run("check_answer", dict(file=file, answer=answer, pages=pages, detail=detail, reader=reader))

    @mcp.tool(description=_desc("check_transcription"))
    def check_transcription(
        file: str,
        text: str,
        pages: Optional[List[int]] = None,
        strict: bool = False,
        max_issues: int = 25,
        reader: str = "auto",
    ) -> Dict[str, Any]:
        return _run(
            "check_transcription", dict(file=file, text=text, pages=pages, strict=strict, max_issues=max_issues, reader=reader)
        )

    @mcp.tool(description=_desc("search_documents"))
    def search_documents(
        paths: List[str], query: str, k: int = 20, min_score: float = 0.75, reader: str = "auto"
    ) -> Dict[str, Any]:
        return _run("search_documents", dict(paths=paths, query=query, k=k, min_score=min_score, reader=reader))

    @mcp.tool(description=_desc("diff_documents"))
    def diff_documents(old: str, new: str, reader: str = "auto") -> Dict[str, Any]:
        return _run("diff_documents", dict(old=old, new=new, reader=reader))

    @mcp.tool(description=_desc("zoom"))
    def zoom(
        file: str,
        line: Optional[str] = None,
        query: Optional[str] = None,
        page: Optional[int] = None,
        bbox: Optional[List[float]] = None,
        scale: float = 2.0,
        reader: str = "auto",
    ):
        out = _run("zoom", dict(file=file, line=line, query=query, page=page, bbox=bbox, scale=scale, reader=reader))
        png = base64.b64decode(out.pop("image_png_base64"))
        return [Image(data=png, format="png"), json.dumps(out, ensure_ascii=False)]

    if T.detect_available():

        @mcp.tool(description=_desc("detect_objects"))
        def detect_objects(
            file: str, labels: List[str], pages: Optional[List[int]] = None, threshold: float = 0.2
        ) -> Dict[str, Any]:
            return _run("detect_objects", dict(file=file, labels=labels, pages=pages, threshold=threshold))

    return mcp


def main() -> None:
    build_server().run()


if __name__ == "__main__":  # pragma: no cover
    main()
