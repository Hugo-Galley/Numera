"""Client Enable Banking (API DSP2) : jeton RS256, pagination, erreurs et reprises, sans réseau (MockTransport)."""
import asyncio
import functools
import json
from datetime import date, datetime

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from app.integrations import enable_banking as eb

RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = RSA_KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
APP_ID = "11111111-2222-3333-4444-555555555555"


def sync(coroutine_function):
    @functools.wraps(coroutine_function)
    def wrapper(*args, **kwargs):
        return asyncio.run(coroutine_function(*args, **kwargs))
    return wrapper


class Recorder:
    """Faux Enable Banking : `routes[(méthode, chemin)]` renvoie une réponse ou une liste de réponses successives."""

    def __init__(self, routes):
        self.routes = routes
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answer = self.routes[(request.method, request.url.path)]
        if isinstance(answer, list):
            answer = answer.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


async def _no_sleep(_seconds: float) -> None:
    return None


def _client(recorder: Recorder) -> eb.EnableBankingClient:
    return eb.EnableBankingClient(APP_ID, PEM, base_url="https://eb.test", transport=httpx.MockTransport(recorder),
                                  sleep=_no_sleep)


# --- Clé et jeton ---

def test_jwt_is_rs256_with_app_id_as_kid_and_verifiable_with_public_key():
    token = eb.build_jwt(APP_ID, PEM, now=1_800_000_000)
    assert jwt.get_unverified_header(token)["kid"] == APP_ID
    assert jwt.get_unverified_header(token)["alg"] == "RS256"
    claims = jwt.decode(token, RSA_KEY.public_key(), algorithms=["RS256"], audience="api.enablebanking.com",
                        options={"verify_exp": False, "verify_iat": False})
    assert claims["iss"] == "enablebanking.com"
    assert claims["iat"] == 1_800_000_000
    assert claims["exp"] == 1_800_000_000 + 3600


def test_private_key_must_be_rsa_pem():
    eb.validate_private_key(PEM)
    with pytest.raises(ValueError, match="illisible"):
        eb.validate_private_key("pas une clé")
    ec_pem = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    with pytest.raises(ValueError, match="RSA"):
        eb.validate_private_key(ec_pem)


# --- Appels ---

@sync
async def test_aspsps_sends_bearer_and_filters():
    recorder = Recorder({("GET", "/aspsps"): httpx.Response(200, json={"aspsps": [
        {"name": "Banque Démo", "country": "FR", "logo": "https://x/logo.png", "maximum_consent_validity": 15552000},
    ]})})
    async with _client(recorder) as client:
        banks = await client.aspsps("FR")
    assert banks[0]["name"] == "Banque Démo"
    request = recorder.requests[0]
    assert request.url.params["country"] == "FR"
    assert request.url.params["psu_type"] == "personal"
    assert request.url.params["service"] == "AIS"
    token = request.headers["Authorization"].removeprefix("Bearer ")
    assert jwt.get_unverified_header(token)["kid"] == APP_ID


@sync
async def test_start_auth_posts_consent_request():
    recorder = Recorder({("POST", "/auth"): httpx.Response(200, json={"url": "https://bank/consent", "authorization_id": "a1"})})
    async with _client(recorder) as client:
        answer = await client.start_auth("Banque Démo", "FR", datetime(2027, 6, 1, 12, 0), "st4te",
                                         "https://numera.test/banking/callback")
    assert answer["url"] == "https://bank/consent"
    body = json.loads(recorder.requests[0].content)
    assert body == {
        "access": {"valid_until": "2027-06-01T12:00:00+00:00"},
        "aspsp": {"name": "Banque Démo", "country": "FR"},
        "state": "st4te",
        "redirect_url": "https://numera.test/banking/callback",
        "psu_type": "personal",
        "language": "fr",
    }


@sync
async def test_transactions_follow_continuation_key_through_empty_pages():
    pages = [
        httpx.Response(200, json={"transactions": [{"entry_reference": "1"}], "continuation_key": "k1"}),
        httpx.Response(200, json={"transactions": [], "continuation_key": "k2"}),
        httpx.Response(200, json={"transactions": [{"entry_reference": "2"}], "continuation_key": None}),
    ]
    recorder = Recorder({("GET", "/accounts/uid-1/transactions"): pages})
    async with _client(recorder) as client:
        rows = await client.transactions("uid-1", date(2026, 9, 1))
    assert [r["entry_reference"] for r in rows] == ["1", "2"]
    params = [r.url.params for r in recorder.requests]
    assert params[0]["date_from"] == "2026-09-01"
    assert params[0]["transaction_status"] == "BOOK"
    assert "continuation_key" not in params[0]
    assert params[1]["continuation_key"] == "k1"
    assert params[2]["continuation_key"] == "k2"


@sync
async def test_psu_headers_are_forwarded_when_user_initiated():
    recorder = Recorder({("GET", "/accounts/uid-1/balances"): httpx.Response(200, json={"balances": []})})
    async with _client(recorder) as client:
        await client.balances("uid-1", psu={"ip": "203.0.113.7", "user_agent": "Firefox"})
        await client.balances("uid-1")
    assert recorder.requests[0].headers["Psu-Ip-Address"] == "203.0.113.7"
    assert recorder.requests[0].headers["Psu-User-Agent"] == "Firefox"
    assert "Psu-Ip-Address" not in recorder.requests[1].headers


# --- Erreurs et reprises ---

@sync
async def test_error_body_gives_a_typed_error():
    recorder = Recorder({("GET", "/accounts/uid-1/balances"): httpx.Response(
        401, json={"message": "Session expired", "code": 401, "error": "EXPIRED_SESSION"})})
    async with _client(recorder) as client:
        with pytest.raises(eb.EnableBankingError) as caught:
            await client.balances("uid-1")
    assert caught.value.code == "EXPIRED_SESSION"
    assert caught.value.status == 401


@sync
async def test_rate_limit_is_not_retried():
    recorder = Recorder({("GET", "/accounts/uid-1/balances"): [
        httpx.Response(429, json={"error": "ASPSP_RATE_LIMIT_EXCEEDED"}),
        httpx.Response(200, json={"balances": []}),
    ]})
    async with _client(recorder) as client:
        with pytest.raises(eb.EnableBankingError) as caught:
            await client.balances("uid-1")
    assert caught.value.code == "ASPSP_RATE_LIMIT_EXCEEDED"
    assert len(recorder.requests) == 1  # une lecture de plus serait décomptée du quota quotidien


@sync
async def test_server_error_and_timeout_are_retried():
    recorder = Recorder({("GET", "/sessions/s1"): [
        httpx.ConnectTimeout("lent"),
        httpx.Response(503, json={"error": "ASPSP_TIMEOUT"}),
        httpx.Response(200, json={"status": "AUTHORIZED"}),
    ]})
    async with _client(recorder) as client:
        assert (await client.get_session("s1"))["status"] == "AUTHORIZED"
    assert len(recorder.requests) == 3


@sync
async def test_unreachable_after_retries_raises_typed_error():
    recorder = Recorder({("DELETE", "/sessions/s1"): [httpx.ConnectError("x") for _ in range(eb.MAX_ATTEMPTS)]})
    async with _client(recorder) as client:
        with pytest.raises(eb.EnableBankingError) as caught:
            await client.delete_session("s1")
    assert caught.value.code == "UNREACHABLE"
    assert len(recorder.requests) == eb.MAX_ATTEMPTS


@sync
async def test_create_session_posts_code():
    recorder = Recorder({("POST", "/sessions"): httpx.Response(200, json={"session_id": "s1", "accounts": []})})
    async with _client(recorder) as client:
        assert (await client.create_session("c0de"))["session_id"] == "s1"
    assert json.loads(recorder.requests[0].content) == {"code": "c0de"}


def test_default_base_url_comes_from_settings(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "ENABLE_BANKING_API_URL", "http://localhost:8099")
    client = eb.EnableBankingClient(APP_ID, PEM)
    assert client.base_url == "http://localhost:8099"
