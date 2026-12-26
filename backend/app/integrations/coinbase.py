"""Soldes d'un compte Coinbase, lus avec une clé d'API CDP en lecture seule (permission « View »).

Authentification : un JWT court signé par la clé privée (ECDSA ES256 ou Ed25519), un par requête.
Seul appel sortant de ce module : `api.coinbase.com`.
"""
import base64
import secrets
import time
from typing import Any

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

API_HOST = "api.coinbase.com"
ACCOUNTS_PATH = "/api/v3/brokerage/accounts"
PERMISSIONS_PATH = "/api/v3/brokerage/key_permissions"
PORTFOLIOS_PATH = "/api/v3/brokerage/portfolios"
HTTP_TIMEOUT_S = 15.0
JWT_TTL_S = 120


def _signing_key(private_key: str) -> tuple[Any, str]:
    text = private_key.strip().replace("\\n", "\n")
    if "BEGIN" in text:
        try:
            key = serialization.load_pem_private_key(text.encode(), password=None)
        except (ValueError, TypeError) as exc:
            raise ValueError("clé privée Coinbase illisible") from exc
        if not isinstance(key, ec.EllipticCurvePrivateKey):
            raise ValueError("clé PEM attendue : ECDSA")
        return key, "ES256"
    try:
        raw = base64.b64decode(text, validate=True)
    except ValueError as exc:
        raise ValueError("clé privée Coinbase illisible") from exc
    if len(raw) not in (32, 64):
        raise ValueError("clé privée Coinbase illisible")
    return ed25519.Ed25519PrivateKey.from_private_bytes(raw[:32]), "EdDSA"


def build_jwt(key_name: str, private_key: str, method: str, path: str) -> str:
    key, algorithm = _signing_key(private_key)
    now = int(time.time())
    claims = {"sub": key_name, "iss": "cdp", "nbf": now, "exp": now + JWT_TTL_S, "uri": f"{method} {API_HOST}{path}"}
    headers = {"kid": key_name, "nonce": secrets.token_hex(16)}
    return jwt.encode(claims, key, algorithm=algorithm, headers=headers)


async def _get(http_client: httpx.AsyncClient, key_name: str, private_key: str, path: str,
               params: dict[str, str] | None = None) -> dict[str, Any]:
    token = build_jwt(key_name, private_key, "GET", path)
    response = await http_client.get(f"https://{API_HOST}{path}", params=params,
                                     headers={"Authorization": f"Bearer {token}"})
    response.raise_for_status()
    data: dict[str, Any] = response.json()
    return data


async def fetch_permissions(key_name: str, private_key: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT_S) as http_client:
        return await _get(http_client, key_name, private_key, PERMISSIONS_PATH)


async def _wallet_balances(http_client: httpx.AsyncClient, key_name: str, private_key: str) -> dict[str, float]:
    """Disponible + bloqué par devise, toutes pages confondues ; les fonds en staking n'y figurent pas."""
    balances: dict[str, float] = {}
    cursor = ""
    while True:
        params = {"limit": "250", **({"cursor": cursor} if cursor else {})}
        data = await _get(http_client, key_name, private_key, ACCOUNTS_PATH, params)
        for account in data.get("accounts", []):
            currency = _asset(account.get("currency"))
            amount = sum(float((account.get(field) or {}).get("value", 0) or 0)
                         for field in ("available_balance", "hold"))
            if currency:
                balances[currency] = balances.get(currency, 0.0) + amount
        cursor = str(data.get("cursor") or "")
        if not data.get("has_next") or not cursor:
            return balances


async def _portfolio_balances(http_client: httpx.AsyncClient, key_name: str, private_key: str) -> dict[str, float]:
    """Quantité totale par crypto du portefeuille de la clé, fonds en staking compris (`ACCOUNT_TYPE_STAKED_FUNDS`)."""
    portfolio = (await _get(http_client, key_name, private_key, PERMISSIONS_PATH))["portfolio_uuid"]
    data = await _get(http_client, key_name, private_key, f"{PORTFOLIOS_PATH}/{portfolio}")
    balances: dict[str, float] = {}
    for position in data["breakdown"].get("spot_positions") or []:
        asset = _asset(position.get("asset"))
        if asset and not position.get("is_cash"):
            balances[asset] = balances.get(asset, 0.0) + float(position.get("total_balance_crypto") or 0)
    return balances


def _asset(code: object) -> str:
    """Code de l'actif ; `ETH2` est l'ancien nom de l'ETH en staking chez Coinbase."""
    asset = str(code or "").upper()
    return "ETH" if asset == "ETH2" else asset


async def fetch_balances(key_name: str, private_key: str) -> dict[str, float]:
    """Quantité détenue par devise, staking compris.

    Les deux lectures se recouvrent : la plus grande quantité par devise est retenue, jamais leur somme."""
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT_S) as http_client:
        wallets = await _wallet_balances(http_client, key_name, private_key)
        portfolio = await _portfolio_balances(http_client, key_name, private_key)
    return {asset: max(wallets.get(asset, 0.0), portfolio.get(asset, 0.0)) for asset in {**wallets, **portfolio}}
