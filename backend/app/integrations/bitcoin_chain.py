"""Solde Bitcoin d'une clé publique étendue (xpub / ypub / zpub, par exemple exportée de Ledger Live).

Les adresses sont dérivées ici, en local (`embit`) : la xpub ne quitte jamais le serveur. Seules les adresses,
une par une, sont envoyées à l'explorateur public mempool.space (seul appel sortant de ce module).
"""
import asyncio
from collections.abc import Awaitable, Callable

import httpx
from embit import bip32, script  # type: ignore[import-untyped]
from embit.networks import NETWORKS  # type: ignore[import-untyped]

MEMPOOL_API = "https://mempool.space/api"
HTTP_TIMEOUT_S = 15.0
DEFAULT_GAP_LIMIT = 20  # règle des portefeuilles : 20 adresses vides d'affilée = fin de la branche
RECEIVE, CHANGE = 0, 1
# mempool.space limite le débit (429) : requêtes espacées, puis attente et reprise si la limite est atteinte
REQUEST_SPACING_S = 0.5
MAX_ATTEMPTS = 5

# Le préfixe fixe le type d'adresse ; « xpub » est ambigu (Ledger Live l'affiche aussi pour du SegWit natif)
_KINDS_BY_PREFIX = {"zpub": ["p2wpkh"], "ypub": ["p2sh-p2wpkh"], "xpub": ["p2wpkh", "p2sh-p2wpkh", "p2pkh"]}

AddressFetcher = Callable[[str], Awaitable[tuple[int, bool]]]


def _key(xpub: str) -> bip32.HDKey:
    try:
        key = bip32.HDKey.from_string(xpub.strip())
    except Exception as exc:  # embit lève des erreurs variées (base58, checksum, longueur)
        raise ValueError("clé publique étendue invalide") from exc
    if key.is_private:
        raise ValueError("clé privée refusée : seule la clé publique étendue est nécessaire")
    return key


def candidate_kinds(xpub: str) -> list[str]:
    kinds = _KINDS_BY_PREFIX.get(xpub.strip()[:4])
    if kinds is None:
        raise ValueError("préfixe attendu : xpub, ypub ou zpub")
    return list(kinds)


def validate(xpub: str) -> None:
    candidate_kinds(xpub)
    _key(xpub)


def derive_address(xpub: str, kind: str, chain: int, index: int) -> str:
    child = _key(xpub).derive([chain, index])
    if kind == "p2wpkh":
        out = script.p2wpkh(child)
    elif kind == "p2sh-p2wpkh":
        out = script.p2sh(script.p2wpkh(child))
    elif kind == "p2pkh":
        out = script.p2pkh(child)
    else:
        raise ValueError(f"type d'adresse inconnu : {kind}")
    return str(out.address(NETWORKS["main"]))


async def _scan_chain(xpub: str, kind: str, chain: int, fetch: AddressFetcher, gap_limit: int, start: int = 0) -> int:
    total, empty_run, index = 0, 0, start
    while empty_run < gap_limit:
        satoshis, used = await fetch(derive_address(xpub, kind, chain, index))
        total += satoshis
        empty_run = 0 if used else empty_run + 1
        index += 1
    return total


async def xpub_balance(xpub: str, fetch: AddressFetcher, gap_limit: int = DEFAULT_GAP_LIMIT) -> int:
    """Solde en satoshis. Un type d'adresse n'est parcouru que si sa première adresse de réception a servi."""
    total = 0
    for kind in candidate_kinds(xpub):
        satoshis, used = await fetch(derive_address(xpub, kind, RECEIVE, 0))
        if not used:
            continue
        total += satoshis + await _scan_chain(xpub, kind, RECEIVE, fetch, gap_limit, start=1)
        total += await _scan_chain(xpub, kind, CHANGE, fetch, gap_limit)
    return total


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    try:
        return max(float(response.headers.get("Retry-After", "")), 1.0)
    except ValueError:
        return float(2 ** attempt)


def mempool_fetcher(http_client: httpx.AsyncClient,
                    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> AddressFetcher:
    """Solde (confirmé + en attente) et usage d'une adresse, lus sur mempool.space."""

    async def fetch(address: str) -> tuple[int, bool]:
        await sleep(REQUEST_SPACING_S)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            response = await http_client.get(f"{MEMPOOL_API}/address/{address}")
            if response.status_code != 429 or attempt == MAX_ATTEMPTS:
                break
            await sleep(_retry_delay(response, attempt))
        response.raise_for_status()
        data = response.json()
        chain, pool = data.get("chain_stats", {}), data.get("mempool_stats", {})
        satoshis = sum(int(s.get("funded_txo_sum", 0)) - int(s.get("spent_txo_sum", 0)) for s in (chain, pool))
        used = int(chain.get("tx_count", 0)) + int(pool.get("tx_count", 0)) > 0
        return satoshis, used

    return fetch


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=HTTP_TIMEOUT_S)
