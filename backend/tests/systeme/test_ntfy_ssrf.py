"""Serveur ntfy : refus des destinations internes (SSRF), à la validation et au moment de l'envoi."""
import asyncio

import httpx
import pytest

from app.core.config import settings
from app.integrations import notifications as channels


@pytest.mark.parametrize("server", [
    "http://localhost:8080", "http://127.0.0.1", "http://10.0.0.5", "http://192.168.1.20:80",
    "http://169.254.169.254/latest/meta-data", "http://backend:8001", "http://mcp-server:8100",
    "http://[::1]/", "http://0.0.0.0", "http://printer.local", "http://[::ffff:127.0.0.1]",
])
def test_internal_ntfy_server_is_refused_at_validation(client, server):
    response = client.put("/notifications/settings", json={"ntfy_server": server, "current_password": "admin"})
    assert response.status_code == 422


def test_public_ntfy_server_is_accepted(client):
    response = client.put(
        "/notifications/settings", json={"ntfy_server": "https://ntfy.example.org", "current_password": "admin"}
    )
    assert response.status_code == 200


def test_allowed_hosts_let_a_self_hosted_server_through(client, monkeypatch):
    monkeypatch.setattr(settings, "NTFY_ALLOWED_HOSTS", "ntfy.lan, 192.168.1.20")
    response = client.put(
        "/notifications/settings", json={"ntfy_server": "http://192.168.1.20", "current_password": "admin"}
    )
    assert response.status_code == 200


def test_send_refuses_a_name_that_resolves_to_a_private_address(monkeypatch):
    """Un nom public qui pointe vers le réseau interne (DNS) est refusé avant toute requête."""
    calls = []
    monkeypatch.setattr(channels, "resolve_host", lambda host: _resolved(["10.1.2.3"]))
    channel = channels.NtfyChannel(
        "https://ntfy.example.org", "t", None,
        transport=httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(200)),
    )
    with pytest.raises(channels.UnsafeDestinationError):
        asyncio.run(channel.send("a", "b"))
    assert calls == []


def test_send_allows_a_public_resolution(monkeypatch):
    calls = []
    monkeypatch.setattr(channels, "resolve_host", lambda host: _resolved(["93.184.216.34"]))
    channel = channels.NtfyChannel(
        "https://ntfy.example.org", "t", None,
        transport=httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(200)),
    )
    asyncio.run(channel.send("a", "b"))
    assert len(calls) == 1


async def _resolved(addresses: list[str]) -> list[str]:
    return addresses
