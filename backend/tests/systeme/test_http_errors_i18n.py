"""Erreurs posées hors des services (handlers de `main.py`, garde de démo, 413, devises, logos) : langue de l'interface."""
import pytest

from app.core.config import settings
from app.core.i18n import set_language

EN = {"Accept-Language": "en"}
ES = {"Accept-Language": "es"}


@pytest.fixture(autouse=True)
def _reset_language():
    set_language("fr")
    yield
    set_language("fr")


def test_demo_guard_follows_language(client, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    assert client.put("/admin/profile", json={"username": "x"}).json()["detail"] == (
        "Action désactivée sur l'instance de démonstration")
    assert client.put("/admin/profile", json={"username": "x"}, headers=EN).json()["detail"] == (
        "Action disabled on the demo instance")


def test_demo_write_quota_follows_language(client, monkeypatch):
    from app.services.systeme.demo import guard

    monkeypatch.setattr(settings, "DEMO_MODE", True)
    monkeypatch.setattr(guard, "demo_write_limiter", guard.LoginRateLimiter(1, 60, 60))
    headers = {"x-real-ip": "198.51.100.9", **EN}
    client.post("/transactions", json={}, headers=headers)
    res = client.post("/transactions", json={}, headers=headers)
    assert res.status_code == 429
    assert res.json()["detail"] == "Too many writes on the demo instance, try again in a minute"


def test_oversize_import_follows_language(client):
    big = b"Date;Type;Commercant;Categorie;Montant\n" + b"a" * (10 * 1024 * 1024 + 1)
    files = {"file": ("big.csv", big, "text/csv")}
    assert client.post("/import/preview", files=files).json()["detail"] == "Fichier trop volumineux (10 Mo maximum)"
    res = client.post("/import/preview", files=files, headers=EN)
    assert res.status_code == 413
    assert res.json()["detail"] == "File too large (10 MB maximum)"


def test_demo_oversize_import_follows_language(client, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    big = b"date;amount;merchant\n" + b"2025-01-01;1;x\n" * 20_000
    files = {"file": ("big.csv", big, "text/csv")}
    assert client.post("/import/preview", files=files).json()["detail"] == "Fichier trop volumineux (200 Ko maximum)"
    assert client.post("/import/preview", files=files, headers=ES).json()["detail"] == (
        "Archivo demasiado grande (200 KB como máximo)")


class _Integrity:
    orig = "FOREIGN KEY constraint failed"


def test_integrity_error_follows_language():
    from app.main import integrity_error_handler

    set_language("en")
    res = integrity_error_handler(None, _Integrity())  # type: ignore[arg-type]
    assert b"Invalid data or missing reference" in res.body
    set_language("fr")
    assert "Données invalides ou référence inexistante".encode() in integrity_error_handler(None, _Integrity()).body  # type: ignore[arg-type]


def test_overflow_error_follows_language():
    from app.main import overflow_error_handler

    set_language("en")
    assert b"Numeric value out of range" in overflow_error_handler(None, OverflowError()).body  # type: ignore[arg-type]


def test_currency_conversion_error_follows_language():
    from app.integrations.currency import CurrencyConversionError
    from app.main import currency_conversion_error_handler

    exc = CurrencyConversionError("XYZ", "EUR")
    assert "Aucun taux de change disponible pour XYZ → EUR".encode() in (
        currency_conversion_error_handler(None, exc).body)  # type: ignore[arg-type]
    set_language("en")
    assert b"No exchange rate available for XYZ" in currency_conversion_error_handler(None, exc).body  # type: ignore[arg-type]


def test_unhandled_error_follows_language(monkeypatch):
    from fastapi.testclient import TestClient

    from app.controllers.deps import get_current_user
    from app.main import app
    from app.services.systeme import admin

    def boom(*_a, **_k):
        raise RuntimeError("panne")

    monkeypatch.setattr(admin, "get_backup_status", boom)
    app.dependency_overrides[get_current_user] = lambda: "admin"
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            res = c.get("/admin/backup/status", headers=EN)
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert res.status_code == 500
    assert res.json()["detail"] == "Internal server error"


def test_logo_errors_follow_language(client, monkeypatch):
    from app.integrations import logos

    async def unreachable(_domain):
        raise logos.LogoError(logos.LogoError.UNREACHABLE)

    async def missing(_domain):
        raise logos.LogoError(logos.LogoError.NOT_FOUND)

    monkeypatch.setattr(logos, "fetch_favicon_ref", unreachable)
    res = client.post("/logos/from-domain", json={"domain": "example.com"}, headers=EN)
    assert res.json()["detail"] == "Logo service unreachable"
    monkeypatch.setattr(logos, "fetch_favicon_ref", missing)
    assert client.post("/logos/from-domain", json={"domain": "example.com"}).json()["detail"] == "Logo introuvable"
    assert client.post("/logos/from-domain", json={"domain": "example.com"}, headers=EN).json()["detail"] == (
        "Logo not found")
