"""Check what any model extracted before you save it. No LLM needed to run this.

    pip install "openlens[pdf,ocr]"
    python examples/verify_extraction.py invoice.pdf extracted.json
"""

import json
import sys

import openlens

doc = openlens.open(sys.argv[1])
extracted = json.load(open(sys.argv[2], encoding="utf-8"))

report = doc.check_fields(extracted)
print(report.summary())

if report.verdict == "pass":
    print("\nall fields are on the page")
else:
    # mismatches replaced by what the page says; missing fields need a human or a re-extract
    print("\ncorrected:", json.dumps(report.corrected(), indent=2))
    for f in report.issues:
        if f.status == "mismatch":
            doc.zoom(f.page, f.bbox).image.save(f"check-{f.key.replace('.', '_')}.png")
