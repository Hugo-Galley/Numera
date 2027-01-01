"""Import CSV : aperçu et import idempotent d'un relevé dans un compte.

Doublon = (compte, date, montant, marchand, type) déjà présent en base, en nombre d'exemplaires :
deux lignes identiques d'un même fichier sont légitimes. Le solde courant part de la dernière
transaction du compte, puis tout le compte est recalculé si au moins une ligne est importée.
Une ligne en devise est convertie au taux de son jour (`import_currency.py`), refusée sans taux, jamais prise au pair.
"""
import json
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, DomainError, NotFoundError
from app.core.i18n import tr
from app.core.logging import get_logger
from app.domain.category_roles import suggested_role
from app.domain.csv_import import (
    ImportRowError,
    ParsedRow,
    apply_import_rules,
    duplicate_key,
    is_blank,
    parse_row,
)
from app.domain.finance import apply_transaction_to_balance, month_label_from_date
from app.domain.import_profiles import parse_file
from app.models.account import Account
from app.models.category import Category
from app.models.import_log import ImportLog
from app.models.transaction import Transaction
from app.repositories.budget import categorization_rules as rule_repo
from app.repositories.budget import imports as repo
from app.repositories.comptes import accounts as account_repo
from app.repositories.comptes import balances as balances_repo
from app.services.budget import merchants as merchant_service
from app.services.budget.balances import recalculate_running_balances
from app.services.budget.benefit_generation import reconcile_provisional
from app.services.budget.import_currency import Converted, account_amount, convert_rows
from app.services.budget.import_profiles import list_profiles
from app.services.budget.transfers import auto_link_transfers
from app.services.comptes.activity import record_activity

logger = get_logger(__name__)

MAX_ERROR_DETAILS = 50
MAX_ERROR_SAMPLES = 10


def get_import_logs(db: Session, limit: int) -> list[ImportLog]:
    return repo.recent_logs(db, limit)


def _require_account(db: Session, account_id: int) -> Account:
    account = account_repo.get(db, account_id)
    if not account:
        raise NotFoundError(tr("errors.account_not_found"))
    return account


ParsedLine = tuple[dict[str, str], ParsedRow | ImportRowError]


def _parse_rows(rows: list[dict[str, str]]) -> list[ParsedLine]:
    """Chaque ligne non vide avec sa lecture, ou le motif qui la rend inexploitable."""
    lines: list[ParsedLine] = []
    for row in rows:
        if is_blank(row):
            continue  # ligne vide ou « ;;;; » : ni importée ni comptée en erreur
        try:
            lines.append((row, parse_row(row)))
        except ImportRowError as exc:
            lines.append((row, exc))
    return lines


async def _convert(db: Session, account: Account, lines: list[ParsedLine]) -> Converted:
    return await convert_rows(db, account, (parsed for _, parsed in lines if isinstance(parsed, ParsedRow)))


@dataclass
class _PreviewTotals:
    """Ce que l'import ajouterait : lignes lues, doublons déjà en base, montants des seules lignes nouvelles."""
    invalid: int = 0
    duplicates: int = 0
    total_in: float = 0.0
    total_out: float = 0.0
    dates: list[datetime] = field(default_factory=list)
    repeated: Counter[str] = field(default_factory=Counter)

    def refuse(self, line: dict[str, Any], reason: ImportRowError) -> dict[str, Any]:
        self.invalid += 1
        line["error"] = str(reason)
        return line


def _preview_row(row: dict[str, str], parsed: ParsedRow | ImportRowError, totals: _PreviewTotals,
                 existing: Counter[str], account: Account | None, converted: Converted) -> dict[str, Any]:
    """Ligne d'aperçu ; met à jour les totaux. Même clé de doublon que l'import (valeurs brutes, en nombre
    d'exemplaires) et même conversion, sans rien écrire."""
    line = {"line": int(row.get("_line") or 0), "Date": row.get("Date"), "Type": row.get("Type"),
            "Commercant": row.get("Commercant"), "Categorie": row.get("Categorie"), "Montant": row.get("Montant"),
            "error": None, "duplicate": False}
    if isinstance(parsed, ImportRowError):
        return totals.refuse(line, parsed)
    line["Type"] = parsed.type
    key = duplicate_key(parsed.date, parsed.amount, parsed.merchant, parsed.type)
    totals.repeated[key] += 1
    duplicate = totals.repeated[key] <= existing[key]
    try:
        amount = parsed.amount if account is None or duplicate else account_amount(parsed, account, converted)
    except ImportRowError as exc:
        return totals.refuse(line, exc)
    totals.dates.append(parsed.date)
    if amount != parsed.amount:  # converti : l'aperçu montre ce qui sera enregistré, dans la devise du compte
        line["Montant"] = f"{-amount if parsed.type == 'Sortie' else amount:.2f}"
    if duplicate:
        totals.duplicates += 1
        line["duplicate"] = True
    elif parsed.type in ("Entree", "Interets"):
        totals.total_in += amount
    elif parsed.type == "Sortie":
        totals.total_out += amount
    return line


def _currency_warning(rows: list[dict[str, str]], account: Account | None) -> list[str]:
    currencies = sorted({(r.get("Devise") or "").strip().upper() for r in rows} - {""})
    if len(currencies) > 1 or (account and currencies and currencies != [account.currency.upper()]):
        return [tr("import.warn_currency", file_currency="/".join(currencies),
                   account_currency=account.currency if account else "?")]
    return []


async def preview_import(db: Session, read_content: Callable[[], Awaitable[bytes]], filename: str | None,
                         sample_size: int, account_id: int | None = None, profile: str = "auto") -> dict[str, Any]:
    """Aperçu sans rien écrire dans le compte (seuls des taux de change sont mis en cache). Avec `account_id`, les
    doublons sont comptés face aux transactions du compte et les lignes en devise sont converties."""
    account = _require_account(db, account_id) if account_id else None
    parsed = parse_file(await read_content(), list_profiles(), profile)
    category_names = set(repo.categories_by_name(db))
    unknown = sorted({
        name for row in parsed.rows if (name := (row.get("Categorie") or "").strip()) and name not in category_names
    })
    parsed_rows = _parse_rows(parsed.rows)
    rows = [row for row, _ in parsed_rows]
    converted = await _convert(db, account, parsed_rows) if account else {}
    existing = repo.existing_keys(db, account.id) if account else Counter()
    totals = _PreviewTotals()
    lines = [_preview_row(row, line, totals, existing, account, converted) for row, line in parsed_rows]
    valid = len(rows) - totals.invalid
    return {
        "filename": filename,
        "profile": ({"id": parsed.profile.id, "name": parsed.profile.name, "verified": parsed.profile.verified,
                     "detected": parsed.detected} if parsed.profile else None),
        "total_rows": len(rows),
        "invalid_rows": totals.invalid,
        "ignored_rows": parsed.ignored,
        "duplicate_rows": totals.duplicates,
        "new_rows": valid - totals.duplicates,
        "first_date": min(totals.dates).date().isoformat() if totals.dates else None,
        "last_date": max(totals.dates).date().isoformat() if totals.dates else None,
        "total_in": round(totals.total_in, 2),
        "total_out": round(totals.total_out, 2),
        "warnings": _preview_warnings(rows, totals.repeated) + _currency_warning(rows, account),
        "delimiter": parsed.delimiter,
        "raw_headers": parsed.raw_headers,
        "preview": lines[:sample_size],
        "unknown_categories": unknown,
    }


def _preview_warnings(rows: list[dict[str, Any]], repeated: Counter[Any]) -> list[str]:
    warnings: list[str] = []
    if not any((r.get("Type") or "").strip() for r in rows):
        warnings.append(tr("import.warn_no_type"))
    repeated_in_file = sum(count - 1 for count in repeated.values() if count > 1)
    if repeated_in_file:
        warnings.append(tr("import.warn_repeated", count=repeated_in_file))
    return warnings


@dataclass
class ImportRun:
    """État d'un import en cours : compteurs, catégories connues, détection de doublons."""
    account: Account
    categories: dict[str, Category]
    mapping: dict[str, Any]
    create_missing_categories: bool
    existing_counts: Counter[str]
    initial_balance_date: datetime | None  # Solde Initial du compte ou du fichier
    earliest_date: datetime | None  # plus ancienne transaction du compte ou déjà importée
    running_balance: float
    rules: list[Any] = field(default_factory=list)
    reimbursement_ids: dict[str, int] = field(default_factory=dict)
    converted: Converted = field(default_factory=dict)
    imported: int = 0
    skipped: int = 0
    errors: int = 0
    created_categories: int = 0
    merchant_ids: dict[str, int] = field(default_factory=dict)
    seen_in_file: Counter[str] = field(default_factory=Counter)
    error_samples: list[str] = field(default_factory=list)
    error_details: list[dict[str, Any]] = field(default_factory=list)

    def release(self, keys: set[str]) -> None:
        """Ligne en base déjà attribuée à une autre opération reçue : elle ne sert plus de doublon."""
        self.existing_counts.subtract(keys)

    def record_error(self, line: int, reason: str) -> None:
        self.errors += 1
        if len(self.error_details) < MAX_ERROR_DETAILS:
            self.error_details.append({"line": line, "reason": reason})
        if len(self.error_samples) < MAX_ERROR_SAMPLES:
            self.error_samples.append(f"Ligne {line} : {reason}")


def _parse_mapping(category_mapping: str | None) -> dict[str, Any]:
    if not category_mapping:
        return {}
    try:
        mapping: dict[str, Any] = json.loads(category_mapping)
        return mapping
    except ValueError:  # JSONDecodeError
        raise BusinessRuleError(tr("errors.category_mapping_json")) from None


def _create_category(db: Session, run: ImportRun, name: str) -> Category:
    category = Category(name=name, type="depense", role=suggested_role(name))
    repo.add(db, category)
    run.categories[name] = category
    run.created_categories += 1
    return category


def _resolve_category(db: Session, run: ImportRun, csv_name: str) -> int | None:
    """Catégorie d'une ligne : correspondance manuelle (id, « CREATE » ou nom), sinon même nom,
    créé si `create_missing_categories`."""
    target = run.mapping.get(csv_name)
    if target:
        if isinstance(target, int):
            return target
        if target == "CREATE":
            return (run.categories.get(csv_name) or _create_category(db, run, csv_name)).id
        category = run.categories.get(target)
        if category:
            return category.id
    category = run.categories.get(csv_name)
    if not category and run.create_missing_categories:
        category = _create_category(db, run, csv_name)
    return category.id if category else None


def _resolve_merchant_id(db: Session, run: ImportRun, name: str | None) -> int | None:
    """Marchand canonique d'une règle (créé au besoin, une seule fois par import)."""
    if name and name not in run.merchant_ids:
        run.merchant_ids[name] = merchant_service.get_or_create_by_name(db, name).id
    return run.merchant_ids[name] if name else None


def import_row(db: Session, run: ImportRun, parsed: ParsedRow, raw_date: str | None,
               default_note: str = "Imported CSV") -> Transaction | None:
    """Ajoute la ligne au compte (règles de catégorisation, marchand canonique, doublon, ordre du Solde Initial) ;
    None si c'est un doublon. Partagé par l'import CSV et la synchro bancaire (`services/comptes/banking/`)."""
    category_id, tx_type, merchant_name = apply_import_rules(
        run.rules, parsed.merchant, parsed.note, parsed.type, run.reimbursement_ids)
    # Doublon : clé sur les valeurs brutes du fichier (avant règles), détecté avant toute création de catégorie
    # (un fichier 100 % doublons ne crée rien)
    key = duplicate_key(parsed.date, parsed.amount, parsed.merchant, parsed.type)
    run.seen_in_file[key] += 1
    if run.seen_in_file[key] <= run.existing_counts[key]:
        run.skipped += 1
        return None
    amount = account_amount(parsed, run.account, run.converted)
    if not category_id and parsed.category_name:
        category_id = _resolve_category(db, run, parsed.category_name)
    _check_initial_balance_order(run, tx_type, parsed.date, raw_date)

    run.running_balance = apply_transaction_to_balance(run.running_balance, tx_type, amount)
    transaction = Transaction(
        account_id=run.account.id,
        date=parsed.date,
        month_label=month_label_from_date(parsed.date),
        type=tx_type,
        merchant=parsed.merchant,
        original_merchant=parsed.merchant,
        original_type=parsed.type,
        import_key=key,
        merchant_id=_resolve_merchant_id(db, run, merchant_name),
        category_id=category_id,
        amount=amount,
        currency=parsed.currency or run.account.currency,
        original_amount=parsed.amount,
        running_balance=run.running_balance,
        note=parsed.note or default_note,
    )
    db.add(transaction)
    run.imported += 1
    run.earliest_date = min(run.earliest_date or parsed.date, parsed.date)
    return transaction


def _check_initial_balance_order(run: ImportRun, tx_type: str, date: datetime, raw_date: str | None) -> None:
    """Le Solde Initial remet le solde à zéro à sa date : il est unique et c'est la première transaction
    du compte (même règle que `validate_solde_initial`), qu'il soit déjà en base ou dans le fichier."""
    if tx_type == "Solde Initial":
        if run.initial_balance_date is not None:
            raise ValueError(tr("import.row_initial_exists", value=raw_date))
        if run.earliest_date is not None and date >= run.earliest_date:
            raise ValueError(tr("errors.initial_balance_first"))
        run.initial_balance_date = date
    elif run.initial_balance_date is not None and date <= run.initial_balance_date:
        raise ValueError(tr("import.row_before_initial", value=raw_date))


def _log_import(db: Session, run: ImportRun, filename: str | None, delimiter: str, raw_headers: list[str]) -> None:
    summary = {
        "filename": filename,
        "account_id": run.account.id,
        "created_categories": run.created_categories,
        "delimiter": delimiter,
        "raw_headers": raw_headers,
        "error_samples": run.error_samples,
        "error_details": run.error_details,
    }
    db.add(ImportLog(
        source_file=filename or "unknown.csv",
        imported_count=run.imported,
        skipped_count=run.skipped,
        error_count=run.errors,
        summary_json=json.dumps(summary),
    ))


def start_run(db: Session, account: Account, mapping: dict[str, Any] | None = None,
              create_missing_categories: bool = False) -> ImportRun:
    last = balances_repo.latest_transaction(db, account.id)
    return ImportRun(
        account=account,
        categories=repo.categories_by_name(db),
        mapping=mapping or {},
        create_missing_categories=create_missing_categories,
        existing_counts=repo.existing_keys(db, account.id),
        initial_balance_date=repo.initial_balance_date(db, account.id),
        earliest_date=repo.earliest_date(db, account.id),
        running_balance=last.running_balance if last else 0.0,
        rules=rule_repo.list_for_application(db),
        reimbursement_ids=rule_repo.reimbursement_category_ids(db),
    )


async def commit_import(db: Session, account_id: int, read_content: Callable[[], Awaitable[bytes]],
                        filename: str | None, create_missing_categories: bool, category_mapping: str | None,
                        profile: str = "auto") -> dict[str, Any]:
    """Importe le fichier dans le compte ; `read_content` n'est lu qu'après validation du compte et du mapping."""
    logger.info(f"Starting CSV import: file={filename}, account_id={account_id}")
    account = _require_account(db, account_id)
    mapping = _parse_mapping(category_mapping)
    parsed = parse_file(await read_content(), list_profiles(), profile)
    delimiter, raw_headers = parsed.delimiter, parsed.raw_headers
    lines = _parse_rows(parsed.rows)
    converted = await _convert(db, account, lines)  # réseau : avant toute écriture

    run = start_run(db, account, mapping, create_missing_categories)
    run.converted = converted
    for row, parsed_row in lines:
        line = int(row.get("_line") or 0)
        if isinstance(parsed_row, ImportRowError):
            run.record_error(line, str(parsed_row))
            continue
        try:
            import_row(db, run, parsed_row, row.get("Date"))
        except (ValueError, DomainError) as exc:  # ImportRowError (devise sans taux) ou refus métier
            run.record_error(line, str(exc))

    _log_import(db, run, filename, delimiter, raw_headers)
    db.flush()  # autoflush désactivé : les lignes doivent être en base pour que le recalcul les voie
    if run.imported > 0:
        recalculate_running_balances(db, account_id)
        record_activity(account)
    db.commit()  # un seul commit, après le recalcul : jamais de lignes enregistrées avec un solde faux
    if run.imported > 0:
        reconcile_provisional(db)  # un vrai versement d'aide remplace son entrée provisoire
        await auto_link_transfers(db)

    logger.info(
        f"Import finished: file={filename}, imported={run.imported}, "
        f"skipped={run.skipped}, errors={run.errors}, created_categories={run.created_categories}"
    )
    return {
        "imported": run.imported,
        "skipped": run.skipped,
        "errors": run.errors,
        "created_categories": run.created_categories,
        "error_samples": run.error_samples,
        "error_details": run.error_details,
    }
