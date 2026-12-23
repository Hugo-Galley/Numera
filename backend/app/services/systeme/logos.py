"""Logos de comptes et de titres : recherche d'icônes Simple Icons, favicon d'un domaine, lecture d'une image."""
import asyncio
from typing import Any

from app.core.errors import BusinessRuleError, ExternalServiceError, NotFoundError
from app.core.i18n import tr
from app.domain.company_logos import logo_candidates
from app.integrations import company_logos, logos


def search_logos(q: str, limit: int) -> list[dict[str, Any]]:
    return logos.search_icons(q, limit)


async def logo_from_domain(domain: str) -> dict[str, Any]:
    try:
        normalized = logos.normalize_domain(domain)
    except ValueError:
        raise BusinessRuleError(tr("errors.invalid_domain")) from None
    try:
        return {"ref": await logos.fetch_favicon_ref(normalized)}
    except logos.LogoError as exc:
        if exc.reason == logos.LogoError.UNREACHABLE:
            raise ExternalServiceError(tr("errors.logo_unreachable")) from exc
        raise NotFoundError(tr("errors.logo_not_found")) from exc


async def security_logos(tickers: list[str], names: list[str], isins: list[str]) -> dict[str, list[str | None]]:
    """Référence du logo de chaque titre (None s'il n'en a pas), dans l'ordre reçu."""
    if not len(tickers) == len(names) == len(isins):
        raise BusinessRuleError(tr("errors.logo_lists_mismatch"))
    async with company_logos.create_client() as client:
        fetcher = company_logos.LogoFetcher(client)
        refs = await asyncio.gather(*(
            fetcher.first_ref(logo_candidates(*security)) for security in zip(tickers, names, isins, strict=True)))
    return {"refs": list(refs)}


def get_logo_image(ref: str) -> tuple[bytes | str, str]:
    """(contenu, type MIME) d'un logo : icône Simple Icons (SVG) ou favicon téléchargé (PNG), logo de titre en cache."""
    m = logos.SI_REF_RE.match(ref)
    if m:
        svg = logos.simple_icon_svg(m.group(1))
        if svg:
            return svg, "image/svg+xml"
    path = logos.favicon_path(ref)
    if path and path.is_file():
        return path.read_bytes(), "image/png"
    company = company_logos.read_image(ref)
    if company:
        return company
    raise NotFoundError(tr("errors.logo_not_found"))
