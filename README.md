<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/nuhmanpk/openlens/main/assets/logo-dark.svg">
    <img alt="openlens" src="https://raw.githubusercontent.com/nuhmanpk/openlens/main/assets/logo.svg" width="360">
  </picture>
</p>

<p align="center"><b>Catch what vision models make up when they read documents.</b></p>

<p align="center">
  <a href="https://github.com/nuhmanpk/openlens"><img alt="openlens" src="https://img.shields.io/badge/openlens-verify%20VLM%20OCR-C8F560?labelColor=0E1116&logo=data:image/svg%2bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjggLTEyIDEwNCAxMDQiIHJvbGU9ImltZyIgYXJpYS1sYWJlbGxlZGJ5PSJ0Ij48dGl0bGUgaWQ9InQiPm9wZW5sZW5zPC90aXRsZT48ZyBmaWxsPSJub25lIiBzdHJva2U9IiNGMEYzRjYiIHN0cm9rZS13aWR0aD0iOSI+PGNpcmNsZSBjeD0iNDUiIGN5PSI0MCIgcj0iMzAiLz48Y2lyY2xlIGN4PSI3NSIgY3k9IjQwIiByPSIzMCIvPjwvZz48cGF0aCBkPSJNNjAgMTQuMDJBMzAgMzAgMCAwIDEgNjAgNjUuOThBMzAgMzAgMCAwIDEgNjAgMTQuMDJaIiBmaWxsPSIjQzhGNTYwIi8+PC9zdmc+"></a>
  <a href="https://pypi.org/project/openlens/"><img alt="PyPI" src="https://img.shields.io/pypi/v/openlens?color=0E1116&labelColor=0E1116&label=pypi"></a>
  <a href="https://pepy.tech/projects/openlens"><img alt="Total installs" src="https://static.pepy.tech/badge/openlens"></a>
  <a href="https://pepy.tech/projects/openlens"><img alt="Monthly installs" src="https://static.pepy.tech/badge/openlens/month"></a>
  <a href="https://pypi.org/project/openlens/"><img alt="Python" src="https://img.shields.io/pypi/pyversions/openlens?labelColor=0E1116"></a>
  <a href="https://github.com/nuhmanpk/openlens/blob/main/LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-C8F560?labelColor=0E1116"></a>
  <img alt="Core dependencies: 2" src="https://img.shields.io/badge/core%20deps-2-C8F560?labelColor=0E1116">
  <a href="https://github.com/nuhmanpk/openlens/actions/workflows/publish.yml"><img alt="Publish" src="https://github.com/nuhmanpk/openlens/actions/workflows/publish.yml/badge.svg"></a>
  <a href="https://github.com/nuhmanpk/openlens/blob/main/llms.txt"><img alt="llms.txt" src="https://img.shields.io/badge/llms.txt-for%20AI%20agents-C8F560?labelColor=0E1116"></a>
</p>

---

Vision-language models (GPT, Claude, Gemini, Qwen-VL, every OCR fine-tune on Hugging Face) are now the default way to turn PDFs and scans into text. When they get it wrong, the output doesn't look wrong. They:

- **autocorrect** typos that are really on the page (`recieve` → `receive`)
- **change numbers** (`$1,250.00` → `$1,520.00`)
- **invent** plausible lines that aren't there ("Thank you for your business!")
- **drop** rows and lines without saying so

Character error rate doesn't catch this, and asking another LLM to judge repeats the same biases. **openlens** checks the model's text against the page itself, word by word, and tells you exactly what's off and where.

```python
import openlens

report = openlens.verify("invoice.pdf", vlm_output)
print(report)
```
```
faithfulness 75.0%   coverage 84.4%
  confirmed 24  normalized 0  rewritten 3  unsupported 5  omitted 5   critical issues 1
 !rewritten   '$1,520.00' (page: '$1,250.00')
 !omitted     'Please pay within 30 days.'
  unsupported 'Thank' (in place of: 'Please pay within 30 days.')
  unsupported 'you' (in place of: 'Please pay within 30 days.')
  ...
  rewritten   'Corp,' (page: 'Corporation,')
  rewritten   'receive' (page: 'recieve')
```

## Why openlens

<p align="center"><img src="https://raw.githubusercontent.com/nuhmanpk/openlens/main/assets/why-openlens.svg" alt="Why openlens: 9 scenes, 10 seconds each" width="100%"></p>

| | |
|---|---|
| **Fast** | ~2 ms per page to align. 50,000+ tokens/s on one CPU core. A text-layer PDF is checked end to end in ~15 ms per page. |
| **Light** | Core install is **2 dependencies** (`pillow`, `rapidfuzz`), about 17 MB, and imports in ~70 ms. No torch or numpy unless you want Hugging Face models. |
| **Exact** | Every verdict points to the exact characters in the model output and to a box on the page. |
| **Strict where it matters** | Numbers, dates, amounts, IDs, emails and URLs must match exactly. `1,250` vs `1,520` is never "close enough". |
| **Fair to the model** | Case, punctuation, smart quotes, ligatures, hyphenation, `can not`/`cannot`, OCR look-alikes (`0/O`, `rn/m`) and markdown/HTML formatting are not counted as errors. |
| **Layout-aware** | Tables, forms and multi-column pages match whatever order the OCR or the model used. |
| **Robust to OCR** | Disputed words get a closer, upscaled re-read of just that spot before being flagged. |
| **Multi-model** | Optional witnesses (local Hugging Face models, your API client, or saved transcripts) add cross-model agreement. |

## Install

```bash
pip install openlens                 # core: pillow + rapidfuzz
pip install "openlens[pdf]"          # + PDF support (PyMuPDF)
pip install "openlens[tesseract]"    # + Tesseract OCR for scans (also: brew/apt install tesseract)
pip install "openlens[hf]"           # + Hugging Face models (transformers, torch)
pip install "openlens[all]"
```

## What you get back

Every word of the model output gets one label. Words on the page that the model skipped are reported too.

| Label | Meaning | Counts as error |
|---|---|---|
| `confirmed` | Exactly what the page says | no |
| `normalized` | Same, up to case / punctuation / spacing / formatting / OCR look-alikes | no |
| `rewritten` | The page has something here, but the model changed it | **yes** |
| `unsupported` | Nothing on the page backs it: likely invented | **yes** |
| `omitted` | On the page, missing from the output | reported as coverage |

```python
report.score          # faithfulness, 0..1: how much of the output the page supports
report.coverage       # how much of the page made it into the output
report.issues         # every problem, critical first
report.unsupported    # just the invented parts
report.passed(0.95)   # CI gate (also fails on any changed or dropped number/date/ID)

report.to_html("report.html")      # side-by-side: highlighted text + page with boxes
report.to_json("report.json")
report.save_overlays("overlays/")  # page images with colored boxes
```

## Command line

```bash
openlens verify invoice.pdf --text vlm_output.md --report report.html
openlens verify scan.png -t out.md --reader tesseract --json - | jq .score
openlens verify contract.pdf -t out.md --min-score 0.98 -q    # exit 1 if it fails: use in CI
openlens transcribe invoice.pdf --model got-ocr2 -o out.md    # transcribe with a local HF model
```

Exit codes: `0` passed, `1` gate failed, `2` error.

## Readers: where the page evidence comes from

| `reader=` | What | Boxes | Install |
|---|---|---|---|
| `auto` (default) | PDF text layer when present, otherwise Tesseract | yes | `[pdf]`, `[tesseract]` |
| `pdf` | PDF text layer only. Exact, instant | yes | `[pdf]` |
| `tesseract` | Tesseract OCR with targeted re-reads | yes | `[tesseract]` |
| `doctr` | docTR detection + recognition | yes | `[doctr]` |
| `hf:<model>` | Any Hugging Face OCR / VLM, or a preset below | no | `[hf]` |

Or subclass `openlens.readers.Reader` to plug in anything else (cloud OCR, your own model).

## Cross-checking with other models

Disagreement between independent models is a strong error signal ([Consensus Entropy, 2025](https://arxiv.org/abs/2504.11101)). openlens can add witnesses:

```python
report = openlens.verify(
    "scan.png", vlm_output,
    witnesses=[
        "got-ocr2",                      # local Hugging Face model (preset)
        "hf:nanonets/Nanonets-OCR2-3B",  # any HF model id
        my_api_client_fn,                # any callable: image -> text
        saved_transcript,                # or a string you already have
    ],
)
```

Witnesses are used conservatively: they never overturn an exact page match, they can't vouch for a changed number, and they only rescue a word when the page reading was unsure and most witnesses agree.

Hugging Face presets: `got-ocr2` (0.56B), `xiaomi-ocr` (0.87B), `nanonets-ocr2` (3B), `chandra-ocr2`, `unlimited-ocr`, `deepseek-ocr2`. `xiaomi-ocr` and `chandra-ocr2` need transformers ≥ 5.2; `unlimited-ocr` and `deepseek-ocr2` run their own remote code and need a CUDA GPU. Tested locally: `got-ocr2` (CPU and Apple MPS) and `xiaomi-ocr` (MPS).

## Benchmarks

Synthetic but hard: invoices, two-column papers, insurance forms and financial statements, rendered to PDF. Each comes with a simulated VLM transcription that has the errors real models make planted in it at known positions: autocorrected typos, changed digits, invented sentences, substituted words, dropped lines and rows. Cosmetic changes and markdown formatting are mixed in and must *not* be flagged. Reproduce with `python bench/run.py` and `python bench/compare.py`.

**openlens alone**

| Mode | Precision | Recall | F1 | False-positive rate | Align speed |
|---|---|---|---|---|---|
| PDF text layer | 1.000 | 1.000 | 1.000 | 0.00% | ~2 ms/page |
| Degraded scan + Tesseract | 1.000 | 0.995 | 0.998 | 0.00% | ~2 ms/page (+OCR) |
| Heavily degraded scan | 0.914 | 1.000 | 0.955 | 0.67% | ~4 ms/page (+OCR) |

**Compared with other tools** (same tokens, same evidence, same ground truth)

*PDF text layer* (24 pages)

| Tool | Precision | Recall | F1 | False positives | Autocorrect caught | Changed numbers caught | ms/page |
|---|---|---|---|---|---|---|---|
| **openlens** | **1.000** | **1.000** | **1.000** | **0.00%** | **100%** | **100%** | 14.6 ¹ |
| [paperpin](https://github.com/Rjabov/paperpin) | 0.702 | 0.777 | 0.737 | 2.65% | 61% | 97% | 128.6 |
| [llmground](https://pypi.org/project/llmground/) | 1.000 | 0.735 | 0.847 | 0.00% | 62% | 89% | 21.6 |
| difflib word diff | 0.977 | 1.000 | 0.989 | 0.19% | 100% | 100% | 0.2 |
| [jiwer](https://github.com/jitsi/jiwer) alignment | 0.977 | 1.000 | 0.989 | 0.19% | 100% | 100% | 0.3 |
| "word appears on page" | 1.000 | 0.781 | 0.877 | 0.00% | 62% | 97% | 0.1 |

*Degraded scans read with Tesseract* (24 pages): the realistic case

| Tool | Precision | Recall | F1 | False positives | Autocorrect caught | Changed numbers caught |
|---|---|---|---|---|---|---|
| **openlens** | **1.000** | **0.995** | **0.998** | **0.00%** | **99%** | **100%** |
| paperpin ² | 0.091 | 0.680 | 0.161 | 35.36% | 36% | 100% |
| llmground | 0.952 | 0.735 | 0.829 | 0.30% | 62% | 89% |
| difflib word diff | 0.501 | 1.000 | 0.668 | 7.98% | 100% | 100% |
| jiwer alignment | 0.408 | 1.000 | 0.580 | 11.63% | 100% | 100% |
| "word appears on page" | 0.758 | 0.786 | 0.772 | 2.01% | 63% | 97% |

¹ openlens times include loading and rendering the PDF; alignment alone is ~2 ms/page. Baselines were timed on pre-extracted words. On scans, all tools get the same Tesseract words; openlens also re-reads disputed spots. Measured on an Apple Silicon laptop, one process.

² paperpin uses its own OCR backend (RapidOCR) and took ~145 s per page with one field per word, so it was run on a 4-page sample.

On scans, plain diffs flag 8–12% of correct words, because OCR noise and table reading order look like errors to them. openlens tells OCR noise apart from model changes, so it keeps precision at 1.000.

paperpin and llmground are built to check extracted *fields*, so each output word is passed to them as a field. That's the only way they can check a transcript. They look for a value *anywhere* on the page, so an autocorrected word that appears elsewhere passes. `difflib` and `jiwer` diffs do well on clean, in-order text, but they flag reordered columns and give no labels, no evidence, no critical-value handling and no page locations.

## Recipes

**Gate a document pipeline in CI**
```bash
openlens verify $PDF --text $VLM_OUT --min-score 0.97 --json report.json -q || exit 1
```

**Send only doubtful pages to a human**
```python
for page, score in report.page_scores().items():
    if score < 0.95:
        send_to_review(page, [s for s in report.issues if s.page == page])
```

**Pick the most faithful model for your documents**
```python
for model in ["got-ocr2", "xiaomi-ocr", "nanonets-ocr2"]:
    text = openlens.readers.hf.HFTranscriber(model)(page_image)
    print(model, openlens.verify(page_image, text).score)
```

**Compare with a trusted transcription (no OCR)**
```python
openlens.verify_text(vlm_output, reference=known_good_text)
```

## For AI agents

- **Using openlens?** Read [`llms.txt`](https://github.com/nuhmanpk/openlens/blob/main/llms.txt) (summary) and [`llms-full.txt`](https://github.com/nuhmanpk/openlens/blob/main/llms-full.txt) (complete API, CLI, JSON schema and recipes).
- **Working on this repo?** Read [`AGENTS.md`](https://github.com/nuhmanpk/openlens/blob/main/AGENTS.md).

## How it works

<p align="center"><img src="https://raw.githubusercontent.com/nuhmanpk/openlens/main/assets/how-it-works.svg" alt="How openlens works: 9 scenes, 10 seconds each" width="100%"></p>

Read the page → break both texts into words → align (diff, moved blocks, layout, DP) → judge each pair → re-read doubtful spots → reassemble the report.

## License

MIT © 2023-2026 Nuhman Pk
