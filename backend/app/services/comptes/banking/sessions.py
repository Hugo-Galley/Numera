"""Banques disponibles, consentement (redirection vers la banque), sessions et leur renouvellement.

Parcours : `authorize` crée une session `pending` avec un `state` aléatoire et renvoie l'URL de la banque ;
la banque renvoie l'utilisateur sur `/banking/callback?code&state`, d'où le frontend appelle `complete_session`.
Avec `renew_session_id`, les liens de l'ancienne session passent sur la nouvelle (même compte : empreinte
d'identification, sinon IBAN) puis l'ancienne est supprimée chez Enable Banking et en base."""
import copy
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.i18n import tr
from app.core.logging import get_logger
from app.core.time import utcnow_naive
from app.domain.banking import consent_valid_until, iban_hint, match_accounts, session_status
from app.integrations.enable_banking import EnableBankingClient, EnableBankingError
from app.models.bank_connection import BankLink, BankSession
from app.repositories.comptes import banking as repo
from app.schemas.banking import AspspRead, BankAccountRead, BankSessionRead
from app.services.budget.recurring import skip_past_occurrences
from app.services.comptes.banking import config

logger = get_logger(__name__)

ASPSP_CACHE_TTL = timedelta(hours=24)
PENDING_TTL = timedelta(days=1)
_ASPSP_CACHE: dict[tuple[str, str], tuple[datetime, list[AspspRead]]] = {}


def clear_aspsp_cache() -> None:
    _ASPSP_CACHE.clear()


async def _fetch_aspsps(db: Session, client: EnableBankingClient, country: str) -> list[AspspRead]:
    try:
        rows = await client.aspsps(country)
    except EnableBankingError as exc:
        logger.warning("Enable Banking : liste des banques indisponible (%s)", exc)
        raise config.refusal(db, exc) from exc
    return [AspspRead(name=str(r.get("name") or ""), country=str(r.get("country") or country),
                      logo=r.get("logo") or None, maximum_consent_validity=r.get("maximum_consent_validity"))
            for r in rows if r.get("name")]


async def list_aspsps(db: Session, country: str) -> list[AspspRead]:
    """Banques d'un pays, en cache mémoire 24 h (par application : changer d'identifiant relit la liste)."""
    key = (config.cache_scope(db), country)
    cached = _ASPSP_CACHE.get(key)
    if cached and utcnow_naive() - cached[0] < ASPSP_CACHE_TTL:
        return copy.deepcopy(cached[1])
    async with config.open_client(db) as client:
        banks = await _fetch_aspsps(db, client, country)
    _ASPSP_CACHE[key] = (utcnow_naive(), banks)
    return copy.deepcopy(banks)


def _accounts(session: BankSession) -> list[dict[str, Any]]:
    try:
        data = json.loads(session.accounts_json or "[]")
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def account_of(session: BankSession, uid: str) -> dict[str, Any] | None:
    return next((a for a in _accounts(session) if a.get("uid") == uid), None)


def to_read(session: BankSession, links: list[BankLink]) -> BankSessionRead:
    linked = {link.account_uid: link.account_id for link in links if link.session_id == session.id}
    accounts = [BankAccountRead(uid=a["uid"], name=a.get("name") or "", iban_hint=iban_hint(a.get("iban")),
                                currency=a.get("currency") or "EUR", linked_account_id=linked.get(a["uid"]))
                for a in _accounts(session)]
    return BankSessionRead.model_validate({
        "id": session.id, "aspsp_name": session.aspsp_name, "country": session.country,
        "valid_until": session.valid_until, "accounts": accounts,
        "status": session_status(session.status, session.valid_until, utcnow_naive()),
    })


def list_sessions(db: Session) -> list[BankSessionRead]:
    links = repo.list_links(db)
    return [to_read(session, links) for session in repo.list_sessions(db)]


async def authorize(db: Session, aspsp_name: str, country: str, renew_session_id: int | None = None) -> str:
    """Crée la session en attente et renvoie l'URL de consentement de la banque."""
    redirect = config.redirect_url(db)
    if not redirect:
        raise BusinessRuleError(tr("errors.banking_not_configured"))
    if renew_session_id is not None and repo.get_session(db, renew_session_id) is None:
        raise NotFoundError(tr("errors.banking_session_not_found"))
    bank = next((b for b in await list_aspsps(db, country) if b.name == aspsp_name), None)
    if bank is None:
        raise BusinessRuleError(tr("errors.banking_unknown_bank"))
    now = utcnow_naive()
    valid_until = consent_valid_until(now, bank.maximum_consent_validity)
    state = secrets.token_urlsafe(32)
    try:
        async with config.open_client(db) as client:
            answer = await client.start_auth(aspsp_name, country, valid_until, state, redirect)
    except EnableBankingError as exc:
        logger.warning("Enable Banking : consentement refusé (%s)", exc)
        raise config.refusal(db, exc) from exc
    repo.purge_pending_before(db, now - PENDING_TTL)
    repo.add(db, BankSession(aspsp_name=aspsp_name, country=country, state=state, status="pending",
                             valid_until=valid_until, renew_session_id=renew_session_id))
    db.commit()
    return str(answer.get("url") or "")


def _naive_utc(value: Any) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return moment.astimezone(UTC).replace(tzinfo=None) if moment.tzinfo else moment


def _stored_accounts(rows: list[dict[str, Any]]) -> str:
    accounts = [{"uid": str(a.get("uid")), "name": str(a.get("name") or a.get("product") or ""),
                 "iban": (a.get("account_id") or {}).get("iban"), "identification_hash": a.get("identification_hash"),
                 "currency": str(a.get("currency") or "EUR")}
                for a in rows if a.get("uid")]
    return json.dumps(accounts)


async def _forget_remote(db: Session, remote_id: str | None) -> None:
    """Supprime la session chez Enable Banking ; un échec (déjà expirée, injoignable) n'empêche rien. À appeler sans
    écriture en attente : le réseau ne doit jamais retenir le verrou d'écriture de la base."""
    if not remote_id:
        return
    try:
        async with config.open_client(db) as client:
            await client.delete_session(remote_id)
    except (EnableBankingError, BusinessRuleError) as exc:
        logger.warning("Enable Banking : ancienne session non supprimée à distance (%s)", exc)


def _move_links(db: Session, old: BankSession, new: BankSession) -> None:
    matches = match_accounts(_accounts(old), _accounts(new))
    for link in repo.links_of_session(db, old.id):
        if link.account_uid in matches:
            link.session_id, link.account_uid = new.id, matches[link.account_uid]
        else:
            skip_past_occurrences(db, link.account_id)
            repo.delete(db, link)
    db.flush()
    repo.delete(db, old)


async def complete_session(db: Session, code: str, state: str) -> BankSessionRead:
    """Retour de la banque : échange le code contre une session et l'active. `state` inconnu ou déjà utilisé : 422."""
    session = repo.pending_session_by_state(db, state)
    if session is None:
        raise BusinessRuleError(tr("errors.banking_state_unknown"))
    try:
        async with config.open_client(db) as client:
            answer = await client.create_session(code)
    except EnableBankingError as exc:
        logger.warning("Enable Banking : session non créée (%s)", exc)
        raise config.refusal(db, exc) from exc
    session.session_id = str(answer.get("session_id") or "") or None
    session.status, session.state = "active", None
    session.valid_until = _naive_utc((answer.get("access") or {}).get("valid_until")) or session.valid_until
    session.accounts_json = _stored_accounts(list(answer.get("accounts") or []))
    db.flush()
    old = repo.get_session(db, session.renew_session_id) if session.renew_session_id else None
    replaced = None
    if old is not None and old.id != session.id:
        replaced = old.session_id
        _move_links(db, old, session)
    session.renew_session_id = None
    db.commit()
    await _forget_remote(db, replaced)
    return to_read(session, repo.links_of_session(db, session.id))


async def delete_session(db: Session, session_id: int) -> None:
    session = repo.get_session(db, session_id)
    if session is None:
        raise NotFoundError(tr("errors.banking_session_not_found"))
    await _forget_remote(db, session.session_id)
    for link in repo.links_of_session(db, session.id):
        skip_past_occurrences(db, link.account_id)
        repo.delete(db, link)
    repo.delete(db, session)
    db.commit()
