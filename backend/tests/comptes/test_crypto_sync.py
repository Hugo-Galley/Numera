"""Synchronisation automatique des comptes crypto : Bitcoin par xpub (Ledger) et Coinbase par clé en lecture seule."""
import asyncio
import functools
from datetime import timedelta

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

from app.core.errors import BusinessRuleError
from app.core.i18n import tr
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


def _result(satoshis: int):
    return bitcoin_chain.ScanResult(satoshis, bitcoin_chain.ScanState(["p2wpkh"], {"p2wpkh": [0, -1]}))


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
    result = await bitcoin_chain.scan_xpub(ZPUB, fetch, gap_limit=3)
    assert result.satoshis == 100_000_000
    assert result.state == bitcoin_chain.ScanState(["p2wpkh"], {"p2wpkh": [0, 0]})
    # 1 adresse utilisée + 3 vides par branche, puis arrêt
    assert len(calls) == 8


@sync
async def test_xpub_with_xpub_prefix_scans_only_types_with_history():
    xpub = XPUB
    segwit_first = bitcoin_chain.derive_address(xpub, "p2wpkh", chain=0, index=0)
    fetch, calls = _stats({segwit_first: 5_000})
    result = await bitcoin_chain.scan_xpub(xpub, fetch, gap_limit=2)
    assert result.satoshis == 5_000
    assert result.state.kinds == ["p2wpkh"]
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

    async def balance(xpub, fetch, state=None, gap_limit=20):
        return _result(1_000_000)  # 0,01 BTC

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "scan_xpub", balance)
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

    async def balance(xpub, fetch, state=None, gap_limit=20):
        return _result(next(amounts))

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "scan_xpub", balance)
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

    async def balance(xpub, fetch, state=None, gap_limit=20):
        return _result(1_000_000)

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "scan_xpub", balance)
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

    async def broken(xpub, fetch, state=None, gap_limit=20):
        raise httpx.ConnectError(f"https://mempool.space/api/address/{FIRST_RECEIVE}")

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "scan_xpub", broken)
    await crypto_sync.sync_account(db_session, account.id)
    assert db_session.query(BalanceSnapshot).filter_by(account_id=account.id).count() == 0
    connection = db_session.query(AccountConnection).filter_by(account_id=account.id).one()
    assert connection.last_error == tr("errors.connection_unreachable")  # clair, sans l'adresse Bitcoin interrogée
    assert connection.last_sync_at is None  # une tentative ratée n'est pas une synchro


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


@pytest.mark.usefixtures("alpha_connections_on")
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

@pytest.mark.usefixtures("alpha_connections_on")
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


@pytest.mark.usefixtures("alpha_connections_on")
def test_route_rejects_unknown_provider(client, db_session):
    account = _account(db_session)
    response = client.put(f"/connections/{account.id}", json={"provider": "autre", "credentials": {}})
    assert response.status_code == 422
    assert db_session.query(AccountConnection).count() == 0


@pytest.mark.usefixtures("alpha_connections_on")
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


@pytest.mark.usefixtures("alpha_connections_on")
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
        fetch = bitcoin_chain.explorer_fetcher(http_client, sleep=fake_sleep)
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
        fetch = bitcoin_chain.explorer_fetcher(http_client, sleep=fake_sleep)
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
        fetch = bitcoin_chain.explorer_fetcher(http_client, sleep=fake_sleep)
        with pytest.raises(httpx.HTTPStatusError, match="429"):
            await fetch(FIRST_RECEIVE)
    assert len(seen) == bitcoin_chain.MAX_ATTEMPTS * len(bitcoin_chain.EXPLORERS)  # chaque explorateur essayé


@sync
async def test_incremental_scan_reads_known_addresses_plus_a_small_gap():
    second_receive = bitcoin_chain.derive_address(XPUB, "p2wpkh", chain=0, index=1)
    fetch, calls = _stats({FIRST_RECEIVE: 1_000, second_receive: 2_000, FIRST_CHANGE: 3_000})
    state = bitcoin_chain.ScanState(["p2wpkh"], {"p2wpkh": [1, 0]})
    result = await bitcoin_chain.scan_xpub(XPUB, fetch, state=state, gap_limit=2)
    assert result.satoshis == 6_000
    assert len(calls) == 7  # réception 0-1 + 2 vides, monnaie 0 + 2 vides ; aucun autre type sondé
    assert result.state == state


@sync
async def test_incremental_scan_finds_new_addresses_beyond_the_known_ones():
    second_receive = bitcoin_chain.derive_address(ZPUB, "p2wpkh", chain=0, index=1)
    fetch, _ = _stats({FIRST_RECEIVE: 1_000, second_receive: 500})
    state = bitcoin_chain.ScanState(["p2wpkh"], {"p2wpkh": [0, -1]})
    result = await bitcoin_chain.scan_xpub(ZPUB, fetch, state=state, gap_limit=2)
    assert result.satoshis == 1_500
    assert result.state.last_used == {"p2wpkh": [1, -1]}


def _flaky_transport(failures: dict[str, list[object]]):
    """Réponses par hôte : une exception httpx ou un code HTTP, puis 200."""
    import httpx
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        seen.append(host)
        queue = failures.get(host, [])
        if queue:
            failure = queue.pop(0)
            if isinstance(failure, Exception):
                raise failure
            return httpx.Response(int(failure))
        return httpx.Response(200, json={"chain_stats": {"funded_txo_sum": 9, "spent_txo_sum": 0, "tx_count": 1},
                                          "mempool_stats": {}})

    return httpx.MockTransport(handler), seen


async def _no_sleep(seconds: float) -> None:
    return None


@sync
async def test_explorer_fetcher_retries_after_timeout_and_server_error():
    import httpx
    transport, seen = _flaky_transport({"mempool.space": [httpx.ReadTimeout("lent"), 503]})
    async with httpx.AsyncClient(transport=transport) as http_client:
        fetch = bitcoin_chain.explorer_fetcher(http_client, sleep=_no_sleep)
        assert await fetch(FIRST_RECEIVE) == (9, True)
    assert seen == ["mempool.space"] * 3


@sync
async def test_explorer_fetcher_falls_back_to_blockstream():
    import httpx
    down = [httpx.ConnectError("hors ligne")] * bitcoin_chain.MAX_ATTEMPTS
    transport, seen = _flaky_transport({"mempool.space": list(down)})
    async with httpx.AsyncClient(transport=transport) as http_client:
        fetch = bitcoin_chain.explorer_fetcher(http_client, sleep=_no_sleep)
        assert await fetch(FIRST_RECEIVE) == (9, True)
        assert await fetch(FIRST_RECEIVE) == (9, True)
    assert seen[-2:] == ["blockstream.info", "blockstream.info"]  # reste sur l'explorateur qui répond


@sync
async def test_explorer_fetcher_does_not_retry_a_client_error():
    import httpx
    transport, seen = _flaky_transport({"mempool.space": [400]})
    async with httpx.AsyncClient(transport=transport) as http_client:
        fetch = bitcoin_chain.explorer_fetcher(http_client, sleep=_no_sleep)
        with pytest.raises(httpx.HTTPStatusError, match="400"):
            await fetch(FIRST_RECEIVE)
    assert seen == ["mempool.space"]


@sync
async def test_bitcoin_sync_reuses_the_scan_state_then_rescans_weekly(db_session, prices, monkeypatch, frozen_clock):
    account = _account(db_session)
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})
    received: list[tuple[object, int]] = []

    async def scan(xpub, fetch, state=None, gap_limit=20):
        received.append((state, gap_limit))
        return _result(1_000_000)

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "scan_xpub", scan)
    await crypto_sync.sync_account(db_session, account.id)
    await crypto_sync.sync_account(db_session, account.id)
    assert received[0] == (None, bitcoin_chain.DEFAULT_GAP_LIMIT)  # premier passage : parcours complet
    assert received[1] == (bitcoin_chain.ScanState(["p2wpkh"], {"p2wpkh": [0, -1]}), crypto_sync.INCREMENTAL_GAP)

    frozen_clock.tick(timedelta(days=8))
    await crypto_sync.sync_account(db_session, account.id)
    assert received[2] == (None, bitcoin_chain.DEFAULT_GAP_LIMIT)  # parcours complet chaque semaine


def test_reconnecting_forgets_the_scan_state(db_session):
    account = _account(db_session)
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})
    connection = db_session.query(AccountConnection).one()
    connection.scan_state = '{"kinds": ["p2wpkh"]}'
    db_session.commit()
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": XPUB})
    assert db_session.query(AccountConnection).one().scan_state is None


@sync
async def test_empty_xpub_is_fully_rescanned_at_each_sync(db_session, prices, monkeypatch):
    account = _account(db_session)
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})
    received: list[object] = []

    async def scan(xpub, fetch, state=None, gap_limit=20):
        received.append(state)
        return bitcoin_chain.ScanResult(0, bitcoin_chain.ScanState([], {}))

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "scan_xpub", scan)
    await crypto_sync.sync_account(db_session, account.id)
    await crypto_sync.sync_account(db_session, account.id)
    assert received == [None, None]


@pytest.fixture
def rates(monkeypatch):
    async def fake_rates(base="EUR"):
        return {"EUR": 1.0, "USD": 1.25}

    monkeypatch.setattr(crypto_sync, "get_exchange_rates", fake_rates)


async def _coinbase_value(db_session, monkeypatch, holdings, currency="EUR"):
    account = _account(db_session, name="Coinbase", currency=currency)
    crypto_sync.connect(db_session, account.id, "coinbase", {"key_name": "k", "private_key": _ed25519_secret()})

    async def balances(key_name, private_key):
        return holdings

    monkeypatch.setattr(crypto_sync.coinbase, "fetch_balances", balances)
    connection = await crypto_sync.sync_account(db_session, account.id)
    snapshots = db_session.query(BalanceSnapshot).filter_by(account_id=account.id).all()
    return connection, [s.current_value for s in snapshots]


@sync
async def test_stablecoins_are_valued_at_par_with_their_currency(db_session, prices, rates, monkeypatch):
    connection, values = await _coinbase_value(db_session, monkeypatch, {"EURC": 100.0, "USDC": 125.0, "USDT": 12.5})
    assert connection.last_error is None
    assert values == [210.0]  # 100 € + 100 € + 10 €


@sync
async def test_crypto_without_a_direct_pair_goes_through_its_usd_price(db_session, prices, rates, monkeypatch):
    prices["SOL-USD"] = 200.0  # pas de SOL-EUR
    connection, values = await _coinbase_value(db_session, monkeypatch, {"SOL": 1.0})
    assert connection.last_error is None
    assert values == [160.0]


@sync
async def test_account_currency_without_a_rate_fails_instead_of_writing_zero(db_session, prices, monkeypatch):
    """Compte en SEK, taux SEK indisponible (hors ligne) : ni 100 USDC ni 1 SOL coté en dollars ne valent 0."""
    prices["SOL-USD"] = 200.0
    account = _account(db_session, name="Coinbase", currency="SEK")
    crypto_sync.connect(db_session, account.id, "coinbase", {"key_name": "k", "private_key": _ed25519_secret()})
    for holdings in ({"USDC": 100.0}, {"SOL": 1.0}):
        async def balances(key_name, private_key, holdings=holdings):
            return holdings

        monkeypatch.setattr(crypto_sync.coinbase, "fetch_balances", balances)
        await crypto_sync.sync_account(db_session, account.id)
        assert db_session.query(BalanceSnapshot).filter_by(account_id=account.id).count() == 0
        assert "SEK" in db_session.query(AccountConnection).one().last_error


@sync
async def test_prices_are_read_without_holding_the_write_lock(db_session, fresh_db, monkeypatch):
    """Le cours suivant est demandé au réseau : une écriture concurrente doit passer (jamais « database is locked »)."""
    from sqlalchemy import text

    from app.integrations import yahoo_finance

    async def chart(client, sym, params):
        with fresh_db() as other:
            other.execute(text("PRAGMA busy_timeout = 100"))
            other.execute(text("UPDATE accounts SET name = name"))
            other.commit()
        return {"meta": {"regularMarketPrice": 10.0, "currency": "EUR"}}

    monkeypatch.setattr(yahoo_finance, "fetch_chart", chart)
    account = _account(db_session, name="Coinbase", currency="EUR")
    crypto_sync.connect(db_session, account.id, "coinbase", {"key_name": "k", "private_key": _ed25519_secret()})

    async def balances(key_name, private_key):
        return {"BTC": 1.0, "ETH": 1.0, "SOL": 1.0}

    monkeypatch.setattr(crypto_sync.coinbase, "fetch_balances", balances)
    await crypto_sync.sync_account(db_session, account.id)
    assert db_session.query(AccountConnection).one().last_error is None
    assert db_session.query(BalanceSnapshot).filter_by(account_id=account.id).one().current_value == 30.0


# --- Coinbase : fonds en staking ---

def _coinbase_api(monkeypatch, accounts, positions):
    """Faux api.coinbase.com : comptes « brokerage » et détail du portefeuille de la clé."""
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == coinbase.PERMISSIONS_PATH:
            return httpx.Response(200, json={"can_view": True, "portfolio_uuid": "p-1"})
        if request.url.path == coinbase.ACCOUNTS_PATH:
            return httpx.Response(200, json={"accounts": accounts, "has_next": False, "cursor": ""})
        assert request.url.path == f"{coinbase.PORTFOLIOS_PATH}/p-1"
        return httpx.Response(200, json={"breakdown": {"spot_positions": positions}})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(coinbase.httpx, "AsyncClient", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    return paths


def _wallet(currency, available, hold="0"):
    return {"currency": currency, "available_balance": {"value": available, "currency": currency},
            "hold": {"value": hold, "currency": currency}}


@sync
async def test_coinbase_counts_staked_funds_missing_from_the_accounts(monkeypatch):
    _coinbase_api(monkeypatch, [_wallet("BTC", "0.003"), _wallet("ETH", "0"), _wallet("EUR", "5", hold="2")], [
        {"asset": "BTC", "total_balance_crypto": 0.003, "is_cash": False, "account_type": "ACCOUNT_TYPE_WALLET"},
        {"asset": "ETH", "total_balance_crypto": 0.2, "is_cash": False, "account_type": "ACCOUNT_TYPE_STAKED_FUNDS"},
        {"asset": "EUR", "total_balance_crypto": 99.0, "is_cash": True, "account_type": "ACCOUNT_TYPE_FIAT"},
    ])
    assert await coinbase.fetch_balances("k", _ed25519_secret()) == {"BTC": 0.003, "ETH": 0.2, "EUR": 7.0}


@sync
async def test_coinbase_adds_wallet_and_staked_positions_without_counting_twice(monkeypatch):
    _coinbase_api(monkeypatch, [_wallet("ETH", "0.5")], [
        {"asset": "ETH", "total_balance_crypto": 0.5, "is_cash": False, "account_type": "ACCOUNT_TYPE_WALLET"},
        {"asset": "ETH2", "total_balance_crypto": 0.25, "is_cash": False, "account_type": "ACCOUNT_TYPE_STAKED_FUNDS"},
    ])
    assert await coinbase.fetch_balances("k", _ed25519_secret()) == {"ETH": 0.75}


# --- Bitcoin : première adresse jamais utilisée ---

@sync
async def test_xpub_whose_first_address_is_unused_is_still_found():
    second = bitcoin_chain.derive_address(XPUB, "p2wpkh", chain=0, index=1)
    fetch, _ = _stats({second: 7_000})
    result = await bitcoin_chain.scan_xpub(XPUB, fetch, gap_limit=3)
    assert result.satoshis == 7_000
    assert result.state == bitcoin_chain.ScanState(["p2wpkh"], {"p2wpkh": [1, -1]})


# --- Échecs : message, reprise, passages simultanés ---

@pytest.mark.usefixtures("alpha_connections_on")
@sync
async def test_failed_sync_is_retried_at_the_next_cycle_and_keeps_the_last_success_date(db_session, prices, monkeypatch, frozen_clock):
    account = _account(db_session)
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})
    outcomes = iter([_result(1_000_000), httpx.ReadTimeout("délai"), _result(2_000_000)])

    async def scan(xpub, fetch, state=None, gap_limit=20):
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "scan_xpub", scan)
    connection = await crypto_sync.sync_account(db_session, account.id)
    first_success = connection.last_sync_at
    frozen_clock.tick(timedelta(hours=7))
    await crypto_sync.sync_due_connections(db_session)
    db_session.refresh(connection)
    assert connection.last_error is not None
    assert connection.last_sync_at == first_success
    frozen_clock.tick(timedelta(hours=1))
    await crypto_sync.sync_due_connections(db_session)
    db_session.refresh(connection)
    assert connection.last_error is None
    assert connection.last_sync_at > first_success


@sync
async def test_unreadable_credentials_ask_to_reconnect(db_session, prices):
    account = _account(db_session)
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})
    db_session.query(AccountConnection).one().secret = "enc:v1:illisible"  # SECRET_KEY changée
    db_session.commit()
    connection = await crypto_sync.sync_account(db_session, account.id)
    assert connection.last_error == tr("errors.connection_credentials_unreadable")


@pytest.mark.parametrize(("status", "key"), [(401, "errors.connection_key_rejected"), (403, "errors.connection_key_rejected"),
                                             (429, "errors.connection_unreachable"), (503, "errors.connection_unreachable")])
@sync
async def test_coinbase_http_errors_are_explained(db_session, prices, monkeypatch, status, key):
    account = _account(db_session, name="Coinbase", currency="EUR")
    crypto_sync.connect(db_session, account.id, "coinbase", {"key_name": "k", "private_key": _ed25519_secret()})

    async def refused(key_name, private_key):
        request = httpx.Request("GET", "https://api.coinbase.com/x")
        raise httpx.HTTPStatusError("refus", request=request, response=httpx.Response(status, request=request))

    monkeypatch.setattr(crypto_sync.coinbase, "fetch_balances", refused)
    connection = await crypto_sync.sync_account(db_session, account.id)
    assert connection.last_error == tr(key)


@sync
async def test_two_syncs_of_the_same_account_never_overlap(db_session, prices, monkeypatch):
    account = _account(db_session)
    crypto_sync.connect(db_session, account.id, "bitcoin_xpub", {"xpub": ZPUB})

    async def scan(xpub, fetch, state=None, gap_limit=20):
        with pytest.raises(BusinessRuleError):  # clic sur « Synchroniser » pendant la tâche de fond
            await crypto_sync.sync_account(db_session, account.id)
        return _result(1_000_000)

    monkeypatch.setattr(crypto_sync.bitcoin_chain, "scan_xpub", scan)
    connection = await crypto_sync.sync_account(db_session, account.id)
    assert connection.last_error is None
    assert db_session.query(BalanceSnapshot).filter_by(account_id=account.id).count() == 1
