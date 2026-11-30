"""Canaux d'envoi des notifications push : ntfy (serveur choisi par l'utilisateur) et Telegram.

Seuls appels sortants de ce module : le serveur ntfy configuré et `api.telegram.org`.
"""
from __future__ import annotations

import asyncio
import socket
from collections.abc import Awaitable
from typing import Any, Protocol

import httpx

from app.core.logging import get_logger
from app.core.url_safety import allowed_hosts, host_of, is_public_ip, is_static_destination_allowed

logger = get_logger(__name__)

DEFAULT_NTFY_SERVER = "https://ntfy.sh"
HTTP_TIMEOUT_S = 10.0
NTFY_PRIORITY = {"low": 2, "default": 3, "medium": 3, "high": 4}


class UnsafeDestinationError(Exception):
    """Le serveur ntfy vise une adresse interne (bouclage, privée, link-local, service Docker)."""


async def resolve_host(host: str) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


async def ensure_public_destination(url: str) -> None:
    """Refuse une URL interne, y compris un nom public qui se résout vers le réseau interne.

    Limite connue : entre cette résolution et celle de httpx, un DNS hostile peut changer de réponse
    (rebinding) ; le contrôle borne le cas courant, la règle d'or reste de ne pas exposer de service
    interne sans authentification.
    """
    host = host_of(url)
    if host in allowed_hosts():
        return
    if not is_static_destination_allowed(url):
        raise UnsafeDestinationError(host)
    addresses = await resolve_host(host)
    if not addresses or not all(is_public_ip(address) for address in addresses):
        raise UnsafeDestinationError(host)


class Channel(Protocol):
    name: str

    def send(self, title: str, body: str, priority: str = "default", url: str | None = None) -> Awaitable[None]: ...


class NtfyChannel:
    """Publication JSON sur la racine du serveur (UTF-8 sans souci, contrairement aux en-têtes HTTP)."""

    name = "ntfy"

    def __init__(self, server: str, topic: str, token: str | None, transport: httpx.AsyncBaseTransport | None = None):
        self.server = (server or DEFAULT_NTFY_SERVER).rstrip("/") + "/"
        self.topic = topic
        self.token = token
        self.transport = transport

    async def send(self, title: str, body: str, priority: str = "default", url: str | None = None) -> None:
        payload: dict[str, Any] = {"topic": self.topic, "title": title, "message": body, "priority": NTFY_PRIORITY.get(priority, 3)}
        if url:
            payload["click"] = url
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        await ensure_public_destination(self.server)
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT_S, transport=self.transport) as client:
            response = await client.post(self.server, json=payload, headers=headers)
            response.raise_for_status()


class TelegramChannel:
    name = "telegram"

    def __init__(self, bot_token: str, chat_id: str, transport: httpx.AsyncBaseTransport | None = None):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.transport = transport

    async def send(self, title: str, body: str, priority: str = "default", url: str | None = None) -> None:  # noqa: ARG002 - Telegram n'a pas de priorité
        text = f"{title}\n\n{body}" + (f"\n{url}" if url else "")
        payload = {"chat_id": self.chat_id, "text": text, "disable_web_page_preview": True}
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT_S, transport=self.transport) as client:
            response = await client.post(f"https://api.telegram.org/bot{self.bot_token}/sendMessage", json=payload)
            response.raise_for_status()


async def send_all(channels: list[Channel], title: str, body: str, priority: str = "default", url: str | None = None) -> list[str]:
    """Envoie sur chaque canal ; renvoie les noms des canaux qui ont reçu le message."""
    delivered = []
    for channel in channels:
        try:
            await channel.send(title, body, priority, url)
            delivered.append(channel.name)
        except Exception as exc:  # canal injoignable, jeton refusé… : on journalise et on continue
            # Jamais str(exc) : le message d'une HTTPStatusError contient l'URL, donc le jeton Telegram
            detail = type(exc).__name__
            if isinstance(exc, httpx.HTTPStatusError):
                detail += f" (HTTP {exc.response.status_code})"
            logger.warning("Notification via %s failed: %s", channel.name, detail)
    return delivered
