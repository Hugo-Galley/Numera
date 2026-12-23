"""Calculs purs de la connexion bancaire : transactions Enable Banking → Numera, soldes, statut, appariement."""
from datetime import datetime, timedelta

from app.domain import banking


def _row(**overrides):
    row = {
        "entry_reference": "ref-1",
        "transaction_amount": {"amount": "12.30", "currency": "EUR"},
        "credit_debit_indicator": "DBIT",
        "status": "BOOK",
        "booking_date": "2026-11-02",
        "value_date": "2026-11-03",
        "remittance_information": ["CB CARREFOUR", "PARIS"],
        "creditor": {"name": "Carrefour"},
        "debtor": {"name": "Moi"},
        "bank_transaction_code": {"description": "Paiement carte"},
    }
    row.update(overrides)
    return row


def test_debit_becomes_positive_sortie_named_after_creditor():
    tx = banking.parse_transaction(_row())
    assert tx == banking.BankTransaction(external_ref="ref-1", date=datetime(2026, 11, 2), type="Sortie",
                                         amount=12.30, currency="EUR", merchant="Carrefour",
                                         note="CB CARREFOUR PARIS")


def test_credit_becomes_entree_named_after_debtor():
    tx = banking.parse_transaction(_row(credit_debit_indicator="CRDT", debtor={"name": "Employeur SA"}))
    assert tx is not None
    assert (tx.type, tx.merchant) == ("Entree", "Employeur SA")


def test_label_falls_back_to_remittance_then_bank_code():
    assert banking.parse_transaction(_row(creditor=None)).merchant == "CB CARREFOUR PARIS"
    no_text = banking.parse_transaction(_row(creditor={}, remittance_information=[]))
    assert no_text.merchant == "Paiement carte"
    nothing = banking.parse_transaction(_row(creditor={}, remittance_information=None, bank_transaction_code=None))
    assert nothing.merchant == "Inconnu"


def test_negative_amount_sign_never_leaks_and_pending_is_skipped():
    tx = banking.parse_transaction(_row(transaction_amount={"amount": "-5.00", "currency": "USD"}))
    assert (tx.amount, tx.currency) == (5.0, "USD")
    assert banking.parse_transaction(_row(status="PDNG")) is None
    assert banking.parse_transaction(_row(transaction_amount={"amount": "0", "currency": "EUR"})) is None
    assert banking.parse_transaction(_row(booking_date=None, value_date=None)) is None


def test_booking_date_falls_back_to_value_date():
    assert banking.parse_transaction(_row(booking_date=None)).date == datetime(2026, 11, 3)


def test_long_label_is_cut_to_column_size():
    tx = banking.parse_transaction(_row(creditor={"name": "X" * 300}))
    assert len(tx.merchant) == 120


def test_iban_hint_keeps_country_and_last_digits():
    assert banking.iban_hint("FR7630004000031234567890143") == "FR76…0143"
    assert banking.iban_hint(None) == ""
    assert banking.iban_hint("FR76") == "FR76"


def test_balance_preference_order():
    balances = [
        {"balance_type": "CLAV", "balance_amount": {"amount": "9.00", "currency": "EUR"}},
        {"balance_type": "ITBD", "balance_amount": {"amount": "8.00", "currency": "EUR"}},
        {"balance_type": "CLBD", "balance_amount": {"amount": "-7.50", "currency": "EUR"}},
    ]
    assert banking.pick_balance(balances) == (-7.5, "EUR")
    assert banking.pick_balance(balances[:2]) == (8.0, "EUR")
    assert banking.pick_balance([{"balance_type": "OTHR", "balance_amount": {"amount": "1", "currency": "EUR"}}]) is None
    assert banking.pick_balance([]) is None


def test_consent_validity_is_capped_at_180_days():
    now = datetime(2026, 11, 16, 10, 0)
    assert banking.consent_valid_until(now, 90 * 86400) == now + timedelta(days=90)
    assert banking.consent_valid_until(now, 400 * 86400) == now + timedelta(days=180)
    assert banking.consent_valid_until(now, None) == now + timedelta(days=180)


def test_session_status_expires_with_time():
    now = datetime(2026, 11, 16)
    assert banking.session_status("active", now + timedelta(days=1), now) == "active"
    assert banking.session_status("active", now - timedelta(seconds=1), now) == "expired"
    assert banking.session_status("revoked", now + timedelta(days=1), now) == "revoked"
    assert banking.session_status("pending", None, now) == "pending"


def test_renewed_accounts_match_by_hash_then_iban():
    old = [{"uid": "o1", "identification_hash": "h1", "iban": "FR1"},
           {"uid": "o2", "identification_hash": "zz", "iban": "FR2"},
           {"uid": "o3", "identification_hash": None, "iban": None}]
    new = [{"uid": "n1", "identification_hash": "h1", "iban": "FRX"},
           {"uid": "n2", "identification_hash": "h2", "iban": "FR2"}]
    assert banking.match_accounts(old, new) == {"o1": "n1", "o2": "n2"}


def test_initial_balance_makes_final_balance_equal_bank_balance():
    txs = [banking.BankTransaction("a", datetime(2026, 11, 1), "Entree", 100.0, "EUR", "X", ""),
           banking.BankTransaction("b", datetime(2026, 11, 2), "Sortie", 30.0, "EUR", "Y", "")]
    assert banking.initial_balance(500.0, txs) == 430.0
    assert banking.initial_balance(-20.0, []) == -20.0
