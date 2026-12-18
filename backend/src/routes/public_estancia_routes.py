"""Página pública del portal de dueño (sin autenticación)."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from src.database.session import get_db
from src.models.models import Animal
from src.routes.animals.owner_share import (
    PublicEstanciaMessage,
    PublicEstanciaPhoto,
    PublicEstanciaResponse,
)

router = APIRouter(prefix="/public", tags=["Public"])


@router.get("/estancia/{token}", response_model=PublicEstanciaResponse)
def get_public_estancia(token: str, db: Session = Depends(get_db)):
    token = (token or "").strip()
    if len(token) < 16:
        raise HTTPException(status_code=404, detail="Link no disponible")

    animal = (
        db.query(Animal)
        .options(joinedload(Animal.owner_messages))
        .filter(Animal.owner_share_token == token)
        .first()
    )
    # Portal solo para estadía (UI Guardería = is_daycare False)
    if not animal or animal.is_daycare or not animal.is_active:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Esta estadía ya no está disponible",
        )

    published = sorted(
        [m for m in (animal.owner_messages or []) if m.is_published],
        key=lambda m: m.created_at or m.id,
        reverse=True,
    )

    messages: List[PublicEstanciaMessage] = []
    photos: List[PublicEstanciaPhoto] = []
    for msg in published:
        media_type = msg.media_type
        if not media_type and msg.image_url:
            url_l = (msg.image_url or "").lower()
            media_type = (
                "video"
                if any(url_l.endswith(ext) for ext in (".mp4", ".webm", ".mov", ".m4v"))
                else "image"
            )
        messages.append(
            PublicEstanciaMessage(
                id=msg.id,
                body=msg.body,
                image_url=msg.image_url,
                media_type=media_type,
                created_at=msg.created_at.isoformat() if msg.created_at else None,
            )
        )
        if msg.image_url and media_type == "image" and len(photos) < 24:
            photos.append(
                PublicEstanciaPhoto(
                    url=msg.image_url,
                    media_type=media_type,
                    uploaded_at=msg.created_at.isoformat() if msg.created_at else None,
                )
            )

    return PublicEstanciaResponse(
        animal_name=animal.name,
        photo_url=animal.photo_url,
        note=animal.owner_public_note,
        messages=messages,
        photos=photos,
    )
