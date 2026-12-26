import os
from collections.abc import Generator

import httpx
import pytest
from fastapi.testclient import TestClient
from freezegun import freeze_time
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

os.environ["APP_ENV"] = "test"
# Clé fixe : les tests ne dépendent pas du `.env` local (une clé plus courte y déclenchait un avertissement PyJWT par jeton)
os.environ["SECRET_KEY"] = "test-secret-key-not-used-outside-tests-0123456789"

from app.core import security
from app.core.config import settings

settings.ADMIN_PASSWORD_HASH = security.get_password_hash("admin")

from app import models  # noqa: F401
from app.controllers.deps import get_current_user
from app.core.login_rate_limit import global_failure_limiter, login_rate_limiter, totp_rate_limiter
from app.db.base import Base
from app.db.session import enable_sqlite_foreign_keys
from app.db.session import get_db as get_db_session
from app.main import app
from tests.clock import FROZEN_NOW


def _network_forbidden(*args, **kwargs):
    raise RuntimeError("Réseau interdit en test : patcher l'appel externe")


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    """Un appel externe non remplacé échoue au lieu de dépendre de la connexion (httpx.MockTransport reste permis)."""
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _network_forbidden)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", _network_forbidden)
    # Pas de vraie résolution DNS pour le contrôle SSRF de ntfy : adresse publique de documentation
    from app.integrations import notifications

    async def _public_resolution(host: str) -> list[str]:
        return ["93.184.216.34"]

    monkeypatch.setattr(notifications, "resolve_host", _public_resolution)


@pytest.fixture(autouse=True)
def fresh_portfolio_cache():
    """Une base de test neuve ne doit jamais lire une valorisation mémorisée par un test précédent."""
    from app.services.investissement.portfolio.cache import invalidate

    invalidate()
    yield
    invalidate()


@pytest.fixture(autouse=True)
def no_etf_issuers(monkeypatch):
    """Aucun émetteur d'ETF par défaut en test : un test qui en a besoin passe les siens (jeux de test réels)."""
    from app.services.investissement import etf_composition

    monkeypatch.setattr(etf_composition, "PROVIDERS", [])


@pytest.fixture
def measure_queries(db_session):
    """`measure_queries(appel)` exécute `appel()` et renvoie `(résultat, nombre de requêtes SQL émises)`.

    Garde-fou de performance : borner le nombre de requêtes d'une route ou d'un service sur un jeu de données
    volumineux détecte un N+1 (skill `numera-performance`)."""
    def measure(call):
        statements = []

        def listener(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        engine = db_session.get_bind()
        event.listen(engine, "before_cursor_execute", listener)
        try:
            result = call()
        finally:
            event.remove(engine, "before_cursor_execute", listener)
        return result, len(statements)

    return measure


@pytest.fixture
def db_session(tmp_path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    # Même comportement qu'en prod : clés étrangères actives (ON DELETE CASCADE / SET NULL)
    event.listen(engine, "connect", enable_sqlite_foreign_keys)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def frozen_clock(request):
    """Gèle l'horloge à `FROZEN_NOW` (tests/clock.py) pendant tout le test, fixtures comprises.

    FastAPI construit le schéma d'une route à son premier passage et freezegun remplace `datetime.datetime` :
    une requête vers un chemin inconnu parcourt tous les routers avant le gel (comme les instantanés)."""
    if "client" in request.fixturenames:
        request.getfixturevalue("client").get("/__warmup_routes")
    with freeze_time(FROZEN_NOW, tick=False, real_asyncio=True) as frozen:
        yield frozen  # `frozen_clock.tick(secondes)` / `.move_to(date)` pour faire avancer le temps


@pytest.fixture
def fresh_db(db_session):
    """`with fresh_db() as s:` ouvre une session neuve sur la même base : elle ne voit que ce qui a été commité
    (pas l'identité en mémoire de `db_session`). À utiliser pour vérifier l'effet d'une route qui doit commiter."""
    return sessionmaker(autocommit=False, autoflush=False, bind=db_session.get_bind())


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    login_rate_limiter.clear()
    totp_rate_limiter.clear()
    global_failure_limiter.clear()
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def override_get_current_user() -> str:
        return "admin"

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()
        login_rate_limiter.clear()


@pytest.fixture(autouse=True)
def fresh_external_state():
    """Caches mémoire et disjoncteurs des services externes : un test ne lit jamais l'état d'un autre."""
    from app.core.circuit_breaker import reset_all
    from app.integrations import currency
    from app.services.investissement import etf_composition
    from app.services.investissement.market import quotes

    def clear():
        reset_all()
        global_failure_limiter.clear()  # plafond global : partagé par tout le processus (worker xdist)
        etf_composition._REFERENCE_FAILURES.clear()
        currency.reset_state()
        quotes._QUOTES_CACHE.clear()
        quotes._FAILED_SYMBOLS.clear()

    clear()
    yield
    clear()


@pytest.fixture
def alpha_connections_on(db_session):
    """Connexions automatiques (alpha) activées : elles sont éteintes par défaut."""
    from app.services.comptes import alpha_connections

    alpha_connections.set_enabled(db_session, True)


@pytest.fixture
def fake_bank(monkeypatch, db_session, alpha_connections_on):
    """Faux Enable Banking (tests/comptes/banking_fakes.py) à la place du réseau, application configurée."""
    from app.db.system_settings import set_secret_setting, set_setting
    from app.services.comptes.banking import config as banking_config
    from app.services.comptes.banking import sessions as session_service
    from tests.comptes import banking_fakes

    fake = banking_fakes.FakeEnableBanking()

    async def no_sleep(_seconds):
        return None

    monkeypatch.setattr(banking_config, "TRANSPORT", httpx.MockTransport(fake))
    monkeypatch.setattr(banking_config, "SLEEP", no_sleep)
    session_service.clear_aspsp_cache()
    set_setting(db_session, banking_config.APP_ID_KEY, banking_fakes.APP_ID)
    set_secret_setting(db_session, banking_config.PRIVATE_KEY_KEY, banking_fakes.PEM)
    set_setting(db_session, "notify.public_url", banking_fakes.PUBLIC_URL)
    db_session.commit()
    yield fake
    session_service.clear_aspsp_cache()


