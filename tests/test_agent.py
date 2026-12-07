"""The agent surface: Doc, find, check_fields, check_quotes, ground, fixes, tools, CLI, MCP."""

import json

import pytest

import openlens
from openlens import tools
from openlens.cli import main
from openlens.values import equivalent, kind, parse_dates, parse_number

fitz = pytest.importorskip("pymupdf")

ROWS = [
    (72, 72, "ACME Corporation"),
    (72, 94, "INVOICE INV-2024-0042"),
    (72, 130, "Invoice date:"),
    (200, 130, "12 March 2024"),
    (72, 152, "Bill to:"),
    (200, 152, "Jane Doe, 4 Elm Street"),
    (72, 200, "Item"),
    (300, 200, "Qty"),
    (400, 200, "Amount"),
    (72, 222, "Widget A"),
    (300, 222, "3"),
    (400, 222, "$450.00"),
    (72, 244, "Widget B"),
    (300, 244, "5"),
    (400, 244, "$3,300.00"),
    (72, 280, "Subtotal"),
    (400, 280, "$3,750.00"),
    (72, 302, "Total due:"),
    (400, 302, "$3,750.00"),
    (72, 340, "Please pay within 30 days. Contact billing@acme.example."),
]


def invoice_pdf() -> bytes:
    d = fitz.open()
    p = d.new_page(width=595, height=842)
    for x, y, t in ROWS:
        p.insert_text((x, y), t, fontsize=11)
    return d.tobytes()


@pytest.fixture(scope="module")
def pdf_path(tmp_path_factory):
    p = tmp_path_factory.mktemp("docs") / "invoice.pdf"
    p.write_bytes(invoice_pdf())
    return p


@pytest.fixture()
def doc(pdf_path):
    return openlens.open(pdf_path)


# --- values -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "a,b,same",
    [
        ("$1,250.00", "1250", True),
        ("1.250,00 €", "1250", True),
        ("(1,200.50)", "-1200.5", True),
        ("$1,520.00", "1250", False),
        ("12 March 2024", "2024-03-12", True),
        ("March 12, 2024", "12/03/2024", True),
        ("13 March 2024", "2024-03-12", False),
        ("0042", "42", False),
    ],
)
def test_equivalent(a, b, same):
    assert equivalent(a, b) is same


def test_value_kinds():
    assert kind("2024-03-12") == "date"
    assert kind("$3,750.00") == "number"
    assert kind("INV-2024-0042") == "id"
    assert kind("billing@acme.example") == "email"
    assert parse_number("12 March 2024") is None
    assert parse_dates("03/04/2024") == {(2024, 3, 4), (2024, 4, 3)}


# --- doc / read / find -----------------------------------------------------------------


def test_open_is_cached_and_lazy(pdf_path):
    d1 = openlens.open(pdf_path)
    d2 = openlens.open(str(pdf_path))
    assert d1 is d2
    d1.read()
    assert d1.pages[0]._image is None  # text-layer work never rasterizes the page


def test_read_has_line_ids(doc):
    r = doc.read()
    text = str(r)
    assert "[p1:l2] INVOICE INV-2024-0042" in text
    assert r.pages[0]["source"] == "pdf"
    assert doc.line("p1:l19").text == "$3,750.00"
    assert r.to_dict()["pages"][0]["lines"][0]["bbox"]
    assert doc.read(max_chars=30).truncated


def test_find(doc):
    m = doc.find("total due")[0]
    assert m.line == "p1:l18" and m.exact and m.bbox
    near = doc.find("$3,570.00")
    assert near and not near[0].exact and near[0].critical_mismatch


def test_pages_are_one_based(doc):
    with pytest.raises(ValueError):
        doc.read(pages=[0])
    with pytest.raises(ValueError):
        doc.page(2)


# --- fields --------------------------------------------------------------------------


def test_check_fields(doc):
    r = doc.check_fields(
        {
            "invoice_number": "INV-2024-0042",
            "date": "2024-03-12",
            "total": "$3,570.00",
            "subtotal": 3750,
            "customer": {"name": "Jane Doe"},
            "po_number": "PO-9981",
            "notes": None,
        }
    )
    assert r["invoice_number"].status == "found" and r["invoice_number"].line == "p1:l2"
    assert r["date"].status == "found" and r["date"].match == "equivalent"
    assert r["subtotal"].status == "found"
    assert r["customer.name"].status == "found"
    t = r["total"]
    assert t.status == "mismatch" and t.page_value == "$3,750.00" and t.line == "p1:l19"
    assert r["po_number"].status == "missing"
    assert len(r) == 6  # None skipped
    assert r.verdict == "fix"
    assert r.corrected()["total"] == "$3,750.00"
    agent = r.to_agent()
    assert {i["key"] for i in agent["issues"]} == {"total", "po_number"}


def test_value_from_wrong_row_is_a_mismatch(doc):
    # $3,300.00 is on the page, but not where the "Total due" label is
    f = doc.check_fields({"total_due": "$3,300.00"})["total_due"]
    assert f.status == "mismatch" and f.page_value == "$3,750.00"
    assert "p1:l15" in f.note


def test_label_value_below(tmp_path):
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 72), "Account number", fontsize=11)
    p.insert_text((72, 90), "8812-4471-09", fontsize=11)
    p.insert_text((300, 72), "Reference", fontsize=11)
    p.insert_text((300, 90), "8812-4417-09", fontsize=11)
    doc = openlens.open(d.tobytes())
    r = doc.check_fields({"account_number": "8812-4417-09"})
    f = r["account_number"]
    assert f.status == "mismatch" and f.page_value == "8812-4471-09"


# --- quotes / ground -------------------------------------------------------------------


def test_check_quotes(doc):
    r = doc.check_quotes(["please pay within 30 days", "Please pay within 60 days.", "Thank you for your business"])
    assert [q.status for q in r] == ["verbatim", "close", "absent"]
    assert r[1].diff == [{"quote": "60", "page": "30"}]
    assert r[0].line == "p1:l20"
    assert r.verdict == "fix"


def test_ground(doc):
    g = doc.ground(
        'Invoice INV-2024-0042 is dated March 12, 2024 and totals $3,570.00. '
        'It says "please pay within 30 days". Questions: billing@acme.example.'
    )
    by = {c.text: c for c in g.claims}
    assert by["INV-2024-0042"].ok
    assert by["March 12, 2024"].ok and by["March 12, 2024"].kind == "date"
    assert not by["$3,570.00"].ok and by["$3,570.00"].nearest.text == "$3,750.00"
    assert by["please pay within 30 days"].ok
    assert by["billing@acme.example"].ok
    cited = g.cited()
    assert "INV-2024-0042 [p1:l2]" in cited and "$3,570.00 [" not in cited
    assert "$3,570.00" in g.feedback()
    assert g.to_agent()["verdict"] == "fix"


def test_ground_equivalent_number(doc):
    g = doc.ground("The total is 3750 dollars.")
    assert g.passed()


def test_ground_ignores_list_markers(doc):
    g = doc.ground("1. Widget A\n2. Widget B")
    assert not g.claims


# --- transcription report for agents ---------------------------------------------------


def test_report_fixes_and_corrected_text(doc):
    out = "ACME Corporation\n**INVOICE INV-2024-0042**\nTotal due: $3,570.00\nThank you very much!"
    r = doc.check(out)
    assert r.verdict() == "fix"
    fixes = r.fixes()
    assert {"op": "replace", "start": out.index("$3,570.00"), "end": out.index("$3,570.00") + 9,
            "text": "$3,750.00", "was": "$3,570.00"} in fixes
    assert any(f["op"] == "delete" and f["was"].startswith("Thank") for f in fixes)
    fixed = r.corrected_text()
    assert "$3,750.00" in fixed and "Thank" not in fixed and "**INVOICE" in fixed
    a = r.to_agent(max_issues=3)
    assert a["issues"][0]["label"] in ("rewritten", "unsupported")  # errors before omissions
    assert a["issues"][0]["page"] == 1
    assert "feedback" in a and a["more_issues"] > 0
    assert r.to_dict()["spans"][0]["page"] == 1


def test_verify_still_works(pdf_path):
    r = openlens.verify(str(pdf_path), "Total due: $3,750.00", reader="pdf")
    assert r.counts["confirmed"] >= 3 and r.reader == "pdf"


# --- zoom / detect -------------------------------------------------------------------------


def test_zoom(doc):
    z = doc.zoom(line="p1:l19", scale=2)
    assert z.text == "$3,750.00" and z.page == 1
    w = z.bbox[2] - z.bbox[0]
    assert abs(z.image.width - 2 * w) <= 2
    assert z.png()[:4] == b"\x89PNG"
    assert doc.zoom(query="Total due").text.startswith("Total")


def test_detect_with_custom_detector(doc):
    def fake(image, labels, threshold):
        return [("stamp", 0.9, (10, 10, 50, 50)), ("logo", 0.1, (0, 0, 5, 5))]

    ds = doc.detect(["stamp", "logo"], detector=fake)
    assert [d.label for d in ds] == ["stamp"] and ds[0].page == 1


# --- tools / CLI / MCP -------------------------------------------------------------------


def test_tool_schemas():
    names = {t["name"] for t in tools.TOOLS}
    assert {"read_document", "find_text", "check_fields", "check_quotes", "check_answer", "check_transcription", "zoom"} <= names
    for t in tools.anthropic():
        req = t["input_schema"]["required"]
        assert t["input_schema"]["type"] == "object" and ("file" in req or "paths" in req or "old" in req)
    o = tools.openai()[0]
    assert o["type"] == "function" and "parameters" in o["function"]


def test_tools_call(pdf_path):
    f = str(pdf_path)
    r = tools.call("check_fields", {"file": f, "fields": {"total": "$3,570.00"}})
    assert r["verdict"] == "fix" and r["issues"][0]["page_value"] == "$3,750.00"
    r = tools.call("read_document", {"file": f, "pages": [1]})
    assert "[p1:l19] $3,750.00" in r["text"]
    r = tools.call("check_answer", {"file": f, "answer": "Due: $3,750.00"})
    assert r["verdict"] == "pass" and "[p1:" in r["cited"]
    r = tools.call("check_transcription", {"file": f, "text": "Total due: $3,570.00"})
    assert "$3,750.00" in r["corrected_text"]
    r = tools.call("zoom", {"file": f, "line": "p1:l19"})
    assert r["text"] == "$3,750.00" and r["image_png_base64"]
    assert tools.call("read_document", {"file": "/no/such.pdf"})["error"]["type"] == "FileNotFoundError"
    assert tools.call("nope", {})["error"]["type"] == "UnknownTool"
    assert tools.call("find_text", {"file": f})["error"]["type"] == "InvalidArguments"


def test_cli_agent_commands(pdf_path, capsys):
    f = str(pdf_path)
    assert main(["fields", f, '{"total": "$3,570.00"}', "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["issues"][0]["page_value"] == "$3,750.00"
    assert main(["fields", f, '{"total": "$3,750.00"}', "--json"]) == 0
    capsys.readouterr()
    assert main(["answer", f, "Total: $3,750.00", "--plain"]) == 0
    assert "supported 1" in capsys.readouterr().out
    assert main(["quotes", f, "Please pay within 30 days.", "--json"]) == 0
    capsys.readouterr()
    assert main(["find", f, "Subtotal", "--plain"]) == 0
    assert "[p1:l16]" in capsys.readouterr().out
    assert main(["read", f, "--plain"]) == 0
    assert "[p1:l1] ACME Corporation" in capsys.readouterr().out
    assert main(["read", "/no/such.pdf", "--json"]) == 2


def test_mcp_server_builds():
    pytest.importorskip("mcp")
    from openlens.mcp_server import build_server

    assert build_server() is not None


# --- regressions from bench/agent.py ------------------------------------------------------


def _page(rows, size=10):
    d = fitz.open()
    p = d.new_page()
    for x, y, t in rows:
        p.insert_text((x, y), t, fontsize=size)
    return openlens.open(d.tobytes(), cache=False)


def test_next_rows_value_is_not_this_labels_value():
    doc = _page([(360, 100, "Subtotal: $1,000.00"), (360, 117, "Tax: $200.00"), (360, 134, "Shipping: $65.99"), (360, 151, "Total: $1,265.99")])
    f = doc.check_fields({"tax": "$65.99", "subtotal": "$200.00"})
    assert f["tax"].status == "mismatch" and f["tax"].page_value == "$200.00"
    assert f["subtotal"].status == "mismatch" and f["subtotal"].page_value == "$1,000.00"


def test_month_name_dates_at_label():
    doc = _page([(72, 100, "Invoice date: September 17, 2023"), (72, 117, "Due date: November 1, 2023")])
    f = doc.check_fields({"due_date": "September 17, 2023"})["due_date"]
    assert f.status == "mismatch" and f.page_value == "November 1, 2023"


def test_partial_label_does_not_match_invented_key():
    doc = _page([(72, 100, "Invoice number: INV-2026-5867")])
    assert doc.check_fields({"po_number": "PO-99651"})["po_number"].status == "missing"


def test_label_above_value_tight_leading():
    doc = _page([(72, 100, "Email"), (250, 100, "Incident date"), (72, 113, "a@example.org"), (250, 113, "June 21, 2020"),
                 (72, 140, "Date of birth"), (72, 153, "24 April 1999")], size=8.5)
    f = doc.check_fields({"incident_date": "April 24, 1999"})["incident_date"]
    assert f.status == "mismatch" and f.page_value == "June 21, 2020"


def test_ocr_glued_label_and_value_are_split():
    from openlens.text import split_ocr_merges
    from openlens.types import Word

    def split(t):
        return [w.text for w in split_ocr_merges([Word(t, (0, 0, 100, 10), 0.9)])]

    assert split("Tax:$7,308.30") == ["Tax:", "$7,308.30"]
    assert split("Date:15/04/2025") == ["Date:", "15/04/2025"]
    assert split("September17,2023") == ["September", "17,", "2023"]
    assert split("http://x.com") == ["http://x.com"] and split("12:30") == ["12:30"]
    assert split_ocr_merges([Word("Tax:$1.00", None, 1.0)])[0].text == "Tax:$1.00"  # text layer untouched


def test_rapidocr_reads_a_scan(pdf_path):
    pytest.importorskip("rapidocr")
    im = openlens.open(pdf_path).page(1).image
    doc = openlens.open(im, reader="rapidocr")
    assert doc.read().pages[0]["source"] == "rapidocr"
    f = doc.check_fields({"total": "$3,570.00", "invoice_number": "INV-2024-0042"})
    assert f["total"].status == "mismatch" and f["total"].page_value == "$3,750.00"
    assert f["invoice_number"].status == "found"
    assert doc.zoom(query="Total due").reread


# --- multi-document: search / diff / setup -------------------------------------------------


def test_search_many_files(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.pdf").write_bytes(invoice_pdf())
    (tmp_path / "sub" / "b.pdf").write_bytes(invoice_pdf())
    (tmp_path / "notes.txt").write_text("ignored")
    r = openlens.search(tmp_path, "pay within 30 days")
    assert r.files == 2 and len(r) == 2
    h = r.hits[0].to_dict()
    assert h["line"] == "p1:l20" and h["file"].endswith(".pdf") and h["center"]
    assert not openlens.search(str(tmp_path / "*.pdf"), "zebra crossing").hits


def test_search_reports_bad_files(tmp_path):
    (tmp_path / "broken.pdf").write_bytes(b"%PDF-1.4 nonsense")
    (tmp_path / "ok.pdf").write_bytes(invoice_pdf())
    r = openlens.search(tmp_path, "Total due")
    assert r.hits and r.errors and r.errors[0]["file"].endswith("broken.pdf")


def test_diff_flags_changed_numbers(tmp_path):
    d = fitz.open(stream=invoice_pdf(), filetype="pdf")
    p = d[0]
    for rect in p.search_for("$3,750.00"):
        p.add_redact_annot(rect, "$3,950.00")
    p.apply_redactions()
    p.insert_text((72, 380), "Late fee applies.", fontsize=11)
    r = openlens.diff(invoice_pdf(), d.tobytes())
    c = r.counts
    assert c["changed"] == 2 and c["added"] == 1 and c["critical"] == 2
    ch = r.to_dict()["changes"][0]
    assert ch["words"] == [{"old": "$3,750.00", "new": "$3,950.00"}] and ch["old"]["lines"] == ["p1:l17"]
    assert openlens.diff(invoice_pdf(), invoice_pdf()).same


def test_setup_writes_configs_in_a_fake_home(tmp_path):
    from openlens.setup_agents import plan

    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    (home / ".codex" / "config.toml").write_text('model = "x"\n')
    steps = plan("codex", home=home).run(write=False)
    assert all(s["status"] == "would write" for s in steps)
    assert (home / ".codex" / "config.toml").read_text() == 'model = "x"\n'  # dry run changes nothing
    plan("codex", home=home).run(write=True)
    toml = (home / ".codex" / "config.toml").read_text()
    assert toml.startswith('model = "x"') and "[mcp_servers.openlens]" in toml
    assert "openlens" in (home / ".codex" / "AGENTS.md").read_text()
    again = plan("codex", home=home).run(write=True)
    assert all(s["status"] == "already set" for s in again)
    assert (home / ".codex" / "config.toml").read_text().count("[mcp_servers.openlens]") == 1

    cursor = home / ".cursor" / "mcp.json"
    cursor.parent.mkdir()
    cursor.write_text('{"mcpServers": {"other": {"command": "x"}}}')
    plan("cursor", home=home).run(write=True)
    data = json.loads(cursor.read_text())
    assert set(data["mcpServers"]) == {"other", "openlens"}

    proj = tmp_path / "proj"
    proj.mkdir()
    plan("claude-code", project=True, home=home, cwd=proj).run(write=True)
    assert "openlens" in json.loads((proj / ".mcp.json").read_text())["mcpServers"]
    assert (proj / ".claude" / "skills" / "openlens" / "SKILL.md").exists()


def test_packaged_skill_matches_repo_copy():
    from pathlib import Path

    from openlens.setup_agents import skill_text

    repo = Path(__file__).resolve().parents[1] / "skills" / "openlens" / "SKILL.md"
    assert skill_text() == repo.read_text(encoding="utf-8")


def test_cli_page_ranges_and_new_tools(pdf_path):
    from openlens.cli import _pages

    assert _pages("1-3,5") == [1, 2, 3, 5]
    names = {t["name"] for t in tools.TOOLS}
    assert {"search_documents", "diff_documents"} <= names
    r = tools.call("search_documents", {"paths": [str(pdf_path)], "query": "Subtotal"})
    assert r["hits"][0]["line"] == "p1:l16"
    assert tools.call("diff_documents", {"old": str(pdf_path), "new": str(pdf_path)})["same"] is True
