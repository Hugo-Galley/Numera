"""Enrichissement du scanner de diversification : ce que le GET ne fait plus (il ne fait que lire).

Profil ETF de chaque position (correspondance exacte rattachée, ou profil créé pour un fonds inconnu), pays et
secteur des actions en direct demandés à Yahoo, référence de marché créée ou relue. Appelé par la tâche de fond et
par `POST /analytics/diversity-scanner/refresh` ; un seul commit pour les rattachements et les titres."""
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.core.time import utcnow_naive
from app.domain.holdings import holding_profile, is_fund
from app.integrations import yahoo_finance
from app.integrations.currency import get_exchange_rates
from app.models.etf_profile import EtfProfile
from app.models.portfolio_holding import PortfolioHolding
from app.models.security import Security
from app.repositories.analytics import diversity as repo
from app.repositories.investissement import etf_profiles as etf_repo
from app.repositories.investissement import securities as securities_repo
from app.services.analytics.diversity import is_direct_stock, value_holdings
from app.services.investissement.etf_profiles import auto_decompose_and_create_profile
from app.services.investissement.market import quotes as market_quotes
from app.services.investissement.market_reference import market_reference

logger = get_logger(__name__)

PROFILE_RETRY = timedelta(days=7)


async def _attach_profiles(db: Session, holdings: list[PortfolioHolding], quotes: dict[str, Any]) -> int:
    """Rattache chaque position sans profil à son profil exact, ou à un profil créé pour un fonds inconnu (seulement
    si le type du titre est un fonds). Renvoie le nombre de positions rattachées ; rien n'est commité ici."""
    profiles: list[EtfProfile] = etf_repo.all_profiles(db)
    attached = 0
    for h in holdings:
        if h.etf_profile_id:
            continue
        profile = holding_profile(profiles, None, h.ticker, h.isin)
        if profile is None and is_fund(quotes.get(h.ticker.upper(), {}).get("type"), h.ticker):
            try:
                profile = await auto_decompose_and_create_profile(db, symbol=h.ticker, name=h.asset_name, isin=h.isin)
            except Exception:  # source ou écriture en échec : la position reste sans profil, les autres continuent
                logger.exception("Profil ETF non créé pour %s", h.ticker)
                db.rollback()
                profile = None
            if profile is not None:
                profiles.append(profile)
        if profile is not None:
            h.etf_profile_id = profile.id
            attached += 1
    return attached


def _needs_yahoo(security: Security | None) -> bool:
    """Titre absent, ou sans pays ni secteur et pas interrogé depuis `PROFILE_RETRY` (404 de Yahoo mémorisé)."""
    if security is None:
        return True
    if security.country is not None or security.sector is not None:
        return False
    return security.updated_at < utcnow_naive() - PROFILE_RETRY


async def _yahoo_rows(holdings: list[dict[str, Any]], found: dict[str, Security]) -> list[dict[str, Any]]:
    """Une requête Yahoo par titre à compléter ; un titre inconnu de Yahoo est mémorisé (ligne sans pays ni secteur)
    pour ne pas être redemandé à chaque passage. Yahoo injoignable : on s'arrête, rien n'est mémorisé pour la suite."""
    rows = []
    for vh in holdings:
        if not _needs_yahoo(found.get(vh["isin"])):
            continue
        try:
            profile = await yahoo_finance.fetch_asset_profile(vh["ticker"])
        except yahoo_finance.YahooUnavailable as e:
            logger.warning(f"Profil Yahoo indisponible pour {vh['ticker']}: {e}")
            break
        rows.append({"isin": vh["isin"], "ticker": vh["ticker"].upper().split(".")[0], "exchange": None,
                     "name": vh["name"], "country": (profile or {}).get("country"),
                     "sector": (profile or {}).get("sector"), "source": "yahoo"})
    return rows


async def enrich_diversity(db: Session, account_id: int | None = None) -> dict[str, int]:
    """Complète ce que le scanner lit : profils des positions, titres des actions en direct, référence de marché."""
    holdings = repo.holdings(db, account_id)
    quotes = await market_quotes.get_market_quotes([h.ticker for h in holdings], db=db)
    attached = await _attach_profiles(db, holdings, quotes)

    valued, _ = value_holdings(db, holdings, quotes, await get_exchange_rates("EUR"))
    direct = [vh for vh in valued if vh["value_eur"] > 0 and is_direct_stock(vh) and vh.get("isin")]
    rows = await _yahoo_rows(direct, securities_repo.by_isins(db, [vh["isin"] for vh in direct]))
    if rows:
        securities_repo.upsert_many(db, rows)
    db.commit()

    try:
        await market_reference(db)  # créée ou relue (commit propre)
    except Exception:  # toute panne de la référence (source, réseau, écriture) : elle est facultative pour le scanner
        logger.exception("Référence de marché non enrichie")
        db.rollback()
    return {"profiles_attached": attached, "securities_enriched": len(rows)}
