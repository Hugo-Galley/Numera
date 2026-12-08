"""Réponses de `/import/{logs,preview,commit}`."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ImportLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_file: str
    imported_count: int
    skipped_count: int
    error_count: int
    summary_json: str | None
    created_at: datetime


class ImportPreviewRow(BaseModel):
    """Ligne du CSV telle qu'elle a été lue : les colonnes gardent le nom (capitalisé) de leur en-tête."""

    line: int
    Date: str | None
    Type: str | None
    Commercant: str | None
    Categorie: str | None
    Montant: str | None
    error: str | None
    duplicate: bool  # déjà présente dans le compte choisi : ne sera pas réimportée


class ImportProfileRead(BaseModel):
    id: str
    name: str
    verified: bool  # format confronté à un export réel (sinon décrit d'après des sources tierces)


class ImportPreviewProfile(ImportProfileRead):
    detected: bool  # reconnu automatiquement (False : choisi à la main)


class ImportPreview(BaseModel):
    filename: str | None
    total_rows: int
    invalid_rows: int
    profile: ImportPreviewProfile | None
    ignored_rows: int  # écartées par le profil (opérations annulées ou en attente)
    duplicate_rows: int
    new_rows: int
    first_date: str | None
    last_date: str | None
    total_in: float  # entrées et sorties des seules lignes nouvelles (doublons exclus)
    total_out: float
    warnings: list[str]
    delimiter: str
    raw_headers: list[str]
    preview: list[ImportPreviewRow]
    unknown_categories: list[str]


class ImportErrorDetail(BaseModel):
    line: int
    reason: str


class ImportResult(BaseModel):
    imported: int
    skipped: int
    errors: int
    created_categories: int
    error_samples: list[str]
    error_details: list[ImportErrorDetail]
