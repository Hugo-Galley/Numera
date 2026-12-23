"""Calculs purs de la connexion bancaire Enable Banking : lecture d'une transaction, choix du solde, statut d'une
session, appariement des comptes d'une session renouvelée, Solde Initial du premier passage."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

MAX_CONSENT = timedelta(days=180)
# Solde de référence, du plus au moins fiable : clôture comptabilisée, intrajournalier, attendu, disponibles
BALANCE_PREFERENCE = ("CLBD", "ITBD", "XPCD", "ITAV", "CLAV")
MERCHANT_MAX = 120
NOTE_MAX = 255
UNKNOWN_MERCHANT = "Inconnu"  # même libellé que l'import CSV (donnée, jamais affichée traduite)


@dataclass(frozen=True)
class BankTransaction:
    external_ref: str | None
    date: datetime
    type: str  # Entree | Sortie
    amount: float  # toujours positif
    currency: str
    merchant: str
    note: str


def _name(party: Any) -> str:
    return str(party.get("name") or "").strip() if isinstance(party, dict) else ""


def _label(row: dict[str, Any], credit: bool, remittance: str) -> str:
    counterpart = _name(row.get("debtor") if credit else row.get("creditor"))
    code = row.get("bank_transaction_code")
    description = str(code.get("description") or "").strip() if isinstance(code, dict) else ""
    return (counterpart or remittance or description or UNKNOWN_MERCHANT)[:MERCHANT_MAX]


def parse_transaction(row: dict[str, Any]) -> BankTransaction | None:
    """Transaction comptabilisée (`BOOK`) en transaction Numera ; None si en attente ou inexploitable."""
    if row.get("status", "BOOK") != "BOOK":
        return None
    raw_date = row.get("booking_date") or row.get("value_date") or row.get("transaction_date")
    money = row.get("transaction_amount") or {}
    try:
        day = datetime.fromisoformat(str(raw_date)[:10])
        amount = abs(float(str(money.get("amount"))))
    except (TypeError, ValueError):
        return None
    if amount == 0:
        return None
    credit = row.get("credit_debit_indicator") == "CRDT"
    lines = row.get("remittance_information") or []
    remittance = " ".join(str(line).strip() for line in lines if str(line).strip()) if isinstance(lines, list) else ""
    reference = str(row.get("entry_reference") or "").strip() or None
    return BankTransaction(external_ref=reference, date=day, type="Entree" if credit else "Sortie",
                           amount=round(amount, 2), currency=str(money.get("currency") or "EUR").upper(),
                           merchant=_label(row, credit, remittance), note=remittance[:NOTE_MAX])


def iban_hint(iban: str | None) -> str:
    """« FR76…0143 » : assez pour reconnaître le compte, sans afficher l'IBAN entier."""
    value = (iban or "").replace(" ", "")
    return f"{value[:4]}…{value[-4:]}" if len(value) > 8 else value


def pick_balance(balances: list[dict[str, Any]]) -> tuple[float, str] | None:
    by_type = {str(b.get("balance_type") or ""): b.get("balance_amount") or {} for b in balances}
    for balance_type in BALANCE_PREFERENCE:
        money = by_type.get(balance_type)
        if money:
            try:
                return float(str(money.get("amount"))), str(money.get("currency") or "EUR").upper()
            except (TypeError, ValueError):
                continue
    return None


def consent_valid_until(now: datetime, maximum_validity_s: int | None) -> datetime:
    """Validité demandée pour un consentement : celle que la banque permet, 180 jours au plus."""
    if not maximum_validity_s:
        return now + MAX_CONSENT
    return now + min(timedelta(seconds=maximum_validity_s), MAX_CONSENT)


def session_status(stored: str, valid_until: datetime | None, now: datetime) -> str:
    if stored == "active" and valid_until is not None and valid_until <= now:
        return "expired"
    return stored


def match_accounts(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> dict[str, str]:
    """Ancien uid → nouvel uid d'un même compte : empreinte d'identification, sinon IBAN."""
    matches: dict[str, str] = {}
    for previous in old:
        for field in ("identification_hash", "iban"):
            value = previous.get(field)
            found = next((n["uid"] for n in new if value and n.get(field) == value), None)
            if found:
                matches[previous["uid"]] = found
                break
    return matches


def initial_balance(bank_balance: float, transactions: list[BankTransaction]) -> float:
    """Solde avant la première transaction importée, pour que le solde final égale celui de la banque."""
    flow = sum(tx.amount if tx.type == "Entree" else -tx.amount for tx in transactions)
    return round(bank_balance - flow, 2)
