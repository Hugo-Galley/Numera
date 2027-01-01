"""Synchro bancaire : import idempotent des transactions, premier passage, Solde Initial, écart de solde, erreurs."""
from datetime import date, datetime, timedelta

import pytest

from app.models.bank_connection import BankLink, BankSession
from app.models.categorization_rule import CategorizationRule
from app.models.category import Category
from app.models.transaction import Transaction
from app.services.budget import bank_merge
from app.services.comptes.banking import links as link_service
from app.services.comptes.banking import sync as sync_service
from tests.clock import FROZEN_NOW
from tests.comptes.banking_fakes import connected_session, make_account, sync, tx_row

pytestmark = pytest.mark.usefixtures("frozen_clock")
TODAY = FROZEN_NOW.date()


async def _linked(db, fake, account=None, uid="uid-1"):
    read = await connected_session(db, fake)
    account = account or make_account(db)
    link_service.link_account(db, account.id, read.id, uid)
    return account


def _txs(db, account_id):
    return (db.query(Transaction).filter_by(account_id=account_id)
            .order_by(Transaction.date, Transaction.id).all())


def _add(db, account_id, day, tx_type, amount, merchant, balance=0.0):
    tx = Transaction(account_id=account_id, date=datetime.combine(day, datetime.min.time()), month_label="x",
                     type=tx_type, merchant=merchant, amount=amount, currency="EUR", original_amount=amount,
                     running_balance=balance)
    db.add(tx)
    db.commit()
    return tx


def _date_from(fake):
    return fake.calls("GET", "/accounts/uid-1/transactions")[-1].url.params["date_from"]


# --- Premier passage ---

@sync
async def test_empty_account_gets_90_days_and_an_initial_balance_matching_the_bank(db_session, fresh_db, fake_bank):
    account = await _linked(db_session, fake_bank)
    fake_bank.transactions["uid-1"] = [
        tx_row("r1", TODAY - timedelta(days=30), 1500.0, "CRDT", "Employeur"),
        tx_row("r2", TODAY - timedelta(days=10), 42.5, "DBIT", "Carrefour"),
        tx_row("old", TODAY - timedelta(days=200), 9.0),  # hors fenêtre : jamais demandé
    ]
    fake_bank.set_balance("uid-1", 2000.0)

    link = await sync_service.sync_link(db_session, account.id)

    assert _date_from(fake_bank) == (TODAY - timedelta(days=90)).isoformat()
    with fresh_db() as s:
        txs = _txs(s, account.id)
        assert [(t.type, t.amount, t.merchant) for t in txs] == [
            ("Solde Initial", 542.5, "Solde Initial"), ("Entree", 1500.0, "Employeur"), ("Sortie", 42.5, "Carrefour")]
        assert txs[0].date < txs[1].date
        assert txs[-1].running_balance == 2000.0
        assert [t.external_ref for t in txs] == [None, "r1", "r2"]
        stored = s.query(BankLink).one()
        assert (stored.last_imported, stored.synced_until, stored.last_error) == (3, FROZEN_NOW, None)
    assert (link.last_imported, link.bank_balance, link.balance_gap) == (3, 2000.0, None)


@sync
async def test_negative_bank_balance_on_empty_account_stays_positive_amounts(db_session, fake_bank):
    account = await _linked(db_session, fake_bank)
    fake_bank.transactions["uid-1"] = [tx_row("r1", TODAY - timedelta(days=3), 80.0)]
    fake_bank.set_balance("uid-1", -30.0)
    await sync_service.sync_link(db_session, account.id)
    txs = _txs(db_session, account.id)
    assert all(t.amount >= 0 for t in txs)
    assert txs[0].type == "Solde Initial"
    assert txs[-1].running_balance == -30.0


@sync
async def test_account_with_history_only_gets_what_follows_its_last_transaction(db_session, fake_bank):
    account = make_account(db_session)
    _add(db_session, account.id, TODAY - timedelta(days=400), "Solde Initial", 100.0, "Solde Initial", 100.0)
    _add(db_session, account.id, TODAY - timedelta(days=5), "Sortie", 20.0, "CB CARREFOUR 12/11", 80.0)
    _add(db_session, account.id, TODAY + timedelta(days=10), "Sortie", 5.0, "Loyer à venir", 75.0)  # règle 12
    await _linked(db_session, fake_bank, account)
    fake_bank.transactions["uid-1"] = [
        tx_row("same-day", TODAY - timedelta(days=5), 20.0, name="Carrefour"),  # déjà là, libellé CSV différent
        tx_row("new", TODAY - timedelta(days=2), 7.0, name="Boulangerie"),
    ]
    fake_bank.set_balance("uid-1", 68.0)

    await sync_service.sync_link(db_session, account.id)

    assert _date_from(fake_bank) == (TODAY - timedelta(days=5)).isoformat()
    merchants = [t.merchant for t in _txs(db_session, account.id)]
    assert merchants == ["Solde Initial", "CB CARREFOUR 12/11", "Boulangerie", "Loyer à venir"]


# --- Passages suivants ---

@sync
async def test_second_pass_is_idempotent_and_reads_from_last_sync_minus_5_days(db_session, frozen_clock, fake_bank):
    account = await _linked(db_session, fake_bank)
    fake_bank.transactions["uid-1"] = [tx_row("r1", TODAY - timedelta(days=1), 10.0)]
    fake_bank.set_balance("uid-1", 0.0)
    await sync_service.sync_link(db_session, account.id)
    frozen_clock.tick(timedelta(days=2))
    fake_bank.transactions["uid-1"].append(tx_row("r2", TODAY + timedelta(days=1), 15.0))
    fake_bank.set_balance("uid-1", -15.0)

    link = await sync_service.sync_link(db_session, account.id)

    assert _date_from(fake_bank) == (TODAY - timedelta(days=5)).isoformat()
    assert link.last_imported == 1
    assert [t.external_ref for t in _txs(db_session, account.id)] == [None, "r1", "r2"]
    again = await sync_service.sync_link(db_session, account.id)
    assert again.last_imported == 0
    assert len(_txs(db_session, account.id)) == 3


@sync
async def test_transaction_already_imported_by_csv_is_not_duplicated(db_session, frozen_clock, fake_bank):
    account = await _linked(db_session, fake_bank)
    fake_bank.set_balance("uid-1", 0.0)
    await sync_service.sync_link(db_session, account.id)  # premier passage : compte vide, rien
    _add(db_session, account.id, TODAY, "Sortie", 12.3, "Carrefour")  # même clé que la ligne bancaire
    fake_bank.transactions["uid-1"] = [tx_row("r9", TODAY, 12.3, name="Carrefour")]
    frozen_clock.tick(timedelta(hours=9))
    link = await sync_service.sync_link(db_session, account.id)
    assert link.last_imported == 0
    assert len([t for t in _txs(db_session, account.id) if t.type == "Sortie"]) == 1


@sync
async def test_rules_and_merchant_normalization_apply_like_csv(db_session, fake_bank):
    food = Category(name="Courses", type="depense")
    db_session.add(food)
    db_session.flush()
    db_session.add(CategorizationRule(patterns=["carrefour"], category_id=food.id, merchant_name="Carrefour Market",
                                      priority=1))
    db_session.commit()
    account = await _linked(db_session, fake_bank)
    fake_bank.transactions["uid-1"] = [tx_row("r1", TODAY - timedelta(days=1), 30.0, name="CARREFOUR 75")]
    fake_bank.set_balance("uid-1", 70.0)
    await sync_service.sync_link(db_session, account.id)
    tx = next(t for t in _txs(db_session, account.id) if t.external_ref == "r1")
    assert tx.category_id == food.id
    assert tx.merchant == "CARREFOUR 75"  # libellé bancaire jamais réécrit (règle 7)
    assert tx.merchant_obj.name == "Carrefour Market"


@sync
async def test_rules_follow_the_direction_of_the_bank_operation(db_session, fake_bank):
    received, sent = Category(name="Reçu", type="revenu"), Category(name="Émis", type="depense")
    db_session.add_all([received, sent])
    db_session.flush()
    db_session.add_all([CategorizationRule(patterns=["remboursement"], category_id=received.id, direction="Entree"),
                        CategorizationRule(patterns=["remboursement"], category_id=sent.id, direction="Sortie")])
    db_session.commit()
    account = await _linked(db_session, fake_bank)
    fake_bank.transactions["uid-1"] = [
        tx_row("in", TODAY - timedelta(days=2), 30.0, "CRDT", "REMBOURSEMENT PAUL"),
        tx_row("out", TODAY - timedelta(days=1), 12.0, "DBIT", "REMBOURSEMENT PAUL")]
    fake_bank.set_balance("uid-1", 70.0)
    await sync_service.sync_link(db_session, account.id)
    by_ref = {t.external_ref: t.category_id for t in _txs(db_session, account.id)}
    assert (by_ref["in"], by_ref["out"]) == (received.id, sent.id)


@sync
async def test_foreign_currency_keeps_original_amount(db_session, monkeypatch, fake_bank):
    async def fake_convert(amount, from_currency, to_currency="EUR", date=None, db=None):
        assert (from_currency, to_currency, date) == ("USD", "EUR", TODAY - timedelta(days=1))
        return amount / 1.25

    monkeypatch.setattr(sync_service, "convert_amount", fake_convert)
    account = await _linked(db_session, fake_bank)
    fake_bank.transactions["uid-1"] = [tx_row("r1", TODAY - timedelta(days=1), 50.0, currency="USD")]
    fake_bank.set_balance("uid-1", 0.0)
    await sync_service.sync_link(db_session, account.id)
    tx = next(t for t in _txs(db_session, account.id) if t.external_ref == "r1")
    assert (tx.amount, tx.original_amount, tx.currency) == (40.0, 50.0, "USD")


# --- Solde ---

@sync
async def test_matching_balance_marks_the_account_verified(db_session, fake_bank):
    account = make_account(db_session)
    _add(db_session, account.id, TODAY - timedelta(days=40), "Solde Initial", 250.0, "Solde Initial", 250.0)
    account.last_verified_at = FROZEN_NOW - timedelta(days=30)
    await _linked(db_session, fake_bank, account)
    fake_bank.set_balance("uid-1", 250.004)
    link = await sync_service.sync_link(db_session, account.id)
    assert link.balance_gap is None
    assert db_session.get(type(account), account.id).last_verified_at == FROZEN_NOW


@sync
async def test_balance_gap_is_bank_minus_numera(db_session, fake_bank):
    account = make_account(db_session)
    _add(db_session, account.id, TODAY - timedelta(days=40), "Solde Initial", 250.0, "Solde Initial", 250.0)
    account.last_verified_at = FROZEN_NOW - timedelta(days=30)
    await _linked(db_session, fake_bank, account)
    fake_bank.balances["uid-1"] = [
        {"balance_type": "CLAV", "balance_amount": {"amount": "999.00", "currency": "EUR"}},
        {"balance_type": "ITBD", "balance_amount": {"amount": "240.00", "currency": "EUR"}},
    ]
    account.last_activity_at = FROZEN_NOW - timedelta(days=30)
    link = await sync_service.sync_link(db_session, account.id)
    assert (link.bank_balance, link.balance_gap) == (240.0, -10.0)
    assert db_session.get(type(account), account.id).last_activity_at == FROZEN_NOW - timedelta(days=30)  # rien d'importé
    assert db_session.get(type(account), account.id).last_verified_at == FROZEN_NOW - timedelta(days=30)


# --- Erreurs ---

@sync
async def test_expired_session_writes_nothing_and_marks_session_expired(db_session, fake_bank):
    account = await _linked(db_session, fake_bank)
    fake_bank.transactions["uid-1"] = [tx_row("r1", TODAY - timedelta(days=1), 10.0)]
    fake_bank.errors[("GET", "/accounts/uid-1/balances")] = (401, "EXPIRED_SESSION")
    link = await sync_service.sync_link(db_session, account.id)
    assert _txs(db_session, account.id) == []
    assert "expir" in link.last_error.lower()
    assert db_session.query(BankSession).one().status == "expired"
    stored = db_session.query(BankLink).one()
    assert (stored.last_sync_at, stored.synced_until) == (FROZEN_NOW, None)


@sync
async def test_revoked_session_is_marked_revoked(db_session, fake_bank):
    account = await _linked(db_session, fake_bank)
    fake_bank.errors[("GET", "/accounts/uid-1/transactions")] = (401, "REVOKED_SESSION")
    await sync_service.sync_link(db_session, account.id)
    assert db_session.query(BankSession).one().status == "revoked"


@pytest.mark.parametrize(("status", "code", "fragment"), [
    (429, "ASPSP_RATE_LIMIT_EXCEEDED", "limite"),
    (502, "ASPSP_ERROR", "banque"),
])
def test_bank_errors_are_translated_and_keep_session_active(db_session, fake_bank, status, code, fragment):
    @sync
    async def scenario():
        account = await _linked(db_session, fake_bank)
        fake_bank.errors[("GET", "/accounts/uid-1/transactions")] = (status, code)
        return await sync_service.sync_link(db_session, account.id)

    link = scenario()
    assert fragment in link.last_error.lower()
    assert db_session.query(BankSession).one().status == "active"


@sync
async def test_error_message_follows_the_language(db_session, fake_bank):
    from app.core.i18n import set_language
    account = await _linked(db_session, fake_bank)
    fake_bank.errors[("GET", "/accounts/uid-1/transactions")] = (429, "ASPSP_RATE_LIMIT_EXCEEDED")
    set_language("en")
    try:
        link = await sync_service.sync_link(db_session, account.id)
    finally:
        set_language("fr")
    assert "limit" in link.last_error.lower()
    assert "limite" not in link.last_error.lower()


@sync
async def test_user_sync_forwards_psu_headers(db_session, fake_bank):
    account = await _linked(db_session, fake_bank)
    await sync_service.sync_link(db_session, account.id, psu={"ip": "198.51.100.4", "user_agent": "Safari"})
    request = fake_bank.calls("GET", "/accounts/uid-1/transactions")[-1]
    assert request.headers["Psu-Ip-Address"] == "198.51.100.4"
    assert request.headers["Psu-User-Agent"] == "Safari"


@sync
async def test_sync_of_unlinked_account_is_not_found(db_session, fake_bank):
    from app.core.errors import NotFoundError
    with pytest.raises(NotFoundError):
        await sync_service.sync_link(db_session, 999)


def test_date_from_helper_never_reads_before_90_days():
    assert sync_service.first_pass_start(date(2026, 11, 16)) == date(2026, 8, 18)


# --- Rapprochement des saisies (services/budget/bank_merge.py) ---

async def _second_pass_ready(db, fake, frozen_clock):
    """Compte relié et déjà synchronisé une fois (vide) : les passages suivants lisent depuis la dernière synchro."""
    account = await _linked(db, fake)
    fake.set_balance("uid-1", 0.0)
    await sync_service.sync_link(db, account.id)
    frozen_clock.tick(timedelta(hours=9))
    return account


@sync
async def test_bank_operation_merges_into_the_manual_entry_when_sure(db_session, fresh_db, frozen_clock, fake_bank):
    account = await _second_pass_ready(db_session, fake_bank, frozen_clock)
    food = Category(name="Alimentation", type="depense")
    db_session.add(food)
    db_session.commit()
    manual = _add(db_session, account.id, TODAY - timedelta(days=1), "Sortie", 42.5, "Courses")
    manual.category_id = food.id
    db_session.commit()
    fake_bank.transactions["uid-1"] = [tx_row("r1", TODAY, 42.5, name="CB CARREFOUR 1234")]
    fake_bank.set_balance("uid-1", -42.5)

    link = await sync_service.sync_link(db_session, account.id)

    assert (link.last_imported, link.last_merged, link.balance_gap) == (0, 1, None)
    with fresh_db() as s:
        [row] = [t for t in _txs(s, account.id) if t.type == "Sortie"]
        assert (row.id, row.merchant, row.category_id, row.external_ref) == (manual.id, "Courses", food.id, "r1")
        assert row.original_merchant == "CB CARREFOUR 1234"
        assert row.bank_merge["date"] == datetime.combine(TODAY, datetime.min.time()).isoformat()


@sync
async def test_doubtful_bank_operation_is_created_and_flagged(db_session, frozen_clock, fake_bank):
    account = await _second_pass_ready(db_session, fake_bank, frozen_clock)
    first = _add(db_session, account.id, TODAY - timedelta(days=1), "Sortie", 2.5, "Café")
    _add(db_session, account.id, TODAY - timedelta(days=1), "Sortie", 2.5, "Café")
    fake_bank.transactions["uid-1"] = [tx_row("r1", TODAY, 2.5, name="CB BAR DU COIN")]
    fake_bank.set_balance("uid-1", -7.5)

    link = await sync_service.sync_link(db_session, account.id)

    assert (link.last_imported, link.last_merged) == (1, 0)
    bank = next(t for t in _txs(db_session, account.id) if t.external_ref == "r1")
    assert bank.possible_duplicate_of_id == first.id


@sync
async def test_one_manual_entry_absorbs_only_one_bank_operation(db_session, frozen_clock, fake_bank):
    account = await _second_pass_ready(db_session, fake_bank, frozen_clock)
    manual = _add(db_session, account.id, TODAY - timedelta(days=1), "Sortie", 60.0, "Essence")
    fake_bank.transactions["uid-1"] = [tx_row("r1", TODAY, 60.0, name="TOTAL"), tx_row("r2", TODAY, 60.0, name="TOTAL")]
    fake_bank.set_balance("uid-1", -120.0)

    link = await sync_service.sync_link(db_session, account.id)

    assert (link.last_imported, link.last_merged) == (1, 1)
    sorties = [t for t in _txs(db_session, account.id) if t.type == "Sortie"]
    assert sorted(t.external_ref for t in sorties) == ["r1", "r2"]
    assert next(t for t in sorties if t.id != manual.id).possible_duplicate_of_id is None


@sync
async def test_separated_manual_entry_is_not_merged_again(db_session, frozen_clock, fake_bank):
    account = await _second_pass_ready(db_session, fake_bank, frozen_clock)
    _add(db_session, account.id, TODAY - timedelta(days=1), "Sortie", 42.5, "Courses")
    fake_bank.transactions["uid-1"] = [tx_row("r1", TODAY, 42.5, name="CB CARREFOUR")]
    fake_bank.set_balance("uid-1", -85.0)
    await sync_service.sync_link(db_session, account.id)
    merged = next(t for t in _txs(db_session, account.id) if t.external_ref == "r1")
    bank_merge.unmerge(db_session, merged.id)
    frozen_clock.tick(timedelta(hours=9))

    link = await sync_service.sync_link(db_session, account.id)

    assert (link.last_imported, link.last_merged) == (0, 0)
    assert len([t for t in _txs(db_session, account.id) if t.type == "Sortie"]) == 2


# --- Particularités des banques ---

@sync
async def test_refused_credentials_are_explained_and_keep_the_session(db_session, fake_bank):
    account = await _linked(db_session, fake_bank)
    fake_bank.errors[("GET", "/accounts/uid-1/transactions")] = (401, "HTTP_401")
    read = await sync_service.sync_link(db_session, account.id)
    assert "clé privée" in read.last_error
    assert db_session.query(BankSession).one().status == "active"


@sync
async def test_bank_wanting_more_psu_headers_is_read_without_any(db_session, fake_bank):
    """Une banque exige tous ses en-têtes PSU ou aucun : la synchro de l'utilisateur ne doit pas échouer pour autant."""
    account = await _linked(db_session, fake_bank)
    fake_bank.transactions["uid-1"] = [tx_row("r1", TODAY, 12.0)]
    fake_bank.refuse_partial_psu = True
    read = await sync_service.sync_link(db_session, account.id, psu={"ip": "1.2.3.4", "user_agent": "Firefox"})
    assert read.last_error is None
    assert read.last_imported == 1


@sync
async def test_account_without_recent_operation_is_still_synced(db_session, fake_bank):
    """Livret sans mouvement depuis un an : la banque refuse une période si ancienne, elle rend ce qu'elle a."""
    account = make_account(db_session, type_="epargne")
    _add(db_session, account.id, TODAY - timedelta(days=400), "Solde Initial", 100.0, "Solde Initial", 100.0)
    await _linked(db_session, fake_bank, account)
    fake_bank.oldest = TODAY - timedelta(days=90)
    fake_bank.transactions["uid-1"] = [tx_row("r1", TODAY - timedelta(days=3), 20.0, "CRDT", "Moi")]
    fake_bank.set_balance("uid-1", 120.0)
    read = await sync_service.sync_link(db_session, account.id)
    assert read.last_error is None
    assert (read.last_imported, read.balance_gap) == (1, None)
    assert [t.amount for t in _txs(db_session, account.id)] == [100.0, 20.0]


@sync
async def test_repeated_syncs_never_alter_nor_double_a_hand_typed_history(db_session, frozen_clock, fake_bank):
    """Compte tenu à la main puis relié : date, montant, libellé, catégorie et note saisis restent, sans doublon."""
    account = make_account(db_session)
    category = Category(name="Sorties", type="depense")
    db_session.add(category)
    db_session.flush()
    _add(db_session, account.id, TODAY - timedelta(days=30), "Solde Initial", 500.0, "Solde Initial", 500.0)
    for days, amount, merchant in [(8, 34.68, "Matmut"), (6, 5.65, "Cinéma"), (6, 13.60, "Escalade")]:
        typed = _add(db_session, account.id, TODAY - timedelta(days=days), "Sortie", amount, merchant)
        typed.category_id, typed.note = category.id, "ma note"
    db_session.commit()

    def typed_rows():
        return [(t.id, t.date, t.type, t.amount, t.merchant, t.category_id, t.note)
                for t in _txs(db_session, account.id) if t.note == "ma note"]

    before = typed_rows()
    await _linked(db_session, fake_bank, account)
    fake_bank.transactions["uid-1"] = [
        tx_row("a", TODAY - timedelta(days=8), 34.68, name="PRLV MATMUT"),
        tx_row("b", TODAY - timedelta(days=4), 5.65, name="CB UGC CINE"),  # débitée 2 jours après la saisie
        tx_row("c", TODAY - timedelta(days=5), 13.60, name="CB CLIMB UP"),
        tx_row("d", TODAY - timedelta(days=1), 20.00, name="CB NOUVEAU"),
    ]
    fake_bank.set_balance("uid-1", 426.07)
    for _ in range(3):
        read = await sync_service.sync_link(db_session, account.id)
        assert (read.last_error, read.balance_gap) == (None, None)
        assert typed_rows() == before
        assert len(_txs(db_session, account.id)) == 5  # 4 lignes d'origine + la seule opération nouvelle
        frozen_clock.tick(timedelta(hours=9))
