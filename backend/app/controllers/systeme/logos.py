from typing import Annotated, Any

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, StringConstraints

from app.core.sync_bridge import run_async
from app.services.systeme import logos as service

router = APIRouter(prefix="/logos", tags=["logos"])
public_router = APIRouter(prefix="/logos", tags=["logos"])

MAX_SECURITIES = 20
ShortText = Annotated[str, StringConstraints(max_length=200)]
SecurityField = Annotated[list[ShortText], Query(max_length=MAX_SECURITIES)]


class LogoSuggestion(BaseModel):
    ref: str
    title: str
    hex: str


class DomainIn(BaseModel):
    domain: str


class LogoRef(BaseModel):
    ref: str


class SecurityLogos(BaseModel):
    refs: list[str | None]


@router.get("/search", response_model=list[LogoSuggestion])
def search_logos(q: str = Query("", max_length=60), limit: int = Query(8, ge=1, le=20)) -> list[dict[str, Any]]:
    return service.search_logos(q, limit)


@router.post("/from-domain", response_model=LogoRef)
def logo_from_domain(body: DomainIn) -> dict[str, Any]:
    return run_async(service.logo_from_domain(body.domain))


@router.get("/securities", response_model=SecurityLogos)
def security_logos(ticker: SecurityField, name: SecurityField, isin: SecurityField) -> dict[str, Any]:
    """Logos de titres : trois listes parallèles (chaîne vide si inconnu), cherchés une fois puis lus sur disque."""
    return run_async(service.security_logos(ticker, name, isin))


@public_router.get(
    "/img/{ref}",
    responses={200: {"content": {
        "image/svg+xml": {"schema": {"type": "string", "format": "binary"}},
        "image/png": {"schema": {"type": "string", "format": "binary"}},
        "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
        "image/webp": {"schema": {"type": "string", "format": "binary"}},
    }, "description": "Image du logo"}},
)
def get_logo_image(ref: str) -> Response:
    content, media_type = service.get_logo_image(ref)
    headers = {"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"}
    return Response(content, media_type=media_type, headers=headers)
