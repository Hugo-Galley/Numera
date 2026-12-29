"""Sources officielles des chiffres fiscaux : fiches XML de Service-Public et API publique d'OpenFisca.

Lecture seule, sans clé ni identifiant : aucune donnée de l'utilisateur ne part. Une page en échec est omise.
"""
from datetime import timedelta
from typing import Any

import httpx

from app.core.circuit_breaker import CircuitBreaker
from app.core.logging import get_logger

logger = get_logger(__name__)

SERVICE_PUBLIC = "https://lecomarquage.service-public.gouv.fr/vdd/3.4/part/xml"
OPENFISCA = "https://api.fr.openfisca.org/latest/parameter"
TIMEOUT = 15.0
TRANSPORT: httpx.AsyncBaseTransport | None = None  # remplacé en test

_breakers = {base: CircuitBreaker(threshold=3, cooldown=timedelta(minutes=10)) for base in (SERVICE_PUBLIC, OPENFISCA)}


async def _get(client: httpx.AsyncClient, base: str, path: str) -> httpx.Response | None:
    breaker = _breakers[base]
    if not breaker.allow():
        return None
    try:
        response = await client.get(f"{base}/{path}")
        response.raise_for_status()
    except httpx.HTTPError as exc:
        breaker.failure()
        logger.warning(f"Tax source unavailable ({path}): {exc}")
        return None
    breaker.success()
    return response


async def fetch_sheets(sheets: list[str]) -> dict[str, str]:
    """Texte balisé de chaque fiche Service-Public joignable."""
    pages: dict[str, str] = {}
    async with httpx.AsyncClient(timeout=TIMEOUT, transport=TRANSPORT) as client:
        for sheet in sheets:
            response = await _get(client, SERVICE_PUBLIC, f"{sheet}.xml")
            if response is not None:
                pages[sheet] = response.content.decode("utf-8", errors="replace")
    return pages


async def fetch_parameters(parameters: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Valeurs datées de chaque paramètre OpenFisca joignable (nom court -> {date d'effet: valeur})."""
    found: dict[str, dict[str, Any]] = {}
    async with httpx.AsyncClient(timeout=TIMEOUT, transport=TRANSPORT) as client:
        for name, parameter in parameters.items():
            response = await _get(client, OPENFISCA, parameter.replace(".", "/"))
            if response is None:
                continue
            try:
                values = response.json().get("values")
            except (ValueError, AttributeError) as exc:
                logger.warning(f"Unreadable OpenFisca parameter {parameter}: {exc}")
                continue
            if isinstance(values, dict):
                found[name] = values
    return found
