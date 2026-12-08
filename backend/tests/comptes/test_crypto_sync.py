"""Synchronisation automatique des comptes crypto : Bitcoin par xpub (Ledger) et Coinbase par clé en lecture seule."""
import asyncio
import functools
from datetime import timedelta

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

from app.core.errors import BusinessRuleError
from app.core.time import utcnow_naive
from app.integrations import bitcoin_chain, coinbase
from app.models.account import Account
from app.models.account_connection import AccountConnection
from app.models.balance_snapshot import BalanceSnapshot
from app.services.comptes import crypto_sync

# Vecteur BIP84 (mnémonique « abandon … about ») : m/84'/0'/0'
ZPUB = "zpub6rFR7y4Q2AijBEqTUquhVz398htDFrtymD9xYYfG1m4wAcvPhXNfE3EfH1r1ADqtfSdVCToUG868RvUUkgDKf31mGDtKsAYz2oz2AGutZYs"
FIRST_RECEIVE = "bc1qcr8te4kr609gcawutmrza0j4xv80jy8z306fyu"
FIRST_CHANGE = "bc1q8c6fshw2dlwun7ekn9qwf37cu2rn755upcp6el"


def _as_xpub(extended_key: str) -> str:
    """Même clé, préfixe « xpub » (comme l'affiche Ledger Live, quel que soit le type d'adresse)."""
    from embit import bip32
    from embit.networks import NETWORKS
    key = bip32.HDKey.from_string(extended_key)
    key.version = NETWORKS["main"]["xpub"]
    return str(key.to_string())


XPUB = _as_xpub(ZPUB)


def _ed25519_secret() -> str:
    import base64
    key = ed25519.Ed25519PrivateKey.generate()
    seed = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(seed + public).decode()


def _account(db, name="Ledger", type_="investissement", currency="USD"):
    account = Account(name=name, type=type_, currency=currency, active=True)
    db.add(account)
    db.commit()
    return account


def sync(coroutine_function):
    """Exécute un test asynchrone (pas de plugin asyncio dans la suite)."""
    @functools.wraps(coroutine_function)
    def wrapper(*args, **kwargs):
        return asyncio.run(coroutine_function(*args, **kwargs))
    return wrapper


# --- Dérivation des adresses (sans réseau) ---

def test_addresses_from_zpub_follow_bip84():
    assert bitcoin_chain.derive_address(ZPUB, "p2wpkh", chain=0, index=0) == FIRST_RECEIVE
    assert bitcoin_chain.derive_address(ZPUB, "p2wpkh", chain=1, index=0) == FIRST_CHANGE


def test_invalid_xpub_is_rejected():
    with pytest.raises(ValueError, match="invalide"):
        bitcoin_chain.derive_address("xpub-pas-une-cle", "p2wpkh", chain=0, index=0)


def test_zpub_prefix_fixes_the_address_type():
    assert bitcoin_chain.candidate_kinds(ZPUB) == ["p2wpkh"]
    assert bitcoin_chain.candidate_kinds(XPUB) == ["p2wpkh", "p2sh-p2wpkh", "p2pkh"]


# --- Solde d'une xpub ---

def _stats(balances: dict[str, int]):
    """Faux explorateur : satoshis par adresse ; une adresse listée a de l'historique."""
    calls: list[str] = []

    async def fetch(address: str) -> tuple[int, bool]:
        calls.append(address)
        return balances.get(address, 0), address in balances

    return fetch, calls


@sync
async def test_xpub_balance_sums_receive_and_change_and_stops_at_gap():
    fetch, calls = _stats({FIRST_RECEIVE: 60_000_000, FIRST_CHANGE: 40_000_000})
    satoshis = await bitcoin_chain.xpub_balance(ZPUB, fetch, gap_limit=3)
    assert satoshis == 100_000_000
    # 1 adresse utilisée + 3 vides par branche, puis arrêt
    assert len(calls) == 8


@sync
async def test_xpub_with_xpub_prefix_scans_only_types_with_history():
    xpub = XPUB
    segwit_first = bitcoin_chain.derive_address(xpub, "p2wpkh", chain=0, index=0)
    fetch, calls = _stats({segwit_first: 5_000})
    assert await bitcoin_chain.xpub_balance(xpub, fetch, gap_limit=2) == 5_000
    legacy_first = bitcoin_chain.derive_address(xpub, "p2pkh", chain=0, index=0)
    assert calls.count(legacy_first) == 1  # sondée une fois, jamais parcourue
    assert bitcoin_chain.derive_address(xpub, "p2wpkh", chain=0, index=0) == FIRST_RECEIVE


# --- Coinbase : jeton d'authentification ---

def test_coinbase_jwt_with_ecdsa_key_carries_the_request_uri():
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                            serialization.NoEncryption()).decode()
    token = coinbase.build_jwt("organizations/o/apiKeys/k", pem, "GET", "/api/v3/brokerage/accounts")
    claims = jwt.decode(token, key.public_key(), algorithms=["ES256"], options={"verify_aud": False})
    assert claims["sub"] == "organizations/o/apiKeys/k"
    assert claims["uri"] == "GET api.coinbase.com/api/v3/brokerage/accounts"
    assert jwt.get_unverified_header(token)["kid"] == "organizations/o/apiKeys/k"


def test_coinbase_jwt_with_ed25519_key():
    import base64
    key = ed25519.Ed25519PrivateKey.generate()
    seed = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    secret = base64.b64encode(seed + public).decode()
    token = coinbase.build_jwt("cle-id", secret, "GET", "/api/v3/brokerage/accounts")
    claims = jwt.decode(token, key.public_key(), algorithms=["EdDSA"], options={"verify_aud": False})
    assert claims["sub"] == "cle-id"


def test_coinbase_invalid_private_key_is_rejected():
    with pytest.raises(ValueError, match="illisible"):
        coinbase.build_jwt("cle-id", "pas une clé", "GET", "/api/v3/brokerage/accounts")


# --- Service : connexion et synchronisation ---

@pytest.fixture
def prices(monkeypatch):
    table = {"BTC-USD": 100_000.0, "BTC-EUR": 90_000.0, "ETH-EUR": 3_000.0}

    async def fake_price(db, symbol):
        return table.get(symbol)

    monkeypatch.setattr(crypto_sync, "crypto_price", fake_price)
    return table


@sync
async def test_bitcoin_sync_writes_a_snapshot_in_account_currency(db_session, prices, monkeypatch):
    account = _account(db_session)
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})

    async def balance(xpub, fetch, gap_limit=20):
        return 1_000_000  # 0,01 BTC

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "xpub_balance", balance)
    await crypto_sync.sync_account(db_session, account.id)
    snapshots = db_session.query(BalanceSnapshot).filter_by(account_id=account.id).all()
    assert [s.current_value for s in snapshots] == [1000.0]
    connection = db_session.query(AccountConnection).filter_by(account_id=account.id).one()
    assert connection.last_sync_at is not None
    assert connection.last_error is None


@sync
async def test_second_sync_the_same_day_updates_the_snapshot(db_session, prices, monkeypatch):
    account = _account(db_session)
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})
    amounts = iter([1_000_000, 2_000_000])

    async def balance(xpub, fetch, gap_limit=20):
        return next(amounts)

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "xpub_balance", balance)
    await crypto_sync.sync_account(db_session, account.id)
    await crypto_sync.sync_account(db_session, account.id)
    values = [s.current_value for s in db_session.query(BalanceSnapshot).filter_by(account_id=account.id)]
    assert values == [2000.0]


@sync
async def test_manual_snapshot_of_the_day_is_never_overwritten(db_session, prices, monkeypatch):
    account = _account(db_session)
    db_session.add(BalanceSnapshot(account_id=account.id, date=utcnow_naive(), current_value=42.0, note="Relevé"))
    db_session.commit()
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})

    async def balance(xpub, fetch, gap_limit=20):
        return 1_000_000

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "xpub_balance", balance)
    await crypto_sync.sync_account(db_session, account.id)
    values = sorted(s.current_value for s in db_session.query(BalanceSnapshot).filter_by(account_id=account.id))
    assert values == [42.0, 1000.0]


@sync
async def test_coinbase_sync_values_every_currency_in_account_currency(db_session, prices, monkeypatch):
    account = _account(db_session, name="Coinbase", currency="EUR")
    secret = _ed25519_secret()
    crypto_sync.connect(db_session, account.id, "coinbase", {"key_name": "k", "private_key": secret})

    async def balances(key_name, private_key):
        assert (key_name, private_key) == ("k", secret)
        return {"BTC": 0.01, "ETH": 0.1, "EUR": 5.0, "DOGE": 0.0}

    monkeypatch.setattr(crypto_sync.coinbase, "fetch_balances", balances)
    await crypto_sync.sync_account(db_session, account.id)
    snapshot = db_session.query(BalanceSnapshot).filter_by(account_id=account.id).one()
    assert snapshot.current_value == 1205.0  # 900 + 300 + 5


@sync
async def test_failed_sync_keeps_previous_value_and_records_error(db_session, prices, monkeypatch):
    account = _account(db_session)
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})

    async def broken(xpub, fetch, gap_limit=20):
        raise RuntimeError("explorateur indisponible")

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "xpub_balance", broken)
    await crypto_sync.sync_account(db_session, account.id)
    assert db_session.query(BalanceSnapshot).filter_by(account_id=account.id).count() == 0
    connection = db_session.query(AccountConnection).filter_by(account_id=account.id).one()
    assert "indisponible" in connection.last_error


@sync
async def test_unpriced_currency_fails_instead_of_counting_zero(db_session, prices, monkeypatch):
    account = _account(db_session, name="Coinbase", currency="EUR")
    crypto_sync.connect(db_session, account.id, "coinbase", {"key_name": "k", "private_key": _ed25519_secret()})

    async def balances(key_name, private_key):
        return {"BTC": 0.01, "INCONNU": 3.0}

    monkeypatch.setattr(crypto_sync.coinbase, "fetch_balances", balances)
    await crypto_sync.sync_account(db_session, account.id)
    assert db_session.query(BalanceSnapshot).filter_by(account_id=account.id).count() == 0
    assert "INCONNU" in db_session.query(AccountConnection).one().last_error


def test_connect_refuses_a_current_account(db_session):
    account = _account(db_session, type_="courant", currency="EUR")
    with pytest.raises(BusinessRuleError):
        crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})
    assert db_session.query(AccountConnection).count() == 0


def test_connect_refuses_an_invalid_xpub(db_session):
    account = _account(db_session)
    with pytest.raises(BusinessRuleError):
        crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": "n'importe quoi"})
    assert db_session.query(AccountConnection).count() == 0


def test_secret_is_encrypted_at_rest(db_session):
    account = _account(db_session)
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})
    stored = db_session.query(AccountConnection).one()
    assert ZPUB not in stored.secret
    assert stored.hint == "zpub…tZYs"


@sync
async def test_due_sync_skips_recent_connections(db_session, prices, monkeypatch):
    fresh, stale = _account(db_session, name="A"), _account(db_session, name="B")
    for account in (fresh, stale):
        crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})
    db_session.query(AccountConnection).filter_by(account_id=fresh.id).one().last_sync_at = utcnow_naive()
    db_session.query(AccountConnection).filter_by(account_id=stale.id).one().last_sync_at = utcnow_naive() - timedelta(hours=7)
    db_session.commit()
    synced: list[int] = []

    async def fake_sync(db, account_id):
        synced.append(account_id)

    monkeypatch.setattr(crypto_sync, "sync_account", fake_sync)
    await crypto_sync.sync_due_connections(db_session)
    assert synced == [stale.id]


# --- Routes ---

def test_routes_connect_list_and_disconnect_without_leaking_the_secret(client, db_session):
    account = _account(db_session)
    response = client.put(f"/connections/{account.id}", json={"provider": "bitcoin_xpub", "credentials": {"xpub": ZPUB}})
    assert response.status_code == 200
    listing = client.get("/connections").json()
    assert listing == [{"account_id": account.id, "provider": "bitcoin_xpub", "hint": "zpub…tZYs",
                        "last_sync_at": None, "last_error": None}]
    assert ZPUB not in client.get("/connections").text
    assert client.delete(f"/connections/{account.id}").status_code == 204
    assert db_session.query(AccountConnection).count() == 0


def test_route_rejects_unknown_provider(client, db_session):
    account = _account(db_session)
    response = client.put(f"/connections/{account.id}", json={"provider": "autre", "credentials": {}})
    assert response.status_code == 422
    assert db_session.query(AccountConnection).count() == 0


@pytest.mark.parametrize("permissions", [
    {"can_view": True, "can_trade": True, "can_transfer": False},
    {"can_view": True, "can_trade": False, "can_transfer": True},
    {"can_view": False, "can_trade": False, "can_transfer": False},
])
def test_route_refuses_a_coinbase_key_that_is_not_read_only(client, db_session, monkeypatch, permissions):
    account = _account(db_session, name="Coinbase", currency="EUR")

    async def fake_permissions(key_name, private_key):
        return permissions

    monkeypatch.setattr(crypto_sync.coinbase, "fetch_permissions", fake_permissions)
    response = client.put(f"/connections/{account.id}", json={
        "provider": "coinbase", "credentials": {"key_name": "k", "private_key": _ed25519_secret()}})
    assert response.status_code == 422
    assert db_session.query(AccountConnection).count() == 0


def test_route_accepts_a_view_only_coinbase_key(client, db_session, monkeypatch):
    account = _account(db_session, name="Coinbase", currency="EUR")

    async def fake_permissions(key_name, private_key):
        return {"can_view": True, "can_trade": False, "can_transfer": False}

    monkeypatch.setattr(crypto_sync.coinbase, "fetch_permissions", fake_permissions)
    response = client.put(f"/connections/{account.id}", json={
        "provider": "coinbase", "credentials": {"key_name": "organizations/o/apiKeys/k", "private_key": _ed25519_secret()}})
    assert response.status_code == 200
    assert db_session.query(AccountConnection).one().provider == "coinbase"


# --- mempool.space : limite de débit ---

def _mempool_transport(statuses: list[int]):
    import httpx
    seen: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        status = statuses[len(seen)] if len(seen) < len(statuses) else 200
        seen.append(status)
        if status == 429:
            return httpx.Response(429, headers={"Retry-After": "3"})
        return httpx.Response(200, json={"chain_stats": {"funded_txo_sum": 700, "spent_txo_sum": 200, "tx_count": 2},
                                          "mempool_stats": {"funded_txo_sum": 0, "spent_txo_sum": 0, "tx_count": 0}})

    return httpx.MockTransport(handler), seen


@sync
async def test_mempool_fetcher_waits_and_retries_after_429():
    import httpx
    transport, seen = _mempool_transport([429, 429])
    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    async with httpx.AsyncClient(transport=transport) as http_client:
        fetch = bitcoin_chain.mempool_fetcher(http_client, sleep=fake_sleep)
        assert await fetch(FIRST_RECEIVE) == (500, True)
    assert seen == [429, 429, 200]
    assert waits.count(3.0) == 2  # Retry-After respecté


@sync
async def test_mempool_fetcher_spaces_its_requests():
    import httpx
    transport, _ = _mempool_transport([])
    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    async with httpx.AsyncClient(transport=transport) as http_client:
        fetch = bitcoin_chain.mempool_fetcher(http_client, sleep=fake_sleep)
        for _ in range(3):
            await fetch(FIRST_RECEIVE)
    assert waits == [bitcoin_chain.REQUEST_SPACING_S] * 3


@sync
async def test_mempool_fetcher_gives_up_after_repeated_429():
    import httpx
    transport, seen = _mempool_transport([429] * 10)

    async def fake_sleep(seconds: float) -> None:
        return None

    async with httpx.AsyncClient(transport=transport) as http_client:
        fetch = bitcoin_chain.mempool_fetcher(http_client, sleep=fake_sleep)
        with pytest.raises(httpx.HTTPStatusError, match="429"):
            await fetch(FIRST_RECEIVE)
    assert len(seen) == bitcoin_chain.MAX_ATTEMPTS
