"""Portal temporal para dueños de mascotas de guardería (is_daycare=True)."""
from __future__ import annotations

import os
import secrets
from typing import List, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from src.auth import get_current_admin
from src.database.session import get_db
from src.models.models import Animal, User

router = APIRouter()


class OwnerShareNoteUpdate(BaseModel):
    owner_public_note: Optional[str] = None


class OwnerShareInfo(BaseModel):
    animal_id: int
    animal_name: str
    is_active: bool
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    token: Optional[str] = None
    share_path: Optional[str] = None
    owner_public_note: Optional[str] = None
    whatsapp_url: Optional[str] = None


class PublicEstanciaPhoto(BaseModel):
    url: str
    uploaded_at: Optional[str] = None


class PublicEstanciaResponse(BaseModel):
    animal_name: str
    photo_url: Optional[str] = None
    note: Optional[str] = None
    photos: List[PublicEstanciaPhoto] = []


def _frontend_base() -> str:
    return (os.getenv("FRONTEND_PUBLIC_URL") or "https://petsitting-by-cathy.vercel.app").rstrip("/")


def _digits_phone(raw: Optional[str]) -> str:
    return "".join(ch for ch in (raw or "") if ch.isdigit())


def _normalize_ar_whatsapp(phone: str) -> str:
    """Devuelve número con código país para wa.me (Argentina por defecto)."""
    digits = _digits_phone(phone)
    if not digits:
        return ""
    if digits.startswith("54"):
        return digits
    if digits.startswith("0"):
        digits = digits.lstrip("0")
    # Celulares AR suelen ser 10 dígitos (ej. 11xxxxxxxx)
    if len(digits) == 10:
        return "54" + digits
    if len(digits) == 8:
        return "54911" + digits  # fallback CABA raro
    return "54" + digits


def _whatsapp_message(animal_name: str, share_url: str) -> str:
    return (
        f"¡Hola! 🐾\n\n"
        f"Te compartimos el seguimiento de *{animal_name}* mientras está en la guardería.\n\n"
        f"Podés ver novedades y fotos acá:\n{share_url}\n\n"
        f"Con cariño,\nPetsitting by Cathy"
    )


def _whatsapp_url(phone: Optional[str], animal_name: str, share_url: str) -> Optional[str]:
    wa = _normalize_ar_whatsapp(phone or "")
    if not wa:
        return None
    msg = quote(_whatsapp_message(animal_name, share_url))
    return f"https://wa.me/{wa}?text={msg}"


def _share_path(token: str) -> str:
    return f"/estancia/{token}"


def _share_url(token: str) -> str:
    return f"{_frontend_base()}{_share_path(token)}"


def _contact_phone(animal: Animal) -> Optional[str]:
    profile = animal.care_profile
    return (profile.contact_phone if profile else None) or None


def _contact_name(animal: Animal) -> Optional[str]:
    profile = animal.care_profile
    return (profile.contact_name if profile else None) or None


def _require_daycare(animal: Animal) -> None:
    if not animal.is_daycare:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El portal de dueño solo aplica a mascotas de guardería",
        )


def _to_info(animal: Animal) -> OwnerShareInfo:
    token = animal.owner_share_token
    path = _share_path(token) if token else None
    url = _share_url(token) if token else None
    phone = _contact_phone(animal)
    return OwnerShareInfo(
        animal_id=animal.id,
        animal_name=animal.name,
        is_active=bool(animal.is_active),
        contact_name=_contact_name(animal),
        contact_phone=phone,
        token=token,
        share_path=path,
        owner_public_note=animal.owner_public_note,
        whatsapp_url=_whatsapp_url(phone, animal.name, url) if url else None,
    )


def clear_owner_share(animal: Animal) -> None:
    """Revoca el link (egreso / baja / deja de ser guardería)."""
    animal.owner_share_token = None


def _load_daycare(db: Session, animal_id: int) -> Animal:
    animal = (
        db.query(Animal)
        .options(joinedload(Animal.care_profile))
        .filter(Animal.id == animal_id)
        .first()
    )
    if not animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")
    _require_daycare(animal)
    return animal


@router.get("/owner-shares", response_model=List[OwnerShareInfo])
def list_owner_shares(db: Session = Depends(get_db), current_admin: User = Depends(get_current_admin)):
    """Links vigentes: guardería activa con token."""
    rows = (
        db.query(Animal)
        .options(joinedload(Animal.care_profile))
        .filter(
            Animal.is_daycare == True,  # noqa: E712
            Animal.is_active == True,  # noqa: E712
            Animal.owner_share_token.isnot(None),
        )
        .order_by(Animal.name.asc())
        .all()
    )
    return [_to_info(a) for a in rows]


@router.get("/{animal_id}/owner-share", response_model=OwnerShareInfo)
def get_owner_share(
    animal_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    return _to_info(_load_daycare(db, animal_id))


@router.post("/{animal_id}/owner-share", response_model=OwnerShareInfo)
def create_or_refresh_owner_share(
    animal_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    animal = _load_daycare(db, animal_id)
    if not animal.is_active:
        raise HTTPException(status_code=400, detail="La mascota está dada de baja")
    phone = _contact_phone(animal)
    if not _digits_phone(phone):
        raise HTTPException(
            status_code=400,
            detail="Cargá el teléfono del dueño en la ficha antes de generar el link",
        )
    animal.owner_share_token = secrets.token_urlsafe(32)
    db.commit()
    db.refresh(animal)
    animal = _load_daycare(db, animal_id)
    return _to_info(animal)


@router.patch("/{animal_id}/owner-share", response_model=OwnerShareInfo)
def update_owner_share_note(
    animal_id: int,
    data: OwnerShareNoteUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    animal = _load_daycare(db, animal_id)
    if data.owner_public_note is not None:
        note = data.owner_public_note.strip()
        animal.owner_public_note = note or None
    db.commit()
    animal = _load_daycare(db, animal_id)
    return _to_info(animal)


@router.delete("/{animal_id}/owner-share", status_code=status.HTTP_204_NO_CONTENT)
def revoke_owner_share(
    animal_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    animal = _load_daycare(db, animal_id)
    clear_owner_share(animal)
    db.commit()
    return None
