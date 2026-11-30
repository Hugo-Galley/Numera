"""Plafond global des échecs de connexion (toutes IP et identifiants confondus) et compteur par mfa_token."""
from types import SimpleNamespace

import pytest

from app.core.errors import AuthenticationError, RateLimitedError
from app.core.login_rate_limit import global_failure_limiter, login_rate_limiter, totp_rate_limiter
from app.schemas.auth import TotpLoginBody, TotpSetupBody
from app.services.systeme import auth, login_guard, totp


def _request(host: str):
    return SimpleNamespace(client=SimpleNamespace(host=host), headers={"user-agent": "pytest"})


@pytest.fixture(autouse=True)
def _small_global_limit(monkeypatch):
    for limiter in (login_rate_limiter, totp_rate_limiter, global_failure_limiter):
        limiter.clear()
    monkeypatch.setattr(global_failure_limiter, "max_attempts", 3)
    yield
    for limiter in (login_rate_limiter, totp_rate_limiter, global_failure_limiter):
        limiter.clear()


def test_failures_from_many_addresses_hit_the_global_ceiling(db_session, monkeypatch):
    sent = []
    monkeypatch.setattr(login_guard, "notify_security_event", lambda db, key, **kw: sent.append(key))
    for index in range(3):  # chaque essai vient d'une autre IP : le compteur IP:identifiant ne bloque rien
        with pytest.raises(AuthenticationError):
            auth.login(db_session, _request(f"10.0.0.{index}"), "admin", "faux")
    # Même le bon mot de passe, depuis une IP neuve, est refusé le temps du blocage
    with pytest.raises(RateLimitedError):
        auth.login(db_session, _request("10.0.0.99"), "admin", "admin")
    assert sent == ["security.global_lockout"]


def test_success_does_not_reset_the_global_counter(db_session, monkeypatch):
    monkeypatch.setattr(login_guard, "notify_security_event", lambda *a, **kw: None)
    for index in range(2):
        with pytest.raises(AuthenticationError):
            auth.login(db_session, _request(f"10.0.1.{index}"), "admin", "faux")
    auth.login(db_session, _request("10.0.1.50"), "admin", "admin")
    with pytest.raises(AuthenticationError):
        auth.login(db_session, _request("10.0.1.51"), "admin", "faux")
    with pytest.raises(RateLimitedError):
        auth.login(db_session, _request("10.0.1.52"), "admin", "admin")


def test_mfa_token_is_limited_whatever_the_address(db_session, monkeypatch):
    monkeypatch.setattr(global_failure_limiter, "max_attempts", 1000)
    totp.setup(db_session, TotpSetupBody(current_password="admin"), "admin")
    from app.core import totp as core_totp
    from app.db.system_settings import get_secret_setting
    from app.schemas.auth import CodeBody

    totp.enable(db_session, CodeBody(code=core_totp.code_for(get_secret_setting(db_session, totp.PENDING_KEY_SETTING))))
    mfa_token = auth.login(db_session, _request("10.0.2.1"), "admin", "admin")["mfa_token"]
    for index in range(totp_rate_limiter.max_attempts):
        with pytest.raises(AuthenticationError):
            totp.login(db_session, TotpLoginBody(mfa_token=mfa_token, code="abcde-fghij"), _request(f"10.0.3.{index}"))
    with pytest.raises(RateLimitedError):
        totp.login(db_session, TotpLoginBody(mfa_token=mfa_token, code="abcde-fghij"), _request("10.0.3.200"))
