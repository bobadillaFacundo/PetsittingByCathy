"""Portal temporal para dueños de mascotas en Guardería (estadía: is_daycare=False)."""
from __future__ import annotations

import os
import secrets
from typing import List, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from src.auth import get_current_admin
from src.database.session import get_db
from src.models.models import Animal, OwnerShareMessage, User
from src.timezone_ar import now_ar

router = APIRouter()

# Prefijo dedicado: NO es el storage de ficha/labs. Se limpia al revocar el link.
OWNER_CHAT_FOLDER = "owner_chat"


class OwnerShareNoteUpdate(BaseModel):
    owner_public_note: Optional[str] = None


class OwnerShareInfo(BaseModel):
    animal_id: int
    animal_name: str
    photo_url: Optional[str] = None
    is_active: bool
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    token: Optional[str] = None
    share_path: Optional[str] = None
    owner_public_note: Optional[str] = None
    whatsapp_url: Optional[str] = None
    messages_count: int = 0


class OwnerMessageUpdate(BaseModel):
    body: Optional[str] = None
    is_published: Optional[bool] = None


class OwnerMessageResponse(BaseModel):
    id: int
    animal_id: int
    body: Optional[str] = None
    image_url: Optional[str] = None
    media_type: Optional[str] = None  # image | video
    is_published: bool
    created_at: str
    updated_at: Optional[str] = None

    class Config:
        from_attributes = True


class PublicEstanciaPhoto(BaseModel):
    url: str
    media_type: Optional[str] = None
    uploaded_at: Optional[str] = None


class PublicEstanciaMessage(BaseModel):
    id: int
    body: Optional[str] = None
    image_url: Optional[str] = None
    media_type: Optional[str] = None
    created_at: Optional[str] = None


class PublicEstanciaResponse(BaseModel):
    animal_name: str
    photo_url: Optional[str] = None
    note: Optional[str] = None
    messages: List[PublicEstanciaMessage] = []
    photos: List[PublicEstanciaPhoto] = []


def _frontend_base() -> str:
    return (os.getenv("FRONTEND_PUBLIC_URL") or "https://original-petsitting-by-cathy.vercel.app").rstrip("/")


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


def _require_guarderia_stay(animal: Animal) -> None:
    # UI "Guardería" = estadía interna (is_daycare=False). No aplica a "Mascotas" (servicios).
    if animal.is_daycare:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El portal de dueño solo aplica a mascotas en Guardería (estadía)",
        )


def _guess_media_type(content_type: Optional[str], filename: Optional[str]) -> Optional[str]:
    ctype = (content_type or "").lower()
    name = (filename or "").lower()
    if ctype.startswith("video/") or name.endswith((".mp4", ".webm", ".mov", ".m4v", ".avi", ".mkv")):
        return "video"
    if ctype.startswith("image/") or name.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic")):
        return "image"
    return None


def _msg_to_response(row: OwnerShareMessage) -> OwnerMessageResponse:
    media_type = row.media_type
    if not media_type and row.image_url:
        media_type = _guess_media_type(None, row.image_url) or "image"
    return OwnerMessageResponse(
        id=row.id,
        animal_id=row.animal_id,
        body=row.body,
        image_url=row.image_url,
        media_type=media_type,
        is_published=bool(row.is_published),
        created_at=row.created_at.isoformat() if row.created_at else "",
        updated_at=row.updated_at.isoformat() if row.updated_at else None,
    )


def _to_info(animal: Animal, messages_count: Optional[int] = None) -> OwnerShareInfo:
    token = animal.owner_share_token
    path = _share_path(token) if token else None
    url = _share_url(token) if token else None
    phone = _contact_phone(animal)
    if messages_count is None:
        messages_count = len(animal.owner_messages or []) if hasattr(animal, "owner_messages") else 0
    return OwnerShareInfo(
        animal_id=animal.id,
        animal_name=animal.name,
        photo_url=animal.photo_url,
        is_active=bool(animal.is_active),
        contact_name=_contact_name(animal),
        contact_phone=phone,
        token=token,
        share_path=path,
        owner_public_note=animal.owner_public_note,
        whatsapp_url=_whatsapp_url(phone, animal.name, url) if url else None,
        messages_count=int(messages_count or 0),
    )


def _delete_message_image(url: Optional[str]) -> None:
    if not url:
        return
    try:
        from src.services.storage_service import delete_by_url

        delete_by_url(url)
    except Exception as e:
        print(f"owner_chat delete image: {e}")


def _purge_owner_messages(db: Session, animal_id: int) -> None:
    """Borra mensajes del portal y sus fotos temporales (no toca ficha/labs)."""
    rows = (
        db.query(OwnerShareMessage)
        .filter(OwnerShareMessage.animal_id == animal_id)
        .all()
    )
    for row in rows:
        _delete_message_image(row.image_url)
        db.delete(row)


def clear_owner_share(db: Session, animal: Animal) -> None:
    """Revoca el link y limpia chat/fotos efímeras (egreso / baja / deja de ser guardería)."""
    _purge_owner_messages(db, animal.id)
    animal.owner_share_token = None
    animal.owner_public_note = None


def _load_daycare(db: Session, animal_id: int) -> Animal:
    animal = (
        db.query(Animal)
        .options(joinedload(Animal.care_profile))
        .filter(Animal.id == animal_id)
        .first()
    )
    if not animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")
    _require_guarderia_stay(animal)
    return animal


@router.get("/owner-shares", response_model=List[OwnerShareInfo])
def list_owner_shares(db: Session = Depends(get_db), current_admin: User = Depends(get_current_admin)):
    """Links vigentes: Guardería (estadía) activa con token."""
    rows = (
        db.query(Animal)
        .options(joinedload(Animal.care_profile), joinedload(Animal.owner_messages))
        .filter(
            Animal.is_daycare == False,  # noqa: E712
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
    # Nuevo link: limpia chat anterior para no dejar fotos huérfanas
    if animal.owner_share_token:
        _purge_owner_messages(db, animal.id)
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
    clear_owner_share(db, animal)
    db.commit()
    return None


@router.get("/{animal_id}/owner-share/messages", response_model=List[OwnerMessageResponse])
def list_owner_messages(
    animal_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    _load_daycare(db, animal_id)
    rows = (
        db.query(OwnerShareMessage)
        .filter(OwnerShareMessage.animal_id == animal_id)
        .order_by(OwnerShareMessage.created_at.desc())
        .limit(100)
        .all()
    )
    return [_msg_to_response(r) for r in rows]


@router.post(
    "/{animal_id}/owner-share/messages",
    response_model=OwnerMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_owner_message(
    animal_id: int,
    body: Optional[str] = Form(None),
    is_published: bool = Form(True),
    media: Optional[UploadFile] = File(None),
    image: Optional[UploadFile] = File(None),  # alias legacy
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    """Texto y/o foto/video temporal del chat (owner_chat/, se borra al egreso)."""
    animal = _load_daycare(db, animal_id)
    if not animal.owner_share_token:
        raise HTTPException(status_code=400, detail="Generá el link del dueño antes de publicar mensajes")

    text = (body or "").strip() or None
    image_url: Optional[str] = None
    media_type: Optional[str] = None
    upload = media if (media and media.filename) else image

    if upload and upload.filename:
        content = await upload.read()
        media_type = _guess_media_type(upload.content_type, upload.filename)
        if media_type not in ("image", "video"):
            raise HTTPException(status_code=400, detail="Solo se permiten fotos o videos")
        max_bytes = 25 * 1024 * 1024 if media_type == "video" else 8 * 1024 * 1024
        if len(content) > max_bytes:
            limit_label = "25 MB" if media_type == "video" else "8 MB"
            raise HTTPException(status_code=400, detail=f"El archivo no puede superar {limit_label}")
        from src.services.storage_service import upload_bytes

        storage_bytes = content
        storage_name = upload.filename
        storage_type = upload.content_type or (
            "video/mp4" if media_type == "video" else "image/jpeg"
        )
        if media_type == "image":
            from src.services.vision_service import prepare_profile_photo_for_storage

            # Misma compresión liviana que foto de perfil (menos Storage)
            storage_bytes, storage_name, storage_type = prepare_profile_photo_for_storage(
                content,
                filename=upload.filename or "chat.jpg",
                max_side=960,
                start_quality=70,
                max_bytes=320_000,
            )

        image_url = upload_bytes(
            storage_bytes,
            folder=f"{OWNER_CHAT_FOLDER}/{animal_id}",
            original_filename=storage_name,
            content_type=storage_type,
        )

    if not text and not image_url:
        raise HTTPException(status_code=400, detail="Escribí un mensaje o adjuntá una foto/video")

    row = OwnerShareMessage(
        animal_id=animal_id,
        body=text,
        image_url=image_url,
        media_type=media_type,
        is_published=bool(is_published),
        created_by=current_admin.id,
        created_at=now_ar(),
        updated_at=now_ar(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _msg_to_response(row)


@router.put("/{animal_id}/owner-share/messages/{message_id}", response_model=OwnerMessageResponse)
def update_owner_message(
    animal_id: int,
    message_id: int,
    data: OwnerMessageUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    _load_daycare(db, animal_id)
    row = (
        db.query(OwnerShareMessage)
        .filter(OwnerShareMessage.id == message_id, OwnerShareMessage.animal_id == animal_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Mensaje no encontrado")
    payload = data.model_dump(exclude_unset=True)
    if "body" in payload:
        body = (payload["body"] or "").strip() or None
        if not body and not row.image_url:
            raise HTTPException(status_code=400, detail="El mensaje no puede quedar vacío sin foto")
        row.body = body
    if "is_published" in payload and payload["is_published"] is not None:
        row.is_published = bool(payload["is_published"])
    row.updated_at = now_ar()
    db.commit()
    db.refresh(row)
    return _msg_to_response(row)


@router.delete("/{animal_id}/owner-share/messages/{message_id}")
def delete_owner_message(
    animal_id: int,
    message_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    _load_daycare(db, animal_id)
    row = (
        db.query(OwnerShareMessage)
        .filter(OwnerShareMessage.id == message_id, OwnerShareMessage.animal_id == animal_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Mensaje no encontrado")
    _delete_message_image(row.image_url)
    db.delete(row)
    db.commit()
    # JSON (no 204): el front exige application/json en authFetch
    return {"ok": True, "deleted_id": message_id}
