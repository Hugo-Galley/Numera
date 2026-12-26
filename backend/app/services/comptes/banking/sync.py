"""Synchro d'un compte lié : transactions comptabilisées et solde lus chez la banque, importés comme un relevé CSV.

- Une transaction Enable Banking = une `Entree` (CRDT) ou une `Sortie` (DBIT), montant positif, même pipeline que
  l'import CSV (règles de catégorisation, marchand canonique, clé de doublon) ; `external_ref` garantit qu'une
  référence bancaire n'entre qu'une fois.
- Premier passage : compte avec historique → seulement ce qui suit sa dernière transaction (jamais de doublon d'un
  historique CSV aux libellés différents) ; compte vide → 90 jours et un `Solde Initial` calé sur le solde bancaire.
  Passages suivants : depuis la dernière synchro réussie − 5 jours.
- Saisie déjà là (manuelle, générée, CSV) : opération sûrement la même → fusionnée dans la saisie, rien de créé ;
  doute → créée et marquée doublon possible (`services/budget/bank_merge.py`, `domain/bank_matching.py`).
- Une opération déjà connue ou fusionnée « consomme » sa ligne en base : un second achat identique, reçu au même
  passage ou plus tard, est bien ajouté. Une opération que l'utilisateur a supprimée ne revient pas.
- Solde bancaire comparé au solde courant Numera (règle 12) : égal à 0,01 près → compte vérifié, sinon écart.
- Erreur (session expirée, banque en panne, quota) : rien n'est écrit, `last_error` dit pourquoi.
"""
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, DomainError, NotFoundError
from app.core.i18n import tr
from app.core.logging import get_logger
from app.core.request_info import RequestInfo, client_ip
from app.core.time import end_of_today, today_local, utcnow_naive
from app.domain.banking import BankTransaction, initial_balance, parse_transaction, pick_balance
from app.domain.csv_import import ParsedRow, duplicate_key, row_keys
from app.integrations.enable_banking import UNREACHABLE, EnableBankingError
from app.models.account import Account
from app.models.bank_connection import BankLink, BankSession
from app.repositories.budget import imports as import_repo
from app.repositories.comptes import accounts as account_repo
from app.repositories.comptes import balances as balances_repo
from app.repositories.comptes import banking as repo
from app.schemas.banking import BankLinkRead
from app.services.budget import bank_merge
from app.services.budget.balances import recalculate_running_balances
from app.services.budget.benefit_generation import reconcile_provisional
from app.services.budget.expected import match_expected
from app.services.budget.imports import ImportRun, import_row, start_run
from app.services.budget.transfers import auto_link_transfers
from app.services.comptes.activity import mark_verified, record_activity
from app.services.comptes.banking import config
from app.services.comptes.banking.links import to_read
from app.services.comptes.exchange_rates import convert_amount

logger = get_logger(__name__)

FIRST_PASS_DAYS = 90
OVERLAP = timedelta(days=5)
BALANCE_TOLERANCE = 0.01
BANK_NOTE = "Enable Banking"
INITIAL = "Solde Initial"
EXPIRED_CODES = ("EXPIRED_SESSION", "CLOSED_SESSION")
OUTAGE_CODES = ("ASPSP_ERROR", "ASPSP_TIMEOUT", UNREACHABLE)


@dataclass(frozen=True)
class _Window:
    date_from: date
    after: date | None  # premier passage sur un compte avec historique : seulement après ce jour
    empty: bool  # compte sans aucune transaction : Solde Initial calé sur la banque


def psu_of(request: RequestInfo) -> dict[str, str]:
    """En-têtes PSU d'une synchro lancée par l'utilisateur : son adresse IP et son navigateur."""
    return {"ip": client_ip(request) or "", "user_agent": request.headers.get("user-agent", "")[:256]}


def first_pass_start(today: date) -> date:
    return today - timedelta(days=FIRST_PASS_DAYS)


def _window(db: Session, link: BankLink, account: Account) -> _Window:
    if link.synced_until is not None:
        return _Window((link.synced_until - OVERLAP).date(), None, empty=False)
    last = balances_repo.latest_transaction(db, account.id, before=end_of_today())
    if last is not None:
        return _Window(last.date.date(), last.date.date(), empty=False)
    return _Window(first_pass_start(today_local()), None, empty=import_repo.earliest_date(db, account.id) is None)


async def _in_account_currency(db: Session, account: Account, amount: float, currency: str, day: date) -> float:
    if currency == account.currency:
        return amount
    converted = round(await convert_amount(amount, currency, account.currency, date=day, db=db), 2)
    db.commit()  # taux mis en cache : ne pas garder le verrou d'écriture pendant l'appel réseau suivant
    return converted


def _add_row(db: Session, run: ImportRun, day: datetime, tx_type: str, merchant: str, amount: float,
             note: str = "") -> Any:
    row = ParsedRow(line=0, date=day, type=tx_type, merchant=merchant, category_name="", amount=amount, note=note)
    return import_row(db, run, row, day.date().isoformat(), default_note=BANK_NOTE)


def _add_initial(db: Session, run: ImportRun, start: date, amount: float) -> int:
    """Solde Initial la veille de la fenêtre lue ; un solde négatif (découvert) devient 0 puis une sortie, marquée
    virement interne sans contrepartie : elle compte dans le solde, jamais dans les dépenses."""
    day = datetime.combine(start - timedelta(days=1), datetime.min.time())
    added = int(_add_row(db, run, day, INITIAL, INITIAL, max(amount, 0.0)) is not None)
    if amount < 0:
        overdraft = _add_row(db, run, day + timedelta(minutes=1), "Sortie", INITIAL, -amount)
        if overdraft is not None:
            overdraft.is_transfer = overdraft.is_transfer_ignored = True
            added += 1
    return added


@dataclass
class _Added:
    imported: int = 0
    merged: int = 0


def _merge_or_flag(db: Session, run: ImportRun, original: BankTransaction, tx: BankTransaction,
                   claimed: set[int]) -> tuple[bool, int | None]:
    """Saisie que l'opération recouvre : (True, None) fusionnée ; (False, id) doublon possible ; (False, None) aucune."""
    found = bank_merge.find_manual_for(db, run.account.id, tx.date, tx.type, tx.amount, tx.merchant, exclude=claimed)
    if found is None:
        return False, None
    result, manual = found
    claimed.add(manual.id)
    if not result.sure:
        return False, manual.id
    run.release(row_keys(manual))
    side = bank_merge.bank_side(tx.external_ref, tx.date, tx.merchant, note=tx.note or None,
                                import_key=duplicate_key(tx.date, tx.amount, tx.merchant, tx.type),
                                money=(tx.amount, original.amount, original.currency))
    bank_merge.absorb(manual, side, manual.original_merchant)
    return True, None


def _add_transactions(db: Session, run: ImportRun, account: Account,
                      pairs: list[tuple[BankTransaction, BankTransaction]]) -> _Added:
    keys_by_ref = import_repo.keys_by_external_ref(db, account.id)
    known = set(keys_by_ref)
    for ref in known & {converted.external_ref for _, converted in pairs}:
        run.release(keys_by_ref[ref])  # avant la boucle : la banque peut renvoyer le nouvel achat en premier
    claimed: set[int] = set()
    added = _Added()
    for original, converted in pairs:
        if converted.external_ref and converted.external_ref in known:
            continue
        merged, duplicate_of = _merge_or_flag(db, run, original, converted, claimed)
        if merged:
            known.add(converted.external_ref or "")
            added.merged += 1
            continue
        try:
            transaction = _add_row(db, run, converted.date, converted.type, converted.merchant, converted.amount,
                                   converted.note)
        except (ValueError, DomainError) as exc:  # avant le Solde Initial du compte : ignorée, pas bloquante
            logger.warning("Synchro bancaire : ligne ignorée (compte %s) : %s", account.id, exc)
            continue
        if transaction is None:  # doublon d'une ligne déjà importée (CSV)
            continue
        transaction.external_ref = converted.external_ref
        transaction.original_amount, transaction.currency = original.amount, original.currency
        transaction.possible_duplicate_of_id = duplicate_of
        if converted.external_ref:
            known.add(converted.external_ref)
        added.imported += 1
    return added


def _record_balance(db: Session, link: BankLink, account: Account, bank: float | None, now: datetime) -> None:
    link.bank_balance, link.balance_gap = bank, None
    if bank is None:
        return
    last = balances_repo.latest_transaction(db, account.id, before=end_of_today())
    gap = round(bank - (last.running_balance if last else 0.0), 2)
    if abs(gap) <= BALANCE_TOLERANCE:
        mark_verified(account, now)
    else:
        link.balance_gap = gap


async def _bank_balance(db: Session, account: Account, balances: list[dict[str, Any]]) -> float | None:
    picked = pick_balance(balances)
    if picked is None:
        return None
    return round(await _in_account_currency(db, account, picked[0], picked[1], today_local()), 2)


async def _synchronize(db: Session, link: BankLink, session: BankSession, account: Account,
                       psu: dict[str, str] | None, now: datetime) -> int:
    """Lit la banque puis écrit tout (sans commit) ; lève `EnableBankingError` avant toute écriture."""
    if session.status != "active":
        raise EnableBankingError("REVOKED_SESSION" if session.status == "revoked" else "EXPIRED_SESSION", 401)
    window = _window(db, link, account)
    async with config.open_client(db) as client:
        rows = await client.transactions(link.account_uid, window.date_from, psu=psu)
        balances = await client.balances(link.account_uid, psu=psu)
    deleted = repo.deleted_refs(db, account.id)
    parsed = [tx for row in rows if (tx := parse_transaction(row)) and tx.external_ref not in deleted]
    if window.after is not None:
        parsed = [tx for tx in parsed if tx.date.date() > window.after]
    parsed.sort(key=lambda tx: tx.date)
    pairs = [(tx, replace(tx, amount=await _in_account_currency(db, account, tx.amount, tx.currency, tx.date.date())))
             for tx in parsed]
    bank = await _bank_balance(db, account, balances)
    run = start_run(db, account)
    imported = 0
    if window.empty and bank is not None:
        imported += _add_initial(db, run, window.date_from, initial_balance(bank, [c for _, c in pairs]))
    added = _add_transactions(db, run, account, pairs)
    imported += added.imported
    db.flush()  # autoflush désactivé : le recalcul doit voir les lignes ajoutées
    if imported or added.merged:
        record_activity(account)
        recalculate_running_balances(db, account.id)
    _record_balance(db, link, account, bank, now)
    link.last_imported, link.last_merged, link.synced_until, link.last_error = imported, added.merged, now, None
    return imported


def _record_failure(link: BankLink, session: BankSession, exc: EnableBankingError) -> None:
    if exc.code in EXPIRED_CODES:
        session.status, key = "expired", "errors.banking_session_expired"
    elif exc.code == "REVOKED_SESSION":
        session.status, key = "revoked", "errors.banking_session_revoked"
    elif exc.credentials_refused:
        key = "errors.banking_credentials_refused"
    elif exc.code == "ASPSP_RATE_LIMIT_EXCEEDED" or exc.status == 429:
        key = "errors.banking_rate_limited"
    elif exc.code in OUTAGE_CODES or exc.status >= 500:
        key = "errors.banking_bank_error"
    else:
        key = "errors.banking_sync_failed"
    link.last_error = tr(key)


async def sync_link(db: Session, account_id: int, psu: dict[str, str] | None = None) -> BankLinkRead:
    """Synchronise le compte lié ; une erreur est enregistrée dans `last_error`, jamais levée (sauf lien inconnu).

    `psu` (adresse IP et navigateur de l'utilisateur) : lecture lancée par l'utilisateur, hors quota d'arrière-plan."""
    link = repo.link_by_account(db, account_id)
    account = account_repo.get(db, account_id)
    session = repo.get_session(db, link.session_id) if link else None
    if link is None or account is None or session is None:
        raise NotFoundError(tr("errors.banking_link_not_found"))
    now = utcnow_naive()
    imported = 0
    try:
        imported = await _synchronize(db, link, session, account, psu, now)
    except EnableBankingError as exc:
        logger.warning("Synchro bancaire du compte %s en échec : %s", account_id, exc)
        db.rollback()
        _record_failure(link, session, exc)
    except BusinessRuleError as exc:  # application non configurée, clé illisible
        db.rollback()
        link.last_error = exc.detail
    except Exception:  # taux de change manquant, réponse inattendue : rien d'écrit, la trace est journalisée
        logger.exception("Synchro bancaire du compte %s en échec", account_id)
        db.rollback()
        link.last_error = tr("errors.banking_sync_failed")
    link.last_sync_at = now
    db.commit()  # un seul commit, après le recalcul des soldes
    if imported:
        reconcile_provisional(db)  # un vrai versement d'aide remplace son entrée provisoire
        await auto_link_transfers(db)
    if link.last_error is None:
        await match_expected(db)  # récurrences reconnues, au lieu d'être générées
    return to_read(link, session)
