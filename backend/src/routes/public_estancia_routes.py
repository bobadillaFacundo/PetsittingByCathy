"""Página pública del portal de dueño (sin autenticación)."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from src.database.session import get_db
from src.models.models import Animal, Attachment
from src.routes.animals.owner_share import PublicEstanciaPhoto, PublicEstanciaResponse

router = APIRouter(prefix="/public", tags=["Public"])


@router.get("/estancia/{token}", response_model=PublicEstanciaResponse)
def get_public_estancia(token: str, db: Session = Depends(get_db)):
    token = (token or "").strip()
    if len(token) < 16:
        raise HTTPException(status_code=404, detail="Link no disponible")

    animal = (
        db.query(Animal)
        .options(joinedload(Animal.attachments))
        .filter(Animal.owner_share_token == token)
        .first()
    )
    if not animal or not animal.is_daycare or not animal.is_active:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Esta estadía ya no está disponible",
        )

    photos: List[PublicEstanciaPhoto] = []
    for att in sorted(
        animal.attachments or [],
        key=lambda a: a.uploaded_at or a.id,
        reverse=True,
    ):
        ft = (att.file_type or "").lower()
        url = att.file_url or ""
        if ft.startswith("image") or any(url.lower().endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif")):
            photos.append(
                PublicEstanciaPhoto(
                    url=url,
                    uploaded_at=att.uploaded_at.isoformat() if att.uploaded_at else None,
                )
            )
        if len(photos) >= 24:
            break

    return PublicEstanciaResponse(
        animal_name=animal.name,
        photo_url=animal.photo_url,
        note=animal.owner_public_note,
        photos=photos,
    )
