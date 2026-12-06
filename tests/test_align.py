from openlens import Label, verify_text
from openlens.align import align
from openlens.text import tokenize_output
from openlens.types import Word


def labels(report):
    return {s.text: s.label for s in report.output_spans}


def test_exact_copy_is_confirmed():
    r = verify_text("The quick brown fox.", "The quick brown fox.")
    assert r.score == 1.0
    assert all(s.label is Label.CONFIRMED for s in r.output_spans)
    assert not r.omitted


def test_autocorrect_is_rewritten():
    r = verify_text("We will receive it tomorrow", "We will recieve it tomorrow")
    s = next(s for s in r.output_spans if s.text == "receive")
    assert s.label is Label.REWRITTEN
    assert s.evidence == "recieve"


def test_changed_number_is_critical():
    r = verify_text("Total due: $1,520.00", "Total due: $1,250.00")
    s = next(s for s in r.output_spans if s.text == "$1,520.00")
    assert s.label is Label.REWRITTEN and s.critical
    assert s.reason == "critical_mismatch"
    assert not r.passed(0.5)  # critical issues fail the gate by default


def test_strict_makes_number_changes_unsupported():
    r = verify_text("Total due: $1,520.00", "Total due: $1,250.00", strict=True)
    assert labels(r)["$1,520.00"] is Label.UNSUPPORTED


def test_single_digit_change_is_paired_not_invented():
    r = verify_text("Qty 8 boxes", "Qty 6 boxes")
    s = next(s for s in r.output_spans if s.text == "8")
    assert s.label is Label.REWRITTEN and s.evidence == "6"
    assert not r.omitted


def test_invented_sentence_is_unsupported():
    r = verify_text("Pay within 30 days. Thank you for your business!", "Pay within 30 days.")
    for w in ("Thank", "you", "for", "your", "business!"):
        assert labels(r)[w] is Label.UNSUPPORTED


def test_dropped_line_is_omitted():
    r = verify_text("First line.\nThird line.", "First line.\nSecond line here.\nThird line.")
    assert [s.text for s in r.omitted] == ["Second line here."]
    assert r.coverage < 1.0


def test_cosmetic_changes_are_normalized():
    r = verify_text("“hello,” WORLD", '"Hello," world')
    assert all(s.label in (Label.CONFIRMED, Label.NORMALIZED) for s in r.output_spans)
    assert r.score == 1.0


def test_markdown_is_ignored():
    md = "# Title\n\n**Date:** 12 May\n\n| Item | Qty |\n|---|---|\n| Bolt | 3 |\n\n- point one\n"
    page = "Title Date: 12 May Item Qty Bolt 3 point one"
    r = verify_text(md, page)
    assert r.score == 1.0, r.summary()
    assert not r.omitted


def test_reordered_columns_are_confirmed():
    page = "left column words go here and more. right column text sits over there too."
    model = "right column text sits over there too. left column words go here and more."
    r = verify_text(model, page)
    assert r.score == 1.0, r.summary()


def test_spacing_merge_and_split():
    r = verify_text("can not stop", "cannot stop")
    assert all(s.label in (Label.CONFIRMED, Label.NORMALIZED) for s in r.output_spans)
    r = verify_text("cannot stop", "can not stop")
    assert all(s.label in (Label.CONFIRMED, Label.NORMALIZED) for s in r.output_spans)


def test_hyphenation_across_lines():
    r = verify_text("an example sentence", "an exam-\nple sentence")
    assert r.score == 1.0


def test_abbreviation_is_rewritten():
    r = verify_text("Acme Corp", "Acme Corporation")
    assert labels(r)["Corp"] is Label.REWRITTEN


def test_offsets_point_into_original_text():
    text = "## Head\n**Bold** word"
    r = verify_text(text, "Head Bold word")
    for s in r.output_spans:
        assert text[s.start : s.end] == s.text


def test_list_numbers_optional():
    assert verify_text("1. apples\n2. pears", "apples pears").score == 1.0
    r = verify_text("1. Introduction", "1. Introduction")
    assert labels(r)["1."] is Label.CONFIRMED


def test_layout_aware_table_matching():
    # OCR read the table column by column; the model read it row by row.
    def w(t, x, y):
        return Word(t, bbox=(x, y, x + 40, y + 10), conf=0.95, line=y)

    ref = [w("Item", 0, 0), w("Bolt", 0, 20), w("Nut", 0, 40),
           w("Qty", 100, 0), w("3", 100, 20), w("7", 100, 40)]
    toks = tokenize_output("Item Qty\nBolt 3\nNut 9")
    spans = {s.text: s for s in align(toks, ref)}
    assert spans["3"].label is Label.CONFIRMED
    assert spans["9"].label is Label.REWRITTEN and spans["9"].evidence == "7"


def test_empty_inputs():
    assert verify_text("", "").score == 1.0
    r = verify_text("", "something on the page")
    assert r.coverage == 0.0
    r = verify_text("made up", "")
    assert r.score == 0.0
