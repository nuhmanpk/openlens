<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/nuhmanpk/openlens/main/assets/logo-dark.svg">
    <img alt="openlens" src="https://raw.githubusercontent.com/nuhmanpk/openlens/main/assets/logo.svg" width="360">
  </picture>
</p>

<p align="center"><b>Grounded document vision for AI agents.</b><br>Read PDFs and images exactly. Check every number, quote and answer against the page.</p>

<p align="center">
  <a href="https://github.com/nuhmanpk/openlens"><img alt="openlens" src="https://img.shields.io/badge/openlens-grounded%20vision%20for%20agents-C8F560?labelColor=0E1116&logo=data:image/svg%2bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjggLTEyIDEwNCAxMDQiIHJvbGU9ImltZyIgYXJpYS1sYWJlbGxlZGJ5PSJ0Ij48dGl0bGUgaWQ9InQiPm9wZW5sZW5zPC90aXRsZT48ZyBmaWxsPSJub25lIiBzdHJva2U9IiNGMEYzRjYiIHN0cm9rZS13aWR0aD0iOSI+PGNpcmNsZSBjeD0iNDUiIGN5PSI0MCIgcj0iMzAiLz48Y2lyY2xlIGN4PSI3NSIgY3k9IjQwIiByPSIzMCIvPjwvZz48cGF0aCBkPSJNNjAgMTQuMDJBMzAgMzAgMCAwIDEgNjAgNjUuOThBMzAgMzAgMCAwIDEgNjAgMTQuMDJaIiBmaWxsPSIjQzhGNTYwIi8+PC9zdmc+"></a>
  <a href="https://pypi.org/project/openlens/"><img alt="PyPI" src="https://img.shields.io/pypi/v/openlens?color=0E1116&labelColor=0E1116&label=pypi"></a>
  <a href="https://pepy.tech/projects/openlens"><img alt="Total installs" src="https://static.pepy.tech/badge/openlens"></a>
  <a href="https://pepy.tech/projects/openlens"><img alt="Monthly installs" src="https://static.pepy.tech/badge/openlens/month"></a>
  <a href="https://pypi.org/project/openlens/"><img alt="Python" src="https://img.shields.io/pypi/pyversions/openlens?labelColor=0E1116"></a>
  <a href="https://github.com/nuhmanpk/openlens/blob/main/LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-C8F560?labelColor=0E1116"></a>
  <img alt="Core dependencies: 2" src="https://img.shields.io/badge/core%20deps-2-C8F560?labelColor=0E1116">
  <a href="https://github.com/nuhmanpk/openlens/actions/workflows/publish.yml"><img alt="Publish" src="https://github.com/nuhmanpk/openlens/actions/workflows/publish.yml/badge.svg"></a>
  <a href="#mcp-server"><img alt="MCP server" src="https://img.shields.io/badge/MCP-server-C8F560?labelColor=0E1116"></a>
  <a href="https://github.com/nuhmanpk/openlens/blob/main/llms.txt"><img alt="llms.txt" src="https://img.shields.io/badge/llms.txt-for%20AI%20agents-C8F560?labelColor=0E1116"></a>
</p>

---

Agents read documents all day: invoices, contracts, statements, forms, scans. When they get a detail wrong, nothing looks wrong. The total is off by a transposed digit. The date comes from the wrong row. A quote is "close enough". A sentence is invented.

**openlens is the open, local "lens" an agent looks through.** It reads the page exactly (PDF text layer, or OCR for scans), gives every line a citable id like `p1:l19`, finds where things are, and checks what the agent says against the page *before* the agent says it. Every answer points to a page, a line and a pixel box.

<p align="center"><img src="https://raw.githubusercontent.com/nuhmanpk/openlens/main/assets/agent-loop.svg" alt="The agent extracts a value, openlens checks it against the page and returns fix: page says $3,750.00 at p1:l19, the agent corrects it and the check passes" width="100%"></p>

```bash
pip install "openlens[agent]"     # PDF text layer + RapidOCR (no torch) + MCP server
```

```python
import openlens

doc = openlens.open("invoice.pdf")
print(doc.read())                    # [p1:l18] Total due:   [p1:l19] $3,750.00 ...

r = doc.check_fields({"invoice_number": "INV-2024-0042", "date": "2024-03-12", "total": "$3,570.00"})
print(r)
```
```
fix   found 2  mismatch 1  missing 0
  ok        invoice_number = 'INV-2024-0042' [p1:l2]
  ok        date = '2024-03-12' [p1:l4]
  MISMATCH  total = '$3,570.00', page says '$3,750.00' [p1:l19]
            next to the 'Total' label
```

`2024-03-12` was written `12 March 2024` on the page; that is the same date, so it passes. The total had two digits swapped; that is a different number, so it fails, and openlens tells you what the page says and where.

## Why openlens

<p align="center"><img src="https://raw.githubusercontent.com/nuhmanpk/openlens/main/assets/why-openlens.svg" alt="Without openlens the agent ships $3,570.00; with openlens check_fields returns fix and the agent ships $3,750.00 cited at p1:l19. Benchmarks: 99.1% vs 51.5% field accuracy on text PDFs, precision and recall 1.000 vs 0.715 / 0.740, normalized values 100% vs 0-47%, wrong-row swaps 100% vs 0%, scans 98.9% / 98.6%; about 3 ms to open and read, 2 ms per check, 18x smaller agent output, 2 dependencies" width="100%"></p>

| | |
|---|---|
| **Built for agents** | One tool set, four ways in: Python, CLI (JSON when piped, exit codes 0/1/2), JSON-schema tools for any LLM API, and an MCP server. Results are compact, with a `verdict` (`pass` / `fix` / `reject`) and the fix. |
| **Grounded** | Every match, field, claim and word comes with page, line id and box. `zoom` crops and re-reads any of them. |
| **Strict where it matters** | Numbers, dates, amounts, IDs, emails and URLs must match exactly. `$3,750.00` vs `$3,570.00` is never "close enough". |
| **Fair where it doesn't** | `1250` = `$1,250.00`, `2024-03-12` = `12 March 2024`, case, punctuation, line breaks, markdown and OCR look-alikes are not errors. |
| **Label-aware** | A value that is on the page but not next to its label (the subtotal given as the total) is caught as a mismatch. |
| **Light and fast** | Core is 2 dependencies (`pillow`, `rapidfuzz`), imports in under 100 ms. Text-layer PDFs never get rasterized; a field check on an open document takes about a millisecond. Scans use RapidOCR on ONNX: no torch, no system packages, works offline. |
| **Local** | Nothing leaves your machine. No API keys. |

## The tools

<p align="center"><img src="https://raw.githubusercontent.com/nuhmanpk/openlens/main/assets/tools.svg" alt="The eight openlens tools with example inputs and outputs" width="100%"></p>

| Tool | Python | CLI | What you get |
|---|---|---|---|
| `read_document` | `doc.read()` | `openlens read f.pdf` | Page text, line by line, with ids (`[p1:l4] ...`) and boxes |
| `find_text` | `doc.find("Total due")` | `openlens find f.pdf "Total due"` | Where it is: page, line, box, score; flags a number that differs |
| `check_fields` | `doc.check_fields({...})` | `openlens fields f.pdf data.json` | Per field: `found` / `mismatch` (with `page_value`) / `missing` |
| `check_quotes` | `doc.check_quotes([...])` | `openlens quotes f.pdf "..."` | `verbatim` / `close` (with a word diff) / `absent` |
| `check_answer` | `doc.ground(answer)` | `openlens answer f.pdf answer.md` | Each number, date, ID, email, URL and quote in a prose answer, supported or not, plus the answer with `[p1:l4]` citations |
| `check_transcription` | `doc.check(text)` | `openlens check f.pdf -t vlm.md` | Word labels (`rewritten`, `unsupported`, `omitted`), faithfulness score, fixes and `corrected_text` |
| `search_documents` | `openlens.search(["contracts/"], "net 30")` | `openlens search "net 30" contracts/` | grep for PDFs and images: file, page, line, box for every hit across a folder |
| `diff_documents` | `openlens.diff("v1.pdf", "v2.pdf")` | `openlens diff v1.pdf v2.pdf` | Changed / added / removed lines with ids on both sides; changed numbers, dates, IDs marked critical |
| `zoom` | `doc.zoom(line="p1:l19")` | `openlens zoom f.pdf --line p1:l19` | Upscaled crop image + the text in it (re-read by OCR on scans) |
| `detect_objects` | `doc.detect(["signature"])` | `openlens detect f.png signature` | Boxes for named objects (`openlens[detect]`, OWLv2) |

### Check an answer before sending it

```python
g = doc.ground('Invoice INV-2024-0042 totals $3,570.00 and says "please pay within 30 days".')
g.verdict      # 'fix'
g.feedback()   # "Unsupported: '$3,570.00' is not on the page (closest: '$3,750.00' at p1:l17). ..."
g.cited()      # 'Invoice INV-2024-0042 [p1:l2] totals $3,570.00 and says "please pay within 30 days" [p1:l20].'
```

### Check and repair a vision model's transcription

```python
report = doc.check(vlm_markdown)        # markdown / HTML ok
report.verdict()                        # 'pass' | 'fix' | 'reject'
report.to_agent()                       # compact JSON: worst issues first, each with page evidence and a fix
report.corrected_text()                 # changed words restored from the page, invented ones removed
report.to_html("report.html")           # side-by-side view for humans
```

| Label | Meaning |
|---|---|
| `confirmed` | Exactly what the page says |
| `normalized` | Same, up to case / punctuation / spacing / formatting / OCR look-alikes |
| `rewritten` | The page has something here, but the text was changed |
| `unsupported` | Nothing on the page backs it: likely invented |
| `omitted` | On the page, missing from the output |

## Use it from an agent

### One-step setup for coding agents

```bash
pip install "openlens[agent]"
openlens setup claude-code --write      # MCP server + agent skill (user scope; --project for this repo)
openlens setup codex --write            # ~/.codex/config.toml + an AGENTS.md note
openlens setup cursor --write
openlens setup claude-desktop --write
```

Without `--write` it only shows what it would change. Existing config is merged, never replaced.

Coding agents work in the shell, so every tool is also a command that prints JSON when piped:

```bash
openlens search "termination for convenience" contracts/    # grep for PDFs and scans
openlens diff contract_v1.pdf contract_v2.pdf               # what changed, numbers flagged
openlens read docs/ --jsonl --pages 1-2                     # many documents, one JSON line per text line
openlens find screenshot.png "Submit"                       # box + center click point
```

### MCP server

```bash
pip install "openlens[agent]"
claude mcp add openlens -- openlens mcp        # Claude Code
```

Any other MCP client:

```json
{"mcpServers": {"openlens": {"command": "openlens", "args": ["mcp"]}}}
```

Documents stay open between calls, so the second question about a scan costs milliseconds, not another OCR pass.

### Any LLM API (tool use)

```python
from openlens import tools

tools.anthropic()            # tool definitions for the Anthropic Messages API
tools.openai()               # ... for OpenAI-compatible chat APIs
tools.call(name, args)       # run a tool call; returns a JSON-safe dict (errors as {"error": ...})
```

[`examples/claude_agent.py`](examples/claude_agent.py) is a complete Claude agent that reads, answers with citations, checks itself and corrects.

### CLI and shell agents

```bash
openlens fields invoice.pdf '{"total": "$3,570.00"}'    # JSON when piped; exit 1 = needs fixing
openlens answer invoice.pdf draft.md --plain
openlens check scan.png -t vlm.md --gate --corrected fixed.md
```

### Agent skill

[`skills/openlens/SKILL.md`](skills/openlens/SKILL.md) tells an agent when to verify and how to act on each verdict. Drop it into your agent's skills folder.

## Install

```bash
pip install openlens                 # core: pillow + rapidfuzz (images you OCR elsewhere, reference text)
pip install "openlens[pdf]"          # + PDF text layer (PyMuPDF)
pip install "openlens[ocr]"          # + RapidOCR on ONNX Runtime: scans and photos, no torch
pip install "openlens[mcp]"          # + MCP server
pip install "openlens[agent]"        # pdf + ocr + mcp: the recommended install
pip install "openlens[tesseract]"    # Tesseract instead (also: brew/apt install tesseract)
pip install "openlens[detect]"       # open-vocabulary object detection (transformers, torch)
pip install "openlens[hf]"           # Hugging Face OCR/VLM readers and witnesses
```

`reader="auto"` uses the PDF text layer when a page has one (exact, instant), otherwise the best OCR installed: RapidOCR, then Tesseract.

## Benchmarks

Synthetic invoices, receipts and claim forms with planted agent mistakes and exact ground truth ([`bench/agent.py`](bench/agent.py)). The baseline is what most agent pipelines do today: "is the value a substring of the page text?"

**Checking extracted fields** (60 documents, 1,620 cases, PDF text layer):

| Case | openlens | substring baseline |
|---|---|---|
| Exact copy of the page value | 100% | 100% |
| Same value, normalized (`1250`, `2024-03-12`, case) | 100% | 0–47% for dates and money |
| Wrong digit, transposed digits, date off by a day, ID digit | 100% | 0% |
| Right value, wrong row (subtotal as total, tax ← shipping, due date ← invoice date) | 100% | 0% |
| **Error detection: precision / recall** | **1.000 / 1.000** | 0.715 / 0.740 (206 false alarms) |

Scanned and degraded pages: 98.9% field accuracy with RapidOCR and 98.6% with Tesseract (precision 1.000, recall 0.992). `check_answer` catches every planted wrong number, date and ID (precision and recall 1.000 on text-layer pages) without flagging true claims.

**Speed**, measured on one laptop CPU core, warm document:

| Call | Time |
|---|---|
| `open` + `read` a text-layer PDF page | 3 ms |
| `check_fields`, ~10 fields | 2 ms |
| `check_answer` | 2 ms |
| First OCR of a scanned page (RapidOCR / Tesseract) | ~1.5 s / ~0.5 s, then cached |

**Context size**: `to_agent()` is 3× smaller than the full JSON for field checks and 18× smaller for a full-page transcription check (~310 tokens instead of ~5,500).

The transcription check ([`bench/run.py`](bench/run.py)) flags planted VLM errors with precision 1.000 / recall 1.000 and 0 false positives on 2,220 faithful words (text layer), and recall 0.994 on degraded scans with Tesseract.

## How it works

<p align="center"><img src="https://raw.githubusercontent.com/nuhmanpk/openlens/main/assets/how-it-works.svg" alt="How openlens works: open a PDF or image, read each page from the text layer or OCR into words and lines with ids, search with exact numbers and value equivalence, run check_fields, check_quotes, check_answer or check_transcription, and return a pass, fix or reject verdict with page, line and box" width="100%"></p>

Each page is read once, lazily: from the PDF text layer when it has one, otherwise with OCR, into words with boxes and confidence, grouped into lines with stable ids (`p1:l19`). Search is fuzzy for noisy text but exact for numbers, dates and IDs, treats equivalent values as equal, and knows which value sits next to which label. Every check returns a verdict, the evidence (page, line, box) and a fix. For transcriptions, the aligner anchors what was copied faithfully, finds blocks moved by layout, aligns the rest with dynamic programming, and re-reads disputed spots before flagging them; optional witnesses add cross-model agreement. Details: [llms-full.txt](llms-full.txt).

## Docs

- [llms.txt](llms.txt): short overview for agents
- [llms-full.txt](llms-full.txt): full reference (every tool, parameter, JSON key, CLI flag)
- [AGENTS.md](AGENTS.md): for agents and people working on this repository

## License

MIT
