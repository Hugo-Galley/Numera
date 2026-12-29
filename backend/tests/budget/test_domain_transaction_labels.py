"""Libellés bruts du relevé et note personnelle d'une transaction (domain/transaction_labels.py)."""
from app.domain.transaction_labels import bank_labels, own_note

RAW = "VIRT WERO RECU WERO - JADE"


def test_note_copied_from_the_statement_label_is_not_personal():
    assert own_note(RAW, RAW, None) is None
    assert bank_labels(RAW, None, RAW) == [RAW]


def test_spacing_and_case_do_not_make_a_second_label():
    note = "DECATHLON  CROIS   3362460"
    assert own_note(note, "Decathlon Crois 3362460", None) is None
    assert bank_labels("Decathlon Crois 3362460", None, note) == ["Decathlon Crois 3362460"]


def test_label_cut_at_120_characters_gives_the_full_text_once():
    full = "Virement Wero " + "x" * 130
    assert own_note(full, full[:120], None) is None
    assert bank_labels(full[:120], None, full) == [full]


def test_personal_note_is_kept_even_when_it_starts_with_a_short_label():
    assert own_note("Carrefour pour l'anniversaire", "Carrefour", None) == "Carrefour pour l'anniversaire"
    assert bank_labels("Carrefour", None, "Carrefour pour l'anniversaire") == ["Carrefour"]


def test_merged_line_keeps_the_distinct_labels_of_the_csv_and_the_bank():
    side = {"merchant": "GALLEY 9012157 Virement", "note": "GALLEY 9012157 Virement",
            "previous_original_merchant": "VIREMENT SEPA EMIS GALLEY"}
    note = "VIREMENT SEPA EMIS GALLEY"
    assert own_note(note, side["merchant"], side) is None
    assert bank_labels(side["merchant"], side, note) == ["GALLEY 9012157 Virement", "VIREMENT SEPA EMIS GALLEY"]


def test_merged_line_keeps_the_personal_note():
    side = {"merchant": "CB CARREFOUR", "note": "CB CARREFOUR", "previous_original_merchant": None}
    assert own_note("marché", "CB CARREFOUR", side) == "marché"


def test_technical_default_notes_are_neither_a_note_nor_a_label():
    for filler in ("Imported CSV", "Enable Banking"):
        assert own_note(filler, "Carrefour", None) is None
        assert bank_labels("Carrefour", None, filler) == ["Carrefour"]
        assert bank_labels("Carrefour", {"merchant": "Carrefour", "note": filler}, None) == ["Carrefour"]


def test_manual_entry_has_no_bank_label():
    assert own_note("avec Paul", None, None) == "avec Paul"
    assert bank_labels(None, None, "avec Paul") == []
    assert own_note("", None, None) is None
