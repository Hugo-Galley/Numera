import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.i18n import tr
from app.core.mcp_tokens import is_mcp_token
from app.db.session import get_db as get_db  # noqa: PLC0414 - ré-export explicite (mypy no_implicit_reexport) : les controllers l'importent d'ici
from app.db.system_settings import get_setting
from app.schemas.agent_edits import AgentIdentity
from app.services.comptes import alpha_connections
from app.services.systeme.mcp_access import authenticate_mcp_token

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl="/auth/token"
)
optional_oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/token", auto_error=False)

# `get_db` vient de `db.session` (non copié) : une seule dépendance, donc une session par requête.

MCP_ALLOWED_METHODS = {"GET", "HEAD"}
# Préfixes refusés aux tokens MCP même en lecture : un export CSV complet n'a rien à faire dans le
# contexte d'un agent (et l'interface est seule à s'en servir).
MCP_FORBIDDEN_PREFIXES = ("/export/",)
# Seules écritures ouvertes à un token MCP, et seulement s'il a été créé avec le droit de modifier
MCP_WRITE_PREFIX = "/agent-edits/"


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    token: str = Depends(reusable_oauth2)
) -> str:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    current_admin: str = get_setting(db, "admin_username", settings.ADMIN_USERNAME)
    # Token MCP généré depuis l'interface (agents IA) : lecture, plus /agent-edits si le token le permet, hors /admin
    if is_mcp_token(token):
        record = authenticate_mcp_token(db, token)
        if record is None:
            raise credentials_exception
        path = request.url.path
        if request.method not in MCP_ALLOWED_METHODS and not (record.can_write and path.startswith(MCP_WRITE_PREFIX)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=tr("auth.mcp_read_only"),
            )
        if path.startswith(MCP_FORBIDDEN_PREFIXES):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=tr("auth.web_only"))
        return current_admin

    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"require": ["exp", "sub"]},  # un jeton sans expiration ne serait jamais périmé
        )
        token_data = payload.get("sub")
        if token_data is None:
            raise credentials_exception
        # Un changement de mot de passe invalide les sessions ouvertes avant lui
        valid_after = int(get_setting(db, "auth_valid_after", "0") or 0)
        if int(payload.get("auth_time") or 0) < valid_after:
            raise credentials_exception
    except (jwt.PyJWTError, ValidationError):
        raise credentials_exception from None

    # In single user mode, we check if it's the current admin username
    if token_data != current_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User not authorized",
        )

    return current_admin


def require_interactive_session(token: str | None = Depends(optional_oauth2)) -> None:
    """Refuse les tokens MCP : réservé à l'interface (profil, reset, gestion des tokens).

    L'authentification elle-même reste faite par `get_current_user` au niveau du router.
    """
    if is_mcp_token(token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=tr("auth.web_only"),
        )


def require_alpha_connections(db: Session = Depends(get_db)) -> None:
    """Routes qui connectent ou synchronisent (banque, Bitcoin, Coinbase) : refusées tant que l'alpha est désactivée."""
    alpha_connections.require_enabled(db)


def get_writing_agent(db: Session = Depends(get_db), token: str | None = Depends(optional_oauth2)) -> AgentIdentity:
    """Agent à l'origine d'une modification : token MCP avec droit d'écriture, jamais une session de l'interface."""
    record = authenticate_mcp_token(db, token) if token else None
    if record is None or not record.can_write:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=tr("auth.agent_only"))
    return AgentIdentity(token_id=record.id, name=record.name)
