"""Party ledger narration keeps a slip number and the bank account when they exist."""
from database import _cash_bank_ledger_narration, _append_ledger_note


def test_bank_voucher_adds_slip_and_bank_when_missing_from_text():
    text = _cash_bank_ledger_narration({
        "description": "REC. TID:6084351860",
        "reference_no": "ABPA2612011406423683650264543",
        "ref": "BR-126665",
        "mode": "Bank",
        "bank_name": "BANK AL HABIB LTD A/C NO. 27227",
    }, "Customer Receipt")
    assert "Slip ABPA2612011406423683650264543" in text
    assert "Bank: BANK AL HABIB LTD A/C NO. 27227" in text
    assert "(Bank)" in text


def test_cheque_already_in_description_is_not_repeated():
    text = _cash_bank_ledger_narration({
        "description": "REC. CHQ:61770666",
        "reference_no": "61770666",
        "ref": "BR-126669",
        "mode": "Bank",
        "bank_name": "BANK AL HABIB LTD A/C NO. 27227",
    }, "Customer Receipt")
    assert text.count("61770666") == 1
    assert "Bank: BANK AL HABIB LTD A/C NO. 27227" in text


def test_reference_that_already_names_the_bank_is_kept():
    text = _cash_bank_ledger_narration({
        "description": "Receipt from Yahya Butt sb",
        "reference_no": "HBL Cheq # 00000694",
        "ref": "CR-128138",
        "mode": "Cash",
        "bank_name": "",
    }, "Customer Receipt")
    assert "HBL Cheq # 00000694" in text
    assert "Slip HBL" not in text
    assert "Bank:" not in text


def test_internal_voucher_number_is_not_labeled_as_a_slip():
    text = _cash_bank_ledger_narration({
        "description": "REC.CHQ: 2489522164",
        "reference_no": "BRV-115681",
        "ref": "BRV-115681",
        "mode": "Bank",
        "bank_name": "BANK AL HABIB LTD A/C NO. 27227",
    }, "Customer Receipt")
    assert "BRV-115681" not in text.split("—")[-1] or "Slip" not in text
    assert "Slip BRV-115681" not in text
    assert "Bank: BANK AL HABIB LTD A/C NO. 27227" in text


def test_invoice_slip_note_is_added_once():
    line = _append_ledger_note("Credit Sale Vide Invoice No 20261200140", "Slip W20261207-0008")
    assert line == "Credit Sale Vide Invoice No 20261200140 — Slip W20261207-0008"
    again = _append_ledger_note(line, "Slip W20261207-0008")
    assert again == line
