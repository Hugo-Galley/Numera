from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.controllers.deps import get_db
from app.core.config import settings
from app.core.i18n import tr
from app.core.sync_bridge import run_async
from app.schemas.imports import ImportLogRead, ImportPreview, ImportProfileRead, ImportResult
from app.services.budget import imports as service
from app.services.budget.import_profiles import list_profiles
from app.services.systeme.demo import DEMO_MAX_UPLOAD_BYTES

if TYPE_CHECKING:
    from app.models.import_log import ImportLog

router = APIRouter(prefix="/import", tags=["import"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


async def _read_upload(file: UploadFile) -> bytes:
    """Lit le fichier par blocs et refuse (413) au-delà de MAX_UPLOAD_BYTES, sans tout charger en mémoire."""
    limit = DEMO_MAX_UPLOAD_BYTES if settings.DEMO_MODE else MAX_UPLOAD_BYTES
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(1024 * 1024):
        total += len(chunk)
        if total > limit:
            raise HTTPException(status_code=413, detail=tr("errors.file_too_large_kb", kb=limit // 1024) if settings.DEMO_MODE
                                else tr("errors.file_too_large_mb", mb=limit // (1024 * 1024)))
        chunks.append(chunk)
    return b"".join(chunks)


@router.get("/logs", response_model=list[ImportLogRead])
def get_import_logs(limit: int = 10, db: Session = Depends(get_db)) -> "list[ImportLog]":
    return service.get_import_logs(db, limit)


@router.get("/profiles", response_model=list[ImportProfileRead])
def get_import_profiles() -> list[dict[str, Any]]:
    return [{"id": p.id, "name": p.name, "verified": p.verified} for p in list_profiles()]


@router.post("/preview", response_model=ImportPreview)
def preview_import(
    file: UploadFile = File(...),
    sample_size: int = Form(default=20, ge=1, le=200),
    account_id: int | None = Form(default=None),
    profile: str = Form(default="auto"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return run_async(service.preview_import(
        db, lambda: _read_upload(file), file.filename, sample_size, account_id, profile,
    ))


@router.post("/commit", response_model=ImportResult)
def commit_import(
    account_id: int = Form(...),
    file: UploadFile = File(...),
    create_missing_categories: bool = Form(default=True),
    category_mapping: str | None = Form(default=None),
    profile: str = Form(default="auto"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return run_async(service.commit_import(
        db, account_id, lambda: _read_upload(file), file.filename, create_missing_categories, category_mapping, profile,
    ))
