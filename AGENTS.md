# AGENTS.md

These instructions are for AI coding agents working **on** this repository. If you only want to **use** the openlens package, read [llms.txt](llms.txt) (overview) and [llms-full.txt](llms-full.txt) (full API, CLI and JSON reference) instead.

## Rules

- **Do not run `git commit`** (or `git add`, `git rm`, `git push`). Leave changes in the working tree; the maintainer reviews and commits.
- Do not change the version in `pyproject.toml` unless you are asked to. Any version bump that lands on `main` publishes to PyPI (see Release).
- Keep `llms.txt`, `llms-full.txt` and this file in sync with the code whenever you change public behaviour (parameters, labels, reasons, CLI flags, JSON keys, readers, presets).

## Purpose

openlens is grounded document vision for AI agents. An agent (or any program) opens a PDF or image, reads its text with citable line ids, finds where things are, and checks what it or a vision model says against the page: extracted fields, quotes, free-text answers and full transcriptions. Every result carries page evidence (page, line id, pixel box) and a verdict (`pass` / `fix` / `reject`) an agent can branch on. The same tools are exposed as a Python API (`openlens.open` -> `Doc`), a CLI, JSON-schema tools (`openlens.tools`) and an MCP server (`openlens mcp`).

## Layout

```
src/openlens/
  __init__.py      public API: open, Doc, verify, verify_text, Report, result types, tools, __version__
  doc.py           Doc: open/cache, lazy per-page reading, read/find/check_fields/check_quotes/ground/check/zoom/detect
  evidence.py      PageIndex (words, lines with ids p1:l4), Match, Reading, search() (windowed fuzzy find)
  fields.py        check_fields: flatten JSON, value search, label-aware lookup ("value next to its label"), FieldsReport
  ground.py        check_quotes (QuotesReport) and ground (claim extraction from prose, GroundReport, cited())
  values.py        number/date parsing and equivalence ("$1,250.00" == "1250", "12 March 2024" == "2024-03-12")
  tools.py         tool JSON schemas (TOOLS), anthropic()/openai() formats, call() dispatcher; errors returned, not raised
  mcp_server.py    MCP server over tools.py (mcp>=2 MCPServer, falls back to mcp 1.x FastMCP)
  search.py        search(): find a phrase across files / folders / globs (expand(), per-file errors collected)
  diff.py          diff(): line-level comparison of two documents, word edits, critical changes
  setup_agents.py  `openlens setup <agent>`: MCP config + skill for claude-code, codex, cursor, claude-desktop (dry run unless write)
  data/SKILL.md    packaged copy of skills/openlens/SKILL.md (a test keeps them identical)
  __main__.py      `python -m openlens`
  detect.py        open-vocabulary detection (OWLv2 via transformers, or any callable)
  api.py           verify() / verify_text() / verify_pages(): align -> recheck -> witnesses -> Report
  document.py      load PDFs (PyMuPDF, lazy page render), images, bytes, PIL images into Page objects
  text.py          tokenization with offsets, markdown/HTML blanking, normalization, critical-token and OCR-confusable keys
  align.py         the aligner: anchors, moved blocks, spatial (layout) passes, gap DP, per-pair labelling
  recheck.py       targeted re-read of unsupported tokens via Reader.read_region
  consensus.py     witnesses: support per token, rescue/dispute rules
  report.py        Report: score, coverage, issues, verdict/fixes/corrected_text/feedback/to_agent, JSON, overlays
  html_report.py   self-contained HTML report
  types.py         Label, Word, Token, Span, Page (lazy image), FAITHFUL
  cli.py           read / search / diff / setup / find / fields / quotes / answer / check (alias verify) / zoom / detect / mcp / tools / transcribe
  readers/         base.py (Reader), pdf.py, rapidocr.py, tesseract.py, doctr.py, hf.py, __init__.py (AutoReader, default_ocr, get_reader)
tests/             test_align.py (pure alignment), test_documents.py (PDF/OCR/witness/CLI), test_hf.py, test_agent.py (agent surface)
bench/             synth.py, run.py, compare.py (transcription check); agent.py (fields / quotes / answers)
examples/          claude_agent.py (Claude tool-use loop), verify_extraction.py, vlm_transcription.py
skills/openlens/   SKILL.md: agent skill telling agents when and how to verify
assets/            README images; assets/src/*.py generate the SVGs (logo files are fixed: do not regenerate)
.github/workflows/publish.yml   PyPI release on version change
```

## Setup

```bash
uv venv .venv && uv pip install -e ".[dev]"
```

The `dev` extra installs pytest, pymupdf and pytesseract. OCR tests and `bench/run.py --ocr` also need the `tesseract` binary on PATH (`brew install tesseract` / `apt install tesseract-ocr`). For the RapidOCR reader and the MCP server test, also `uv pip install -e ".[ocr,mcp]"`. HF and docTR extras are not needed for tests.

## Tests

```bash
.venv/bin/python -m pytest -q
```

- Tests run locally only. **There is no test CI**; the only workflow is the publisher. Run the full suite yourself before handing off.
- `test_documents.py` skips itself if pymupdf is missing. The Tesseract test skips if the binary is missing.
- Tests must not download models or need a network or GPU.
- Add a test for every behaviour change. Pure alignment cases go in `test_align.py`, using `verify_text` or `align` directly.

## Benchmarks

```bash
.venv/bin/python bench/run.py --n 10                 # text-layer PDFs (exact evidence)
.venv/bin/python bench/run.py --n 10 --ocr           # also degraded scans + Tesseract
.venv/bin/python bench/run.py --n 10 --examples      # print false-positive / false-negative examples
.venv/bin/python bench/run.py --n 3 --html out/      # keep HTML reports
.venv/bin/python bench/compare.py --n 6 [--ocr] [--tools openlens,difflib,...]
.venv/bin/python bench/agent.py --n 60                       # fields / quotes / answers, text layer
.venv/bin/python bench/agent.py --n 10 --ocr [--ocr-reader tesseract] [--examples]
```

Run `bench/agent.py` before and after changes to `fields.py`, `ground.py`, `evidence.py`, `values.py` or OCR word splitting in `text.py`. Field error detection should stay at precision 1.000 on the text layer.

`--n` is documents per template. Run `bench/run.py` before and after changes to `align.py`, `text.py`, `recheck.py` or `consensus.py`, and report both numbers. The text-layer mode should stay at or near zero false positives. A change that adds recall at the cost of false positives on faithful tokens needs explicit justification.

## Design invariants

1. **Core dependencies stay `pillow` + `rapidfuzz`.** Anything else goes into an optional extra in `pyproject.toml`.
2. **Heavy imports are lazy.** Import pymupdf, pytesseract, doctr, transformers, torch and numpy inside the function or `__init__` that needs them, and raise `ImportError` with the `pip install 'openlens[extra]'` hint. `import openlens` must work with only the core dependencies.
3. **`Span.start` / `Span.end` always index the original model text** (`Report.text`; for per-page input, the `"\n\n"`-joined pages). Markup is blanked with equal-length spaces (`strip_markup` asserts the length is unchanged), and per-page tokens are shifted by page offsets. Never tokenize a modified copy without mapping offsets back.
4. **Witnesses never overturn an exact page match.** `consensus.apply` leaves confirmed tokens alone, never rescues `critical_mismatch`, and only rescues when the reader was unsure (`no_evidence` or `reader_conf < 0.6`) and 2 or more witnesses agree at >= 2/3.
5. **Critical tokens are never fuzzy-accepted.** Numbers, dates, amounts, IDs, emails and URLs (`text.is_critical`) are never accepted on similarity; they need an identical `critical_key`. The one deliberate exception in `align._label_pair` is OCR-confusable folding (`0/O`, `1/l`, `5/S`, `8/B`, ...). It applies only when the reader conf is < 0.6 for critical tokens (< 0.93 for other words) and the two sides are not both purely numeric (for example, OCR read `l250` for `1250`). `recheck` never uses confusable folding for critical tokens. Do not widen this.
6. **Pages are 1-based in every public argument and every serialized output** (`Doc` methods, tools, CLI, `to_dict`/`to_agent`). `Page.index` and `Span.page` are the 0-based internals; convert at the boundary. Line ids are `p{page}:l{n}`, 1-based, in reader order, and must stay stable for a given document and reader.
7. **Agent results are compact and actionable.** Every check result has `verdict`, `to_dict()` (everything) and `to_agent()` (verdict, counts, only the problems, each with page evidence and what to do). Tool handlers in `tools.py` return errors as `{"error": {...}}`; they never raise to the caller. Keep tool names, argument names and result keys stable: they are a public contract for agents.
8. **`setup` never writes without `--write`/`write=True`**, merges into existing config, and never overwrites an existing `openlens` entry. Tests must use a temporary home, never the real one.
9. **Nothing rasterizes or OCRs before it must.** PDF pages render lazily (`Page.image`), `Doc` reads pages on first use, and `openlens.open` caches documents by file identity. Text-layer work must not touch pixels.
10. Output spans keep candidate order and are followed by omitted spans in page order. Span keys in `Span.to_dict` and `Report.to_dict` are a public JSON contract: add keys, don't rename or remove them.
11. Reader confidence scales penalties (`report._penalty`). Readers must report honest `conf` values in [0, 1].

## Adding a reader

1. Create `src/openlens/readers/<name>.py` with a `Reader` subclass. Set `name`. Implement `read(page) -> list[Word]`, returning words with `bbox` in page-image pixels (`page.image` is PIL RGB), `conf` in [0, 1], `page=page.index`, and a per-line `line` id.
2. Optional: set `can_reread = True` and implement `read_region(page, bbox) -> str` to take part in `recheck`.
3. Import heavy dependencies inside `__init__`/`read`, and raise `ImportError` with the extra name.
4. Register the spec in `readers/__init__.py:get_reader` behind a lazy import. Update the module docstring there, the `--reader` help in `cli.py`, and the error message listing the specs.
5. Add an extra in `pyproject.toml` (and to `all` if appropriate).
6. Add a test that skips when the dependency is absent (`pytest.importorskip`).
7. Document it in `llms-full.txt` (readers table, install table) and `llms.txt` (install list).

New HF presets go in `readers/hf.py:PRESETS` (`{"model": id, "trust_remote_code": bool}`) and in the presets table in `llms-full.txt`.

## Release

- The version lives **only** in `pyproject.toml` (`[project].version`). `openlens.__version__` reads the installed package metadata.
- A push to `main` that touches `pyproject.toml` runs `.github/workflows/publish.yml`. The workflow can also be triggered manually. It reads the version, checks `https://pypi.org/pypi/openlens/<version>/json`, and if that version is not on PyPI, it builds the sdist and wheel, runs `twine check` and uploads with `secrets.TWINE_TOKEN`. Versions that already exist are skipped.
- So to release, bump the version in `pyproject.toml`; the maintainer commits and pushes to `main`. Never reuse a version number.
- `pyproject.toml` sets `readme = "README.md"`, so README.md is the PyPI page.

## Known issues

- Callable witnesses receive `None` as the image in reference-only runs (`source=None`). Pass transcripts instead in that case.
- `check_fields` and `ground` match values, not meaning: a value the agent computed (a sum, a converted unit) is reported `missing`/`unsupported` by design. Agents are told to label derived values.
- `find` scores word windows of the query length +-10%; quotes whose page text has many inserted or dropped words can score below threshold and come back `absent`.
