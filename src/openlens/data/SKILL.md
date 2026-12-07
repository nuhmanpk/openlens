---
name: openlens
description: Read PDFs and images exactly and verify claims against the page before using them. Use when answering questions about a document, extracting fields (invoices, receipts, forms, contracts, statements), quoting a document, or checking a vision model's transcription. Gives page/line/box evidence for every fact and catches changed numbers, wrong-row values and invented text.
---

# openlens: check the page before you answer

Install once: `pip install "openlens[agent]"` (PDF text layer + RapidOCR + MCP; no torch, no system packages).
Pages are 1-based. Line ids look like `p1:l4`. Boxes are `[x0, y0, x1, y1]` in page pixels.

## When to use it

- Before stating any number, amount, date, ID, name, email or URL that came from a document.
- Before saving or returning extracted JSON.
- Before quoting a document.
- When a vision model transcribed a page and the text will be used downstream.

## Workflow

1. **Read** – `openlens read FILE` (or the `read_document` tool). Cite line ids in your answer.
2. **Answer / extract** as usual.
3. **Verify** – pick one:
   - extracted values: `openlens fields FILE '{"total": "$1,250.00", "date": "2024-03-12"}'`
   - a prose answer: `openlens answer FILE "The total is $1,250.00, due in 30 days."`
   - quotes: `openlens quotes FILE "exact sentence one" "exact sentence two"`
   - a full transcription: `openlens check FILE -t transcription.md`
4. **Act on the verdict**
   - `pass` → use it. For answers, prefer the `cited` text (citations added).
   - `fix` → replace values with `page_value` (fields), `nearest` (answer claims) or `corrected_text` (transcription). Re-run the check.
   - unsure → `openlens zoom FILE --line p1:l4 -o crop.png` and look at the crop.
   - `missing` / `unsupported` with no nearest → the page does not say it. Remove it, or say it is derived (e.g. a sum you computed).

Output is JSON when piped. Exit codes: `0` pass, `1` needs fixing, `2` error (JSON on stderr).

## Many documents

- Find something across a folder: `openlens search "termination for convenience" contracts/` (files, folders, globs; `--reader pdf` skips OCR on big folders). Hits are `file:p3:l12`.
- What changed between versions: `openlens diff v1.pdf v2.pdf`. Changed numbers, dates and IDs are marked critical (`!`).
- Read several at once: `openlens read a.pdf b.png dir/`, or `--jsonl` for one line object per row.
- Screenshots: `find` results include `center` ([x, y]), a click point.

## Things to know

- Normalized values are fine: `1250` matches `$1,250.00`, `2024-03-12` matches `12 March 2024`, case and punctuation don't matter.
- Numbers, dates and IDs must match exactly otherwise; a close-but-different number is a `mismatch`, never `found`.
- A value that exists on the page but not next to its label (e.g. a subtotal given as the total) is a `mismatch`; read the `note`.
- Scanned pages are OCR'd once and cached; the first call on a scan takes ~1–2 s per page, later calls are milliseconds.
- `--pages 1,3` or `--pages 2-5` limits work on long documents. `read --max-chars N` keeps output small.

## MCP

`openlens mcp` serves the same tools over stdio: `read_document`, `find_text`, `check_fields`, `check_quotes`, `check_answer`, `check_transcription`, `search_documents`, `diff_documents`, `zoom` (returns an image), and `detect_objects` when `openlens[detect]` is installed.

Set it up in one step (shows the change; add `--write` to apply, `--project` for this repo only):

```bash
openlens setup claude-code    # MCP server + this skill
openlens setup codex          # ~/.codex/config.toml + AGENTS.md note
openlens setup cursor
openlens setup claude-desktop
```

```json
{"mcpServers": {"openlens": {"command": "openlens", "args": ["mcp"]}}}
```

Claude Code: `claude mcp add openlens -- openlens mcp`
