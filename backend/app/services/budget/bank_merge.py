"""Rapprochement d'une saisie (manuelle, générée ou importée en CSV) et d'une opération de la synchro bancaire.

Une fusion garde une seule ligne : les champs saisis par l'utilisateur (date, libellé, catégorie, note, tags, liens)
et l'identité bancaire (`external_ref`, libellé de la banque dans `original_merchant`). Le côté banque est conservé
dans `bank_merge` pour pouvoir séparer les deux lignes (`unmerge`). Règle de confiance : `domain/bank_matching.py`.
Les deux clés de doublon survivent (`row_keys`) : ni le relevé CSV rejoué ni la banque ne recréent la ligne."""
from collections import defaultdict
from datetime import datetime
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.core.i18n import tr
from app.domain.bank_matching import FX_TOLERANCE, BankMatch, MatchLine, match, match_foreign
from app.domain.csv_import import duplicate_key
from app.domain.finance import month_label_from_date
from app.models.transaction import Transaction
from app.repositories.budget import transactions as repo
from app.repositories.comptes import banking as bank_repo
from app.services.budget import reimbursements as remb
from app.services.budget.balances import recalculate_running_balances
from app.services.budget.splits import check_split_compatible
from app.services.budget.transactions import require


def bank_side(external_ref: str | None, date: datetime, merchant: str, merchant_id: int | None = None,
              category_id: int | None = None, note: str | None = None, *, import_key: str | None = None,
              money: tuple[float, float, str] | None = None) -> dict[str, Any]:
    """Instantané du côté banque, stocké dans `bank_merge` ; `money` = (montant débité, montant et devise d'origine)."""
    side: dict[str, Any] = {"external_ref": external_ref, "date": date.isoformat(), "merchant": merchant, "merchant_id": merchant_id,
            "category_id": category_id, "note": note, "import_key": import_key}
    if money is not None:
        side["amount"], side["original_amount"], side["currency"] = money
    return side


def snapshot(bank: Transaction) -> dict[str, Any]:
    label = bank.original_merchant or bank.merchant
    key = bank.import_key or duplicate_key(bank.date, bank.amount, label, bank.original_type or bank.type)
    return bank_side(bank.external_ref, bank.date, label, bank.merchant_id, bank.category_id, bank.note,
                     import_key=key, money=(bank.amount, bank.original_amount, bank.currency))


def absorb(survivor: Transaction, side: dict[str, Any], previous_original_merchant: str | None) -> None:
    """La ligne qui reste prend l'identité bancaire ; sans flush ni recalcul."""
    survivor.external_ref = side["external_ref"]
    survivor.original_merchant = side["merchant"]
    survivor.bank_merge = {**side, "previous_original_merchant": previous_original_merchant}
    survivor.possible_duplicate_of_id = None
    if survivor.import_key == side.get("import_key"):  # ligne bancaire complétée : cette clé est celle de la banque
        survivor.import_key = None


def _set_amount(db: Session, tx: Transaction, amount: float) -> None:
    """Change le montant d'une ligne ; refusé s'il casserait ses remboursements ou son découpage."""
    remb.check_transaction_change(db, tx, tx.type, amount)
    check_split_compatible(tx, tx.type, amount, tx.is_transfer)
    tx.amount = amount


def merge_lines(db: Session, survivor: Transaction, bank: Transaction) -> None:
    """La saisie `survivor` absorbe l'opération bancaire `bank` (supprimée) ; soldes recalculés, sans commit.

    Montants différents (saisie en devise) : le débit réel de la banque l'emporte, la saisie garde sa devise."""
    side, previous = snapshot(bank), survivor.original_merchant
    if round(bank.amount, 2) != round(survivor.amount, 2):
        side["previous_amount"] = survivor.amount
        _set_amount(db, survivor, bank.amount)
    db.delete(bank)
    db.flush()  # libère la référence bancaire (index unique) avant de la poser sur la saisie
    absorb(survivor, side, previous)
    db.flush()
    recalculate_running_balances(db, survivor.account_id)


def _line(tx: Transaction) -> MatchLine:
    return MatchLine(id=tx.id, date=tx.date, type=tx.type, amount=tx.amount, merchant=tx.merchant,
                     merchant_id=tx.merchant_id)


def _pick(target: MatchLine, candidates: list[Transaction]) -> tuple[BankMatch, Transaction] | None:
    by_id = {c.id: c for c in candidates if c.id != target.id}
    found = match(target, [_line(c) for c in by_id.values()])
    return (found, by_id[found.candidate_id]) if found else None


def find_manual_for(db: Session, account_id: int, date: datetime, tx_type: str, amount: float, merchant: str,
                    exclude: set[int] | None = None) -> tuple[BankMatch, Transaction] | None:
    """Saisie que l'opération bancaire décrite recouvre, avec la confiance du rapprochement ; `exclude` : saisies
    déjà rapprochées pendant la même synchro. À défaut, saisie en devise de montant proche (toujours un doute)."""
    target = MatchLine(id=0, date=date, type=tx_type, amount=amount, merchant=merchant)
    skipped = exclude or set()
    candidates = repo.bank_match_candidates(db, account_id, tx_type, amount, date, bank_lines=False)
    exact = _pick(target, [c for c in candidates if c.id not in skipped])
    if exact is not None:
        return exact
    foreign = {c.id: c for c in repo.foreign_match_candidates(db, account_id, tx_type, amount, date, FX_TOLERANCE)
               if c.id not in skipped}
    found = match_foreign(target, [_line(c) for c in foreign.values()])
    return (found, foreign[found.candidate_id]) if found else None


def find_bank_for(db: Session, account_id: int, date: datetime, tx_type: str, amount: float,
                  merchant: str) -> tuple[BankMatch, Transaction] | None:
    """Opération bancaire pas encore fusionnée que la saisie décrite recouvre."""
    candidates = repo.bank_match_candidates(db, account_id, tx_type, amount, date, bank_lines=True)
    return _pick(MatchLine(id=0, date=date, type=tx_type, amount=amount, merchant=merchant), candidates)


def unmerge(db: Session, transaction_id: int) -> Transaction:
    """Sépare une ligne fusionnée : l'opération bancaire est recréée, la saisie n'est plus jamais proposée."""
    kept = require(db, transaction_id)
    side = kept.bank_merge
    if not side:
        raise BusinessRuleError(tr("errors.bank_merge_not_merged"))
    kept.external_ref, kept.bank_merge, kept.bank_match_ignored = None, None, True
    kept.original_merchant = side.get("previous_original_merchant")
    amount = side.get("amount", kept.amount)
    if side.get("previous_amount") is not None:
        _set_amount(db, kept, side["previous_amount"])
    db.flush()  # libère la référence bancaire avant de la reposer sur la ligne recréée
    day = datetime.fromisoformat(side["date"])
    bank = Transaction(
        account_id=kept.account_id, date=day, month_label=month_label_from_date(day), type=kept.type,
        merchant=side["merchant"], original_merchant=side["merchant"], original_type=kept.type,
        merchant_id=side.get("merchant_id"), category_id=side.get("category_id"), note=side.get("note"),
        amount=amount, currency=side.get("currency", kept.currency),
        original_amount=side.get("original_amount", kept.original_amount), running_balance=0.0,
        external_ref=side["external_ref"], bank_match_ignored=True, import_key=side.get("import_key"),
    )
    db.add(bank)
    db.flush()
    recalculate_running_balances(db, kept.account_id)
    db.commit()
    db.refresh(bank)
    return bank


def remember_deleted(db: Session, transactions: list[Transaction]) -> None:
    """Opérations bancaires que l'utilisateur supprime : leur référence est retenue, la synchro ne les recrée pas.
    Sans commit ; à appeler avant la suppression."""
    refs: dict[int, set[str]] = defaultdict(set)
    for tx in transactions:
        if tx.external_ref:
            refs[tx.account_id].add(tx.external_ref)
    for account_id, external_refs in refs.items():
        bank_repo.remember_deleted(db, account_id, external_refs)


def keep_both(db: Session, transaction_id: int) -> None:
    """Doublon possible écarté : les deux lignes restent, la saisie n'est plus proposée."""
    bank = require(db, transaction_id)
    if bank.possible_duplicate_of is not None:
        bank.possible_duplicate_of.bank_match_ignored = True
    bank.possible_duplicate_of_id = None
    db.commit()


def merge_duplicate(db: Session, transaction_id: int) -> Transaction:
    """Doublon possible confirmé : la saisie absorbe l'opération bancaire."""
    bank = require(db, transaction_id)
    manual = bank.possible_duplicate_of
    if manual is None:
        raise BusinessRuleError(tr("errors.bank_merge_no_duplicate"))
    merge_lines(db, manual, bank)
    db.commit()
    db.refresh(manual)
    return manual


def bank_match(db: Session, account_id: int, date: datetime, tx_type: str, amount: float,
               merchant: str) -> tuple[Literal["sure", "doubt", "none"], Transaction | None]:
    """Confiance (`sure`, `doubt`, `none`) et opération bancaire proposée pour une saisie en cours."""
    found = find_bank_for(db, account_id, date, tx_type, amount, merchant)
    if found is None:
        return "none", None
    result, bank = found
    return ("sure" if result.sure else "doubt"), bank
