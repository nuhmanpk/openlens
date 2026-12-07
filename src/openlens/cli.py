"""Command line.

    openlens read     doc.pdf [more.pdf dir/]      page text with line ids
    openlens search   "net 30" contracts/          grep across many PDFs / images
    openlens diff     v1.pdf v2.pdf                what changed between two versions
    openlens setup    claude-code|codex|cursor|claude-desktop [--project] [--write]
    openlens find     doc.pdf "Total due"          where is it
    openlens fields   doc.pdf extracted.json       check extracted values
    openlens quotes   doc.pdf "quote one" ...      check quotes
    openlens answer   doc.pdf answer.md            check the facts in an answer
    openlens check    doc.pdf -t vlm.md            word-level check of a transcription
    openlens zoom     doc.pdf --line p1:l4 -o crop.png
    openlens detect   photo.jpg signature stamp
    openlens mcp                                   run the MCP server (stdio)
    openlens tools    [--openai]                   print the tool schemas

Output is human text on a terminal and compact JSON when piped (``--json`` /
``--plain`` to force). Exit codes: 0 pass, 1 needs fixing, 2 error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

EXIT_PASS, EXIT_FIX, EXIT_ERROR = 0, 1, 2


def _read_text(arg: str) -> str:
    if arg == "-":
        return sys.stdin.read()
    p = Path(arg)
    try:
        if p.is_file():
            return p.read_text(encoding="utf-8")
    except OSError:
        pass
    return arg


def _read_json(arg: str):
    s = _read_text(arg)
    try:
        return json.loads(s)
    except json.JSONDecodeError as e:
        raise ValueError(f"fields must be a JSON object, a JSON file or '-': {e}") from e


def _pages(s):
    """``"1-3,5"`` -> ``[1, 2, 3, 5]``."""
    if not s:
        return None
    out = []
    for part in s.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def _as_json(a) -> bool:
    if a.json_out:
        return True
    if a.text_out:
        return False
    return not sys.stdout.isatty()


def _emit(a, obj: dict, text: str) -> None:
    if _as_json(a):
        print(json.dumps(obj, ensure_ascii=False, indent=None if not sys.stdout.isatty() else 2))
    else:
        print(text)


def _doc(a, file=None):
    from .doc import open as open_doc

    return open_doc(file or a.file, reader=a.reader, lang=a.lang)


# --- commands ---------------------------------------------------------------------


def _cmd_read(a) -> int:
    from .search import expand

    files = expand(a.file) if len(a.file) > 1 or not Path(a.file[0]).is_file() else a.file
    if not files:
        raise FileNotFoundError(f"no PDFs or images in {' '.join(a.file)}")
    texts, objs = [], []
    for f in files:
        r = _doc(a, f).read(_pages(a.pages), max_chars=a.max_chars)
        if a.jsonl:
            for p in r.pages:
                for ln in p["lines"]:
                    print(json.dumps(dict(file=f, page=p["page"], **ln), ensure_ascii=False))
            continue
        head = f"=== {f}\n" if len(files) > 1 else ""
        texts.append(head + r.text.rstrip())
        d = r.to_dict() if a.boxes else {"text": r.text, "truncated": r.truncated}
        objs.append(dict(file=f, **d))
    if a.jsonl:
        return EXIT_PASS
    _emit(a, objs[0] if len(objs) == 1 else {"documents": objs}, "\n\n".join(texts))
    return EXIT_PASS


def _cmd_search(a) -> int:
    from .search import search

    r = search(a.paths, a.query, k=a.k, min_score=a.min_score, reader=a.reader, pages=_pages(a.pages))
    _emit(a, r.to_dict(), r.summary())
    return EXIT_PASS if r.hits else EXIT_FIX


def _cmd_diff(a) -> int:
    from .diff import diff

    r = diff(a.old, a.new, reader=a.reader, pages=_pages(a.pages))
    _emit(a, r.to_dict(), r.summary())
    return EXIT_PASS if r.same else EXIT_FIX


def _cmd_setup(a) -> int:
    from .setup_agents import plan

    steps = plan(a.agent, project=a.project).run(write=a.write)
    text = "\n".join(f"{s['status']:<12} {s['kind']:<12} {s['target']}\n             {s['detail']}" for s in steps)
    if not a.write and any(s["status"] == "would write" for s in steps):
        text += "\n\nnothing changed yet: re-run with --write to apply"
    _emit(a, {"agent": a.agent, "write": a.write, "steps": steps}, text)
    return EXIT_PASS


def _cmd_find(a) -> int:
    ms = _doc(a).find(a.query, k=a.k, pages=_pages(a.pages))
    text = "\n".join(f"{m.score:.2f}  [{m.line}]  {m.text}" + ("  (number differs)" if m.critical_mismatch else "") for m in ms)
    _emit(a, {"matches": [m.to_dict() for m in ms]}, text or "not found")
    return EXIT_PASS if ms else EXIT_FIX


def _cmd_fields(a) -> int:
    r = _doc(a).check_fields(_read_json(a.fields), pages=_pages(a.pages))
    _emit(a, r.to_dict() if a.detail else r.to_agent(), r.summary())
    return EXIT_PASS if r.passed() else EXIT_FIX


def _cmd_quotes(a) -> int:
    qs = [_read_text(q) for q in a.quotes]
    r = _doc(a).check_quotes(qs, pages=_pages(a.pages))
    _emit(a, r.to_dict() if a.detail else r.to_agent(), r.summary())
    return EXIT_PASS if r.passed() else EXIT_FIX


def _cmd_answer(a) -> int:
    r = _doc(a).ground(_read_text(a.answer), pages=_pages(a.pages))
    obj = r.to_dict() if a.detail else dict(r.to_agent(), cited=r.cited())
    text = r.summary() + ("\n\n" + r.feedback() if r.feedback() else "")
    _emit(a, obj, text)
    return EXIT_PASS if r.passed() else EXIT_FIX


def _cmd_check(a) -> int:
    from .consensus import _is_model_spec

    witnesses = []
    for w in a.witness or []:
        p = Path(w)
        if p.exists():
            witnesses.append(p.read_text(encoding="utf-8"))
        elif _is_model_spec(w):
            witnesses.append(w)
        else:
            raise ValueError(f"--witness {w!r} is not a file, a preset or hf:<model_id>")
    text = _read_text(a.text)
    kw = dict(witnesses=witnesses or None, strict=a.strict, markup=not a.no_markup)
    if a.reference:
        from . import verify

        report = verify(None, text, reference=_read_text(a.reference), **kw)
    else:
        report = _doc(a).check(text, pages=_pages(a.pages), **kw)
    if a.report:
        report.to_html(a.report)
    if a.overlay:
        report.save_overlays(a.overlay, issues_only=a.issues_only)
    min_score = a.min_score if a.min_score is not None else 0.95
    if _as_json(a):
        obj = report.to_dict() if a.detail else report.to_agent(max_issues=a.max_issues, min_score=min_score)
        if not a.detail and obj["verdict"] != "pass":
            obj["corrected_text"] = report.corrected_text()
        print(json.dumps(obj, ensure_ascii=False))
    elif not a.quiet:
        print(report.summary())
        if a.report:
            print(f"\nreport: {a.report}")
    if a.corrected:
        Path(a.corrected).write_text(report.corrected_text(), encoding="utf-8")
    if a.min_score is None and not a.gate:
        return EXIT_PASS
    return EXIT_PASS if report.passed(min_score, allow_critical=a.allow_critical) else EXIT_FIX


def _cmd_zoom(a) -> int:
    bbox = [float(x) for x in a.bbox.split(",")] if a.bbox else None
    z = _doc(a).zoom(a.page, bbox, line=a.line, query=a.query, scale=a.scale)
    out = a.out or "zoom.png"
    z.image.save(out)
    obj = dict(z.to_dict(), image=out)
    text = f"{out}  page {z.page}  bbox {obj['bbox']}\n{z.text}" + (f"\nre-read: {z.reread}" if z.reread else "")
    _emit(a, obj, text)
    return EXIT_PASS


def _cmd_detect(a) -> int:
    ds = _doc(a).detect(a.labels, pages=_pages(a.pages), threshold=a.threshold)
    text = "\n".join(f"{d.score:.2f}  {d.label:<16} page {d.page}  {[int(v) for v in d.bbox]}" for d in ds)
    _emit(a, {"detections": [d.to_dict() for d in ds]}, text or "nothing found")
    return EXIT_PASS if ds else EXIT_FIX


def _cmd_mcp(a) -> int:
    from .mcp_server import main as serve

    serve()
    return EXIT_PASS


def _cmd_tools(a) -> int:
    from . import tools

    print(json.dumps(tools.openai() if a.openai else tools.anthropic(), indent=2))
    return EXIT_PASS


def _cmd_transcribe(a) -> int:
    from .document import load
    from .readers.hf import HFTranscriber

    tr = HFTranscriber(a.model, device=a.device, max_new_tokens=a.max_new_tokens)
    text = "\n\n".join(tr(p.image) for p in load(a.file))
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    else:
        print(text)
    return EXIT_PASS


# --- parser -----------------------------------------------------------------------


def _common(p, file=True, many=False):
    if many:
        p.add_argument("file", nargs="+", help="PDFs, images, folders or globs")
    elif file:
        p.add_argument("file", help="PDF or image")
    if file or many:
        _reader_args(p)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--json", dest="json_out", action="store_true", help="JSON output (default when piped)")
    g.add_argument("--plain", dest="text_out", action="store_true", help="human-readable output (default on a terminal)")


def _reader_args(p):
    p.add_argument("--reader", "-r", default="auto", help="auto | pdf | ocr | rapidocr | tesseract | doctr | hf:<model>")
    p.add_argument("--lang", default="eng", help="Tesseract language(s), e.g. eng+deu")
    p.add_argument("--pages", help="1-based pages, e.g. 1,2,5 or 1-3")


def build_parser() -> argparse.ArgumentParser:
    from . import __version__

    ap = argparse.ArgumentParser(
        prog="openlens",
        description="Grounded document vision for AI agents: read, find, and check claims against the page.",
    )
    ap.add_argument("--version", action="version", version=f"openlens {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("read", help="page text with citable line ids (one or many documents)")
    _common(p, many=True)
    p.add_argument("--max-chars", type=int)
    p.add_argument("--boxes", action="store_true", help="JSON with line boxes")
    p.add_argument("--jsonl", action="store_true", help="one JSON object per line: file, page, line, text, bbox")
    p.set_defaults(func=_cmd_read)

    p = sub.add_parser("search", help="grep for documents: find a phrase in many PDFs/images")
    p.add_argument("query")
    p.add_argument("paths", nargs="+", help="files, folders (recursive) or globs")
    _reader_args(p)
    p.add_argument("-k", type=int, default=20)
    p.add_argument("--min-score", type=float, default=0.75)
    _common(p, file=False)
    p.set_defaults(func=_cmd_search)

    p = sub.add_parser("diff", help="compare two versions of a document line by line")
    p.add_argument("old")
    p.add_argument("new")
    _reader_args(p)
    _common(p, file=False)
    p.set_defaults(func=_cmd_diff)

    p = sub.add_parser("setup", help="connect openlens to claude-code | codex | cursor | claude-desktop")
    p.add_argument("agent", choices=["claude-code", "codex", "cursor", "claude-desktop"])
    p.add_argument("--project", action="store_true", help="configure this project instead of your user config")
    p.add_argument("--write", action="store_true", help="apply the changes (default: show them)")
    _common(p, file=False)
    p.set_defaults(func=_cmd_setup)

    p = sub.add_parser("find", help="where does some text appear")
    _common(p)
    p.add_argument("query")
    p.add_argument("-k", type=int, default=5)
    p.set_defaults(func=_cmd_find)

    p = sub.add_parser("fields", help="check extracted values (JSON) against the page")
    _common(p)
    p.add_argument("fields", help="JSON object, a JSON file, or '-' for stdin")
    p.add_argument("--detail", action="store_true", help="every field, not just problems")
    p.set_defaults(func=_cmd_fields)

    p = sub.add_parser("quotes", help="check quotes are on the page word for word")
    _common(p)
    p.add_argument("quotes", nargs="+", help="quote text or a file")
    p.add_argument("--detail", action="store_true")
    p.set_defaults(func=_cmd_quotes)

    p = sub.add_parser("answer", help="check the facts in a free-text answer")
    _common(p)
    p.add_argument("answer", help="answer text, a file, or '-'")
    p.add_argument("--detail", action="store_true")
    p.set_defaults(func=_cmd_answer)

    for name in ("check", "verify"):
        p = sub.add_parser(name, help="word-level check of a transcription" + (" (alias of check)" if name == "verify" else ""))
        _common(p)
        p.add_argument("--text", "-t", "--transcript", dest="text", required=True, help="the transcription: a file, '-', or the text")
        p.add_argument("--witness", "-w", action="append", help="transcript file, or hf:<model> / preset. Repeatable.")
        p.add_argument("--reference", help="trusted reference text instead of reading the document")
        p.add_argument("--strict", action="store_true", help="any changed number/date/ID counts as unsupported")
        p.add_argument("--no-markup", action="store_true", help="do not strip markdown/HTML")
        p.add_argument("--report", help="write an HTML report here")
        p.add_argument("--overlay", help="write page overlays (PNG) into this directory")
        p.add_argument("--issues-only", action="store_true")
        p.add_argument("--corrected", help="write the corrected transcription here")
        p.add_argument("--min-score", type=float, help="exit 1 below this faithfulness (default gate 0.95 with --gate)")
        p.add_argument("--gate", action="store_true", help="exit 1 unless the check passes")
        p.add_argument("--allow-critical", action="store_true", help="do not fail on critical issues alone")
        p.add_argument("--max-issues", type=int, default=25)
        p.add_argument("--detail", action="store_true", help="JSON with every span")
        p.add_argument("--quiet", "-q", action="store_true")
        p.set_defaults(func=_cmd_check)

    p = sub.add_parser("zoom", help="crop, upscale and re-read a region")
    _common(p)
    p.add_argument("--page", type=int)
    p.add_argument("--line", help="line id, e.g. p1:l4")
    p.add_argument("--query", "-q", help="zoom on the best match for this text")
    p.add_argument("--bbox", help="x0,y0,x1,y1 in page pixels (with --page)")
    p.add_argument("--scale", type=float, default=2.0)
    p.add_argument("--out", "-o", help="PNG path (default zoom.png)")
    p.set_defaults(func=_cmd_zoom)

    p = sub.add_parser("detect", help="find objects by name (needs openlens[detect])")
    _common(p)
    p.add_argument("labels", nargs="+")
    p.add_argument("--threshold", type=float, default=0.2)
    p.set_defaults(func=_cmd_detect)

    p = sub.add_parser("mcp", help="run the MCP server on stdio")
    p.set_defaults(func=_cmd_mcp)

    p = sub.add_parser("tools", help="print tool schemas (Anthropic format, or --openai)")
    p.add_argument("--openai", action="store_true")
    p.set_defaults(func=_cmd_tools)

    p = sub.add_parser("transcribe", help="transcribe with a Hugging Face model (needs openlens[hf])")
    p.add_argument("file")
    p.add_argument("--model", "-m", default="got-ocr2", help="preset or Hugging Face model id")
    p.add_argument("--device", help="cpu, cuda, mps (default: auto)")
    p.add_argument("--max-new-tokens", type=int, default=4096)
    p.add_argument("--out", "-o")
    p.set_defaults(func=_cmd_transcribe)
    return ap


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    try:
        return a.func(a)
    except SystemExit:
        raise
    except Exception as e:
        err = {"error": {"type": type(e).__name__, "message": str(e)}}
        if getattr(a, "json_out", False) or (not getattr(a, "text_out", False) and not sys.stdout.isatty()):
            print(json.dumps(err), file=sys.stderr)
        else:
            print(f"openlens: error: {type(e).__name__}: {e}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
