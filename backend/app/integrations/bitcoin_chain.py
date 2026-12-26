"""Solde Bitcoin d'une clé publique étendue (xpub / ypub / zpub, par exemple exportée de Ledger Live).

Les adresses sont dérivées ici, en local (`embit`) : la xpub ne quitte jamais le serveur. Seules les adresses,
une par une, sont envoyées à un explorateur public (mempool.space, blockstream.info en secours : seuls appels
sortants de ce module).
"""
import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import httpx
from embit import bip32, script  # type: ignore[import-untyped]
from embit.networks import NETWORKS  # type: ignore[import-untyped]

# Explorateurs Esplora (même API) : mempool.space, puis blockstream.info en secours
EXPLORERS = ("https://mempool.space/api", "https://blockstream.info/api")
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


@dataclass
class ScanState:
    """Ce qu'un parcours a appris : types d'adresse en usage et dernier index utilisé par branche (-1 : aucun)."""

    kinds: list[str]
    last_used: dict[str, list[int]] = field(default_factory=dict)


@dataclass
class ScanResult:
    satoshis: int
    state: ScanState


async def _scan_chain(xpub: str, kind: str, chain: int, fetch: AddressFetcher, gap_limit: int,
                      known_last: int) -> tuple[int, int]:
    """(satoshis, dernier index utilisé) : toutes les adresses jusqu'à `known_last`, puis jusqu'à `gap_limit` vides."""
    total, empty_run, index, last_used = 0, 0, 0, -1
    while index <= known_last or empty_run < gap_limit:
        satoshis, used = await fetch(derive_address(xpub, kind, chain, index))
        total += satoshis
        if used:
            empty_run, last_used = 0, index
        else:
            empty_run += 1
        index += 1
    return total, max(last_used, known_last)


def _memoized(fetch: AddressFetcher) -> AddressFetcher:
    seen: dict[str, tuple[int, bool]] = {}

    async def cached(address: str) -> tuple[int, bool]:
        if address not in seen:
            seen[address] = await fetch(address)
        return seen[address]

    return cached


async def scan_xpub(xpub: str, fetch: AddressFetcher, state: ScanState | None = None,
                    gap_limit: int = DEFAULT_GAP_LIMIT) -> ScanResult:
    """Solde en satoshis et état du parcours.

    Sans `state` (premier passage) : chaque type d'adresse possible est sondé sur sa première adresse de réception
    et seuls ceux qui ont servi sont parcourus ; si aucune première adresse n'a servi, tous les types le sont (un
    portefeuille peut avoir commencé plus loin). Avec `state` : seuls les types connus, les adresses déjà utilisées
    sont relues et la recherche d'adresses nouvelles s'arrête après `gap_limit` vides."""
    fetch = _memoized(fetch)
    if state is None:
        kinds = [kind for kind in candidate_kinds(xpub) if (await fetch(derive_address(xpub, kind, RECEIVE, 0)))[1]] or candidate_kinds(xpub)
        known: dict[str, list[int]] = {}
    else:
        kinds, known = list(state.kinds), state.last_used
    total, last_used = 0, {}
    for kind in kinds:
        last = list(known.get(kind, [-1, -1]))
        for chain in (RECEIVE, CHANGE):
            satoshis, last[chain] = await _scan_chain(xpub, kind, chain, fetch, gap_limit, last[chain])
            total += satoshis
        if max(last) >= 0:
            last_used[kind] = last
    return ScanResult(total, ScanState(list(last_used), last_used))


def _retry_delay(response: httpx.Response | None, attempt: int) -> float:
    try:
        return max(float(response.headers.get("Retry-After", "")) if response is not None else 0.0, 1.0)
    except ValueError:
        return float(2 ** attempt)


async def _get_with_retries(http_client: httpx.AsyncClient, url: str,
                            sleep: Callable[[float], Awaitable[None]]) -> httpx.Response:
    """Réessaie sur délai dépassé, coupure réseau, 429 et 5xx ; une autre erreur 4xx est levée tout de suite."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = await http_client.get(url)
        except (httpx.TimeoutException, httpx.TransportError):
            if attempt == MAX_ATTEMPTS:
                raise
            await sleep(float(2 ** attempt))
            continue
        if (response.status_code == 429 or response.status_code >= 500) and attempt < MAX_ATTEMPTS:
            await sleep(_retry_delay(response, attempt))
            continue
        response.raise_for_status()
        return response
    raise AssertionError("inaccessible")  # la dernière tentative lève ou renvoie


def _is_outage(exc: httpx.HTTPError) -> bool:
    """Panne ou saturation de l'explorateur (un autre peut répondre), pas une requête refusée."""
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return True


def explorer_fetcher(http_client: httpx.AsyncClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                     explorers: tuple[str, ...] | None = None) -> AddressFetcher:
    """Solde (confirmé + en attente) et usage d'une adresse, lus sur un explorateur Esplora public.

    Un explorateur qui ne répond plus est abandonné pour le suivant, et le parcours reste ensuite sur celui-ci."""
    candidates = list(explorers or EXPLORERS)

    async def fetch(address: str) -> tuple[int, bool]:
        await sleep(REQUEST_SPACING_S)
        while True:
            try:
                response = await _get_with_retries(http_client, f"{candidates[0]}/address/{address}", sleep)
                break
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                if not _is_outage(exc) or len(candidates) == 1:
                    raise
                candidates.pop(0)
        data = response.json()
        chain, pool = data.get("chain_stats") or {}, data.get("mempool_stats") or {}
        satoshis = sum(int(s.get("funded_txo_sum", 0)) - int(s.get("spent_txo_sum", 0)) for s in (chain, pool))
        used = int(chain.get("tx_count", 0)) + int(pool.get("tx_count", 0)) > 0
        return satoshis, used

    return fetch


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=HTTP_TIMEOUT_S)
