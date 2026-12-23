"""Logos de titres et de cryptos : téléchargés par le serveur chez des services fixes, puis gardés sur disque.

Le navigateur ne contacte jamais ces services (il leur donnerait la liste des titres affichés). Le nom du fichier est
une empreinte à clé (HMAC) : la route image est publique, une empreinte simple laisserait un inconnu tester un titre.
"""
import asyncio
import contextlib
import hashlib
import hmac
import os
import re
import uuid
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import anyio
import httpx

from app.core.circuit_breaker import CircuitBreaker
from app.core.config import settings
from app.core.logging import get_logger
from app.core.time import utcnow_aware
from app.domain.company_logos import LogoSource
from app.integrations import logos

logger = get_logger(__name__)

REF_RE = re.compile(r"^co:([0-9a-f]{32})$")
MAX_BYTES = 200_000
MAX_REDIRECTS = 2
MAX_FILES = 3000  # images et échecs mémorisés ; au-delà, les plus anciens sont effacés
MISSING_TTL = timedelta(days=7)
OUTAGE_TTL = timedelta(minutes=10)
CONCURRENCY = 6

_URLS = {
    "symbol": "https://assets.parqet.com/logos/symbol/{}?format=png",
    "isin": "https://assets.parqet.com/logos/isin/{}?format=png",
    "coin": "https://assets.coincap.io/assets/icons/{}@2x.png",
    "coin_alt": "https://cdn.jsdelivr.net/gh/spothq/cryptocurrency-icons@master/128/color/{}.png",
    "favicon": "https://www.google.com/s2/favicons?domain={}&sz=128",
}
# Une redirection hors de ces hôtes est refusée (le service de favicons de Google renvoie vers gstatic)
_HOSTS = re.compile(r"^(assets\.parqet\.com|assets\.coincap\.io|cdn\.jsdelivr\.net|www\.google\.com|t\d\.gstatic\.com)$")
_BREAKERS = {kind: CircuitBreaker(cooldown=OUTAGE_TTL) for kind in _URLS}


def create_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=5.0, follow_redirects=False)


def _bitmap_type(content: bytes) -> str | None:
    """Type d'après les premiers octets ; jamais de SVG, qui peut porter du script."""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def _directory() -> Path:
    return logos.LOGOS_DIR / "companies"


def _digest(source: LogoSource) -> str:
    message = f"company-logo:{source[0]}:{source[1]}".encode()
    return hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()[:32]


def read_image(ref: str) -> tuple[bytes, str] | None:
    """Image déjà en cache et son type ; aucune recherche ici, la route qui l'appelle est publique."""
    match = REF_RE.match(ref)
    path = _directory() / match.group(1) if match else None
    if path is None or not path.is_file():
        return None
    content = path.read_bytes()
    ctype = _bitmap_type(content)
    return (content, ctype) if ctype else None


def _known(digest: str) -> bool | None:
    """True : image en cache ; False : échec encore mémorisé ; None : à chercher."""
    if (_directory() / digest).is_file():
        return True
    try:
        until = float((_directory() / f"{digest}.miss").read_text())
    except (OSError, ValueError):
        return None
    return False if until > utcnow_aware().timestamp() else None


def _prune(directory: Path, keep: str) -> None:
    ages = []
    for path in directory.iterdir():
        with contextlib.suppress(FileNotFoundError):  # effacé ou renommé par une demande simultanée
            ages.append((path.stat().st_mtime_ns, path))
    others = sorted((age, path) for age, path in ages if path.name != keep)
    for _age, path in others[:max(0, len(others) - MAX_FILES + 1)]:
        path.unlink(missing_ok=True)


def _write(name: str, content: bytes) -> bool:
    """Écriture atomique ; False si le disque refuse (un logo manquant n'est pas une erreur pour la page)."""
    directory = _directory()
    temporary = directory / f"{name}.{uuid.uuid4().hex}.tmp"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        _prune(directory, name)
        temporary.write_bytes(content)
        os.replace(temporary, directory / name)
    except OSError as exc:
        temporary.unlink(missing_ok=True)
        logger.warning("Company logo not cached: %s", exc)
        return False
    return True


def _remember_failure(digest: str, ttl: timedelta) -> None:
    _write(f"{digest}.miss", str((utcnow_aware() + ttl).timestamp()).encode())


async def _read_capped(response: httpx.Response) -> bytes | None:
    content = b""
    async for chunk in response.aiter_bytes():
        content += chunk
        if len(content) > MAX_BYTES:
            return None
    return content


async def _download(client: httpx.AsyncClient, url: str) -> bytes | None:
    """Image, ou None si le service ne l'a pas ; `httpx.HTTPError` s'il est en panne."""
    for _ in range(MAX_REDIRECTS + 1):
        target = urlsplit(url)
        if target.scheme != "https" or not _HOSTS.match(target.hostname or ""):
            return None
        async with client.stream("GET", url) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers["location"])
                continue
            if response.status_code == 429 or response.status_code >= 500:
                response.raise_for_status()
            if response.status_code != 200 or not response.headers.get("content-type", "").startswith("image/"):
                return None
            content = await _read_capped(response)
            return content if content and _bitmap_type(content) else None
    return None


class LogoFetcher:
    """Recherches d'une même demande : un seul client, concurrence bornée, une source jamais demandée deux fois."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client
        self._slots = asyncio.Semaphore(CONCURRENCY)
        self._tasks: dict[LogoSource, asyncio.Task[bool]] = {}

    async def first_ref(self, sources: list[LogoSource]) -> str | None:
        """Référence de la première source qui a une image."""
        for source in sources:
            if source not in self._tasks:
                self._tasks[source] = asyncio.create_task(self._available(source))
            if await self._tasks[source]:
                return f"co:{_digest(source)}"
        return None

    async def _available(self, source: LogoSource) -> bool:
        digest = _digest(source)
        known = await anyio.to_thread.run_sync(_known, digest)
        if known is not None:
            return known
        async with self._slots:
            return await self._fetch(source, digest)

    async def _fetch(self, source: LogoSource, digest: str) -> bool:
        kind, identifier = source
        breaker = _BREAKERS[kind]
        if not breaker.allow():
            return False
        try:
            content = await _download(self._client, _URLS[kind].format(quote(identifier, safe="")))
        except httpx.HTTPError as exc:
            breaker.failure()
            logger.warning("Company logo service unavailable (%s): %s", kind, type(exc).__name__)
            await anyio.to_thread.run_sync(_remember_failure, digest, OUTAGE_TTL)
            return False
        breaker.success()
        if content is None:
            await anyio.to_thread.run_sync(_remember_failure, digest, MISSING_TTL)
            return False
        return await anyio.to_thread.run_sync(_write, digest, content)
