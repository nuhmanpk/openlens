"""Check a vision model's transcription of a page and repair it.

    pip install "openlens[pdf,ocr]"
    python examples/vlm_transcription.py scan.png vlm_output.md
"""

import sys

import openlens

doc = openlens.open(sys.argv[1])
vlm_text = open(sys.argv[2], encoding="utf-8").read()

report = doc.check(vlm_text)
print(report.summary())
print("\nverdict:", report.verdict())
if report.verdict() != "pass":
    print("feedback for a re-try prompt:\n ", report.feedback())
    open("corrected.md", "w", encoding="utf-8").write(report.corrected_text())
    report.to_html("report.html")
    print("wrote corrected.md and report.html")
