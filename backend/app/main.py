import asyncio
import inspect
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.responses import Response

from app import models  # noqa: F401
from app.controllers.analytics import router as analytics_router
from app.controllers.analytics.diversity import router as diversity_router
from app.controllers.budget.benefits import router as benefits_router
from app.controllers.budget.categories import router as categories_router
from app.controllers.budget.categorization_rules import router as categorization_rules_router
from app.controllers.budget.category_groups import router as category_groups_router
from app.controllers.budget.exports import router as exports_router
from app.controllers.budget.imports import router as imports_router
from app.controllers.budget.merchants import router as merchants_router
from app.controllers.budget.month_review import router as month_review_router
from app.controllers.budget.provisions import router as provisions_router
from app.controllers.budget.recurring_transactions import router as recurring_transactions_router
from app.controllers.budget.reimbursements import router as reimbursements_router
from app.controllers.budget.salary import router as salary_router
from app.controllers.budget.savings_goals import router as savings_goals_router
from app.controllers.budget.tags import router as tags_router
from app.controllers.budget.transactions import router as transactions_router
from app.controllers.budget.transfer_rules import router as transfer_rules_router
from app.controllers.comptes.accounts import router as accounts_router
from app.controllers.comptes.balance_snapshots import router as balance_snapshots_router
from app.controllers.comptes.banking import router as banking_router
from app.controllers.comptes.connections import router as connections_router
from app.controllers.comptes.financial_events import router as financial_events_router
from app.controllers.comptes.loans import router as loans_router
from app.controllers.deps import get_current_user
from app.controllers.investissement.etf_profiles import router as etf_profiles_router
from app.controllers.investissement.holdings import router as holdings_router
from app.controllers.investissement.investment_transactions import router as investment_transactions_router
from app.controllers.investissement.market import router as market_router
from app.controllers.investissement.tax import router as tax_router
from app.controllers.systeme.admin import router as admin_router
from app.controllers.systeme.agent_edits import router as agent_edits_router
from app.controllers.systeme.agent_history import router as agent_history_router
from app.controllers.systeme.auth import router as auth_router
from app.controllers.systeme.health import router as health_router
from app.controllers.systeme.logos import public_router as logos_public_router
from app.controllers.systeme.logos import router as logos_router
from app.controllers.systeme.notifications import router as notifications_router
from app.controllers.systeme.onboarding import router as onboarding_router
from app.controllers.systeme.passkeys import router as passkeys_router
from app.controllers.systeme.totp import router as totp_router
from app.core.config import settings
from app.core.errors import DomainError
from app.core.i18n import LanguageMiddleware, tr
from app.core.logging import get_logger, setup_logging
from app.core.migrations import run_migrations
from app.core.request_info import client_ip
from app.db.session import SessionLocal
from app.integrations.currency import CurrencyConversionError
from app.integrations.etf_providers.base import Provider
from app.services.analytics.diversity_enrichment import enrich_diversity
from app.services.budget.benefit_generation import generate_benefit_transactions, reconcile_provisional
from app.services.budget.expected import attach_confirmed, match_expected
from app.services.budget.recurring import generate_recurring_transactions
from app.services.budget.salary_generation import check_and_generate_pending_salaries
from app.services.comptes.banking.background import run_banking_step
from app.services.comptes.crypto_sync import sync_due_connections
from app.services.comptes.exchange_rates import refresh_flow_rates
from app.services.investissement import etf_composition
from app.services.investissement.etf_profiles import refresh_held_etf_profiles
from app.services.investissement.holdings.rebuild import rebuild_due_holdings
from app.services.investissement.isin_resolution import resolve_missing_isins
from app.services.investissement.market.quotes import refresh_held_prices
from app.services.investissement.tax_figures import refresh_tax_figures
from app.services.systeme.agent_edits.history import purge_old_edits
from app.services.systeme.demo import demo_write_allowed, ensure_demo_data, is_blocked_in_demo
from app.services.systeme.notifications import run_notifications
from app.services.systeme.seeds import seed_all

# Initialize logging
setup_logging()
logger = get_logger(__name__)


async def _run_step(db: Session, name: str, step: Callable[[Session], object]) -> None:
    """Exécute une étape de la tâche de fond : une erreur est journalisée et annulée, les étapes suivantes tournent."""
    try:
        result = step(db)
        if inspect.isawaitable(result):
            await result
    except Exception:
        db.rollback()
        logger.exception("Tâche de fond : étape « %s » en échec", name)


# Mêmes instances que pour les compositions : le cache des catalogues sert aux deux
_ISIN_CATALOGS: list[Provider] = etf_composition.PROVIDERS


async def resolve_isins_step(db: Session) -> None:
    await resolve_missing_isins(db, catalogs=_ISIN_CATALOGS)


async def _background_cycle() -> None:
    """Un passage de la tâche de fond, sur une session dédiée."""
    db = SessionLocal()
    try:
        if settings.DEMO_MODE:
            # Démo publique : régénération quotidienne, ni cours réels ni notifications
            await _run_step(db, "démo", ensure_demo_data)
        else:
            await _run_step(db, "récurrences", generate_recurring_transactions)
            await _run_step(db, "salaires", check_and_generate_pending_salaries)
            # Taux quotidiens des comptes en devise (flux convertis au taux de leur jour)
            await _run_step(db, "taux de change", refresh_flow_rates)
            # Plafonds, taux et PFU officiels (Service-Public, OpenFisca), une fois par jour
            await _run_step(db, "chiffres fiscaux", refresh_tax_figures)
            # Aides : le vrai versement remplace l'entrée provisoire, puis celle du mois est créée
            await _run_step(db, "aides", reconcile_provisional)
            await _run_step(db, "aides (génération)", generate_benefit_transactions)
            # Opérations sur titres arrivées à échéance : positions stockées (règle 12)
            await _run_step(db, "positions", rebuild_due_holdings)
            # Cours des titres détenus enregistrés en base (historique de valorisation)
            await _run_step(db, "cours", refresh_held_prices)
            # Comptes crypto synchronisés (xpub Bitcoin, Coinbase) : relevé du jour, toutes les 6 h au plus
            await _run_step(db, "synchro crypto", sync_due_connections)
            # Comptes bancaires liés (Enable Banking) : toutes les 8 h au plus, puis alertes d'accès qui expire
            await _run_step(db, "synchro banques", run_banking_step)
            await _run_step(db, "récurrences reconnues", match_expected)
            await _run_step(db, "récurrences non reliées", attach_confirmed)
            # ISIN manquants des positions (sources locales, puis catalogues des émetteurs)
            await _run_step(db, "ISIN", resolve_isins_step)
            # Profils ETF rattachés ou créés, pays / secteurs des actions, référence de marché (le GET du scanner lit)
            await _run_step(db, "diversification", enrich_diversity)
            # Composition des ETF détenus et de leurs indices (émetteurs), au plus une fois par jour et par profil
            await _run_step(db, "profils ETF", refresh_held_etf_profiles)
            await _run_step(db, "journal MCP", purge_old_edits)
            # Alertes du Centre d'Actions et résumé hebdo vers ntfy / Telegram (si activés)
            await _run_step(db, "notifications", run_notifications)
    finally:
        db.close()


def run_background_cycle() -> None:
    """Exécute un passage dans le thread appelant, avec sa propre boucle pour les étapes asynchrones.

    Les étapes font du SQL synchrone : sur la boucle de l'API, elles figeraient toutes les requêtes (`/health`
    compris, un seul worker). `recurring_transactions_task` appelle donc cette fonction par `asyncio.to_thread`."""
    asyncio.run(_background_cycle())


async def recurring_transactions_task() -> None:
    """Tâche de fond : un passage toutes les heures, chacun dans un thread du pool (jamais sur la boucle de l'API)."""
    # Wait a bit after startup to avoid interfering with migrations/seeding
    await asyncio.sleep(10)
    logger.info("Starting recurring transactions background task")
    while True:
        await asyncio.to_thread(run_background_cycle)
        # Run every hour
        await asyncio.sleep(3600)


def _log_foreign_key_violations() -> None:
    """Signale les lignes orphelines (FK non respectées) héritées de l'époque où SQLite ignorait les FK."""
    if not settings.database_url.startswith("sqlite"):
        return
    from sqlalchemy import text
    with SessionLocal() as session:
        violations = session.execute(text("PRAGMA foreign_key_check")).fetchall()
    if violations:
        tables = sorted({row[0] for row in violations})
        logger.warning(f"{len(violations)} foreign key violation(s) found in tables: {', '.join(tables)}")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    background_task = None
    if settings.app_env != "test":
        logger.info("Running database migrations...")
        run_migrations()  # lève en cas d'échec : mieux vaut ne pas démarrer qu'avec un schéma cassé
        _log_foreign_key_violations()

    if settings.app_env != "test":
        db = SessionLocal()
        try:
            seed_all(db)
            if settings.DEMO_MODE:
                await ensure_demo_data(db)
        finally:
            db.close()

        background_task = asyncio.create_task(recurring_transactions_task())

    yield

    if background_task:
        # Référence conservée + arrêt propre (sinon la tâche peut être collectée ou survivre à l'arrêt)
        background_task.cancel()
        with suppress(asyncio.CancelledError):
            await background_task



def docs_kwargs(app_env: str) -> dict[str, Any]:
    """En production, ni Swagger ni ReDoc ni le schéma OpenAPI ne sont servis (surface inutile et bavarde)."""
    if app_env == "prod":
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {}


app = FastAPI(title=settings.app_name, lifespan=lifespan, **docs_kwargs(settings.app_env))


@app.exception_handler(DomainError)
def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=exc.to_content(), headers=exc.headers)


@app.exception_handler(CurrencyConversionError)
def currency_conversion_error_handler(_: Request, exc: CurrencyConversionError) -> JSONResponse:
    # Mieux vaut refuser l'opération qu'enregistrer un montant converti au taux 1:1
    return JSONResponse(status_code=422, content={"detail": tr("errors.no_exchange_rate", source=exc.source, target=exc.target)})


@app.exception_handler(RequestValidationError)
def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    # `input`/`ctx` retirés : une valeur Infinity/NaN fautive rendrait la réponse 422 non sérialisable
    errors = [{k: v for k, v in err.items() if k not in ("input", "ctx")} for err in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


@app.exception_handler(IntegrityError)
def integrity_error_handler(_: Request, exc: IntegrityError) -> JSONResponse:
    # FK inexistante, NOT NULL, unicité : une entrée invalide, pas une panne serveur (audit R6/B7)
    logger.warning("IntegrityError: %s", exc.orig)
    return JSONResponse(status_code=422, content={"detail": tr("errors.integrity")})


@app.exception_handler(OverflowError)
def overflow_error_handler(_: Request, _exc: OverflowError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": tr("errors.numeric_overflow")})


@app.middleware("http")
async def demo_guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    if settings.DEMO_MODE and is_blocked_in_demo(request.method, request.url.path):
        # 403 avec un détail métier : le client n'y voit pas une session expirée (cf. lib/api.ts)
        return JSONResponse(status_code=403, content={"detail": tr("errors.demo_disabled")})
    if settings.DEMO_MODE and not demo_write_allowed(request.method, client_ip(request) or "unknown"):
        return JSONResponse(status_code=429, content={"detail": tr("errors.demo_write_quota")})
    return await call_next(request)


@app.middleware("http")
async def log_requests(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    start_time = time.time()
    try:
        response = await call_next(request)
        process_time = (time.time() - start_time) * 1000

        # Don't log health check to keep logs clean unless they fail
        if request.url.path == "/health" and response.status_code == 200:
            return response

        logger.info(
            f"method={request.method} path={request.url.path} "
            f"status={response.status_code} duration={process_time:.2f}ms"
        )
        return response
    except Exception as e:
        process_time = (time.time() - start_time) * 1000
        logger.error(
            f"method={request.method} path={request.url.path} "
            f"error={e!s} duration={process_time:.2f}ms",
            exc_info=True
        )
        # Réponse JSON ici (sous CORSMiddleware) : un 500 laissé à Starlette n'aurait pas
        # d'en-têtes CORS et le navigateur le présenterait comme une erreur réseau (audit R5).
        return JSONResponse(status_code=500, content={"detail": tr("errors.server_error")})

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept-Language"],
)
# Langue de la requête (Accept-Language) : posée avant tout le reste, gestionnaires d'erreurs compris
app.add_middleware(LanguageMiddleware)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(passkeys_router)
app.include_router(totp_router)
app.include_router(logos_public_router)  # <img> ne peut pas envoyer le JWT : lecture seule, références validées

# Protected routers
protected_routers = [
    accounts_router,
    categories_router,
    category_groups_router,
    transactions_router,
    recurring_transactions_router,
    imports_router,
    analytics_router,
    investment_transactions_router,
    balance_snapshots_router,
    connections_router,
    banking_router,
    savings_goals_router,
    categorization_rules_router,
    merchants_router,
    tags_router,
    exports_router,
    admin_router,
    salary_router,
    market_router,
    etf_profiles_router,
    holdings_router,
    diversity_router,
    tax_router,
    transfer_rules_router,
    reimbursements_router,
    month_review_router,
    logos_router,
    provisions_router,
    benefits_router,
    financial_events_router,
    loans_router,
    notifications_router,
    onboarding_router,
    agent_edits_router,
    agent_history_router,
]

for router in protected_routers:
    app.include_router(router, dependencies=[Depends(get_current_user)])
