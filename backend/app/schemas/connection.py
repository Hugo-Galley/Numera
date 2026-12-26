from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ConnectionsSettings(BaseModel):
    """Connexions automatiques (alpha) : activées ou non."""

    enabled: bool


class ConnectionUpsert(BaseModel):
    provider: Literal["bitcoin_xpub", "coinbase"]
    credentials: dict[str, str] = Field(default_factory=dict)


class ConnectionRead(BaseModel):
    """Jamais le secret : seulement son indice d'affichage."""

    model_config = ConfigDict(from_attributes=True)

    account_id: int
    provider: str
    hint: str
    last_sync_at: datetime | None
    last_error: str | None
