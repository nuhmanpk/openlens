import json
import shutil

import pytest

import openlens
from openlens import Label
from openlens.cli import main

fitz = pytest.importorskip("pymupdf")


def make_pdf(lines):
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    y = 72
    for ln in lines:
        page.insert_text((72, y), ln, fontsize=12, fontname="helv")
        y += 22
    return doc.tobytes()


PAGE = ["INVOICE INV-2024-0042", "Date: 12 March 2024", "Total due: $3,750.00", "Please pay within 30 days."]


def test_pdf_text_layer():
    pdf = make_pdf(PAGE)
    out = "INVOICE INV-2024-0042\nDate: 12 March 2024\nTotal due: $3,570.00\nThank you!"
    r = openlens.verify(pdf, out, reader="pdf")
    assert r.reader == "pdf"
    by = {s.text: s for s in r.output_spans}
    assert by["$3,570.00"].label is Label.REWRITTEN and by["$3,570.00"].critical
    assert by["$3,570.00"].bbox is not None
    assert by["Thank"].label is Label.UNSUPPORTED
    assert any("30 days" in s.text for s in r.omitted)


def test_per_page_text_and_reports(tmp_path):
    pdf = make_pdf(PAGE)
    r = openlens.verify(pdf, ["\n".join(PAGE)], reader="pdf")
    assert r.score == 1.0
    html = r.to_html(tmp_path / "r.html")
    assert "openlens" in html and "<svg" in html
    d = json.loads(r.to_json(tmp_path / "r.json"))
    assert d["score"] == 1.0 and d["counts"]["confirmed"] > 0
    files = r.save_overlays(tmp_path / "ov")
    assert files and files[0].exists()


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")
def test_tesseract_on_rendered_image():
    pdf = make_pdf(PAGE)
    from openlens.document import load

    img = load(pdf)[0].image
    r = openlens.verify(img, "\n".join(PAGE), reader="tesseract")
    assert r.score > 0.95, r.summary()


def test_witnesses_rescue_and_dispute():
    page = "The quick brown fox jumps"
    # reader saw nothing for "lazy"; two witnesses agree it's there -> no_evidence + consensus
    r = openlens.verify(None, "The quick brown lazy fox jumps", reference=page,
                        witnesses=["The quick brown lazy fox jumps", "The quick brown lazy fox jumps"])
    s = next(s for s in r.output_spans if s.text == "lazy")
    assert s.support == 1.0 and s.label is Label.NORMALIZED and s.reason == "consensus_rescue"


def test_witness_callable():
    calls = []

    def fake_model(image):
        calls.append(image)
        return "hello world"

    pdf = make_pdf(["hello world"])
    r = openlens.verify(pdf, "hello world", reader="pdf", witnesses=[fake_model])
    assert calls and all(s.support == 1.0 for s in r.output_spans)


def test_cli_verify(tmp_path, capsys):
    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(make_pdf(PAGE))
    out = tmp_path / "out.md"
    out.write_text("\n".join(PAGE).replace("$3,750.00", "$3,705.00"))
    code = main(["verify", str(pdf), "--text", str(out), "--reader", "pdf", "--min-score", "0.5",
                 "--plain", "--report", str(tmp_path / "r.html")])
    assert code == 1  # critical number change fails the gate
    printed = capsys.readouterr().out
    assert "$3,705.00" in printed and "faithfulness" in printed
    assert (tmp_path / "r.html").exists()
    code = main(["check", str(pdf), "-t", str(out), "--reader", "pdf", "--gate", "--json",
                 "--corrected", str(tmp_path / "fixed.md")])
    assert code == 1
    data = json.loads(capsys.readouterr().out)
    assert data["verdict"] == "fix" and data["issues"][0]["fix"]["text"] == "$3,750.00"
    assert "$3,750.00" in (tmp_path / "fixed.md").read_text()
    code = main(["verify", str(pdf), "--text", "\n".join(PAGE), "--reader", "pdf", "--min-score", "0.9", "-q"])
    assert code == 0
