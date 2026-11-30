"""Destinations sortantes choisies par l'utilisateur (serveur ntfy) : refus du réseau interne (SSRF).

Deux contrôles : à l'enregistrement, sur le texte de l'URL (`is_static_destination_allowed` : IP
littérale non publique, `localhost`, noms de service Docker, noms sans point, `.local`…) ; à l'envoi,
sur chaque adresse résolue par DNS (`is_public_ip`, appelé par `integrations/notifications.py`).
`NTFY_ALLOWED_HOSTS` (noms ou IP séparés par des virgules) laisse passer un serveur auto-hébergé
sur le réseau local, choisi en connaissance de cause.
"""
import ipaddress
from urllib.parse import urlsplit

from app.core.config import settings

# Noms des services de la stack Docker (infra/docker-compose*.yml) et de la machine elle-même
INTERNAL_HOSTNAMES = frozenset({"localhost", "backend", "frontend", "mcp-server", "backup", "nginx", "host.docker.internal"})
INTERNAL_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")


def host_of(url: str) -> str:
    return (urlsplit(url.strip()).hostname or "").rstrip(".").lower()


def allowed_hosts() -> set[str]:
    return {host.strip().lower() for host in settings.NTFY_ALLOWED_HOSTS.split(",") if host.strip()}


def is_public_ip(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def is_static_destination_allowed(url: str) -> bool:
    """Vrai si l'URL ne vise pas, d'après son seul texte, une adresse ou un nom interne."""
    host = host_of(url)
    if not host:
        return False
    if host in allowed_hosts():
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return host not in INTERNAL_HOSTNAMES and "." in host and not host.endswith(INTERNAL_SUFFIXES)
    return is_public_ip(host)
