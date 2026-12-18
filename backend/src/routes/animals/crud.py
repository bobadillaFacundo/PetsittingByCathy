from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from src.auth import get_current_user, get_current_admin, ensure_admin_for_inactive
from src.database.session import get_db
from src.dtos.animal_dto import AnimalCreate, AnimalResponse, AnimalUpdate, split_care_profile
from src.models.models import Animal, AnimalCareProfile

from .common import _load_animal

PROFILE_PHOTO_FOLDER = "animal_photos"

detail_router = APIRouter()

_BOOL_CARE = {
    "is_escapist", "has_attachment_issues", "needs_medication", "needs_diapers",
    "needs_isolation", "needs_muzzle", "has_special_diet", "aversive_to_people",
    "aversive_to_dogs", "has_bitten_people", "has_bitten_dogs", "bites_often",
    "lives_with_dogs", "plays_with_dogs", "destroys_things", "likes_water",
    "likes_pool", "intake_dewormed_internal", "intake_dewormed_external",
    "walks_outside_neighborhood",
}


def register_list_routes(router: APIRouter) -> None:
    """Rutas /animals sin sub-router: path '' + prefix vacío falla en FastAPI reciente."""

    @router.post("", response_model=AnimalResponse)
    def create_animal(animal: AnimalCreate, db: Session = Depends(get_db), current_admin=Depends(get_current_admin)):
        animal_data, care_data = split_care_profile(animal.model_dump())
        for key in _BOOL_CARE:
            if care_data.get(key) is None:
                care_data[key] = False
        db_animal = Animal(**animal_data)
        db.add(db_animal)
        db.flush()
        db.add(AnimalCareProfile(animal_id=db_animal.id, **care_data))
        if db_animal.weight_kg:
            from src.services.weight_helpers import record_weight

            record_weight(db, db_animal.id, db_animal.weight_kg, source="ficha")
        db.commit()
        loaded = _load_animal(db, db_animal.id)
        return AnimalResponse.model_validate(loaded)

    @router.get("", response_model=List[AnimalResponse])
    def get_animals(
        skip: int = 0,
        limit: int = 1000,
        is_daycare: Optional[bool] = None,
        include_inactive: bool = False,
        db: Session = Depends(get_db),
        current_user=Depends(get_current_user),
        _admin=Depends(ensure_admin_for_inactive),
    ):
        """Por defecto solo activas. Con include_inactive=true (solo admin) también inactivas."""
        query = db.query(Animal)
        if not include_inactive:
            query = query.filter(Animal.is_active == True)
        if is_daycare is not None:
            query = query.filter(Animal.is_daycare == is_daycare)
        animals = (
            query.options(joinedload(Animal.species), joinedload(Animal.breed), joinedload(Animal.care_profile))
            .order_by(Animal.is_active.desc(), Animal.name.asc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return animals


@detail_router.get("/{animal_id}", response_model=AnimalResponse)
def get_animal(animal_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    animal = (
        db.query(Animal)
        .options(joinedload(Animal.species), joinedload(Animal.breed), joinedload(Animal.care_profile))
        .filter(Animal.id == animal_id)
        .first()
    )
    if not animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")
    return animal


@detail_router.put("/{animal_id}", response_model=AnimalResponse)
def update_animal(
    animal_id: int, animal_update: AnimalUpdate, db: Session = Depends(get_db), current_admin=Depends(get_current_admin)
):
    db_animal = (
        db.query(Animal)
        .options(joinedload(Animal.care_profile))
        .filter(Animal.id == animal_id)
        .first()
    )
    if not db_animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")

    update_data = animal_update.model_dump(exclude_unset=True)
    animal_data, care_data = split_care_profile(update_data)
    new_weight = animal_data.get("weight_kg", ...)
    for key, value in animal_data.items():
        setattr(db_animal, key, value)
    # Si deja Guardería (pasa a Mascotas) o se da de baja, el link deja de valer
    if db_animal.owner_share_token and (not db_animal.is_active or db_animal.is_daycare):
        from src.routes.animals.owner_share import clear_owner_share

        clear_owner_share(db, db_animal)
    if care_data:
        profile = db_animal.care_profile
        if profile is None:
            profile = AnimalCareProfile(animal_id=db_animal.id)
            db.add(profile)
            db.flush()
        for key, value in care_data.items():
            if key in _BOOL_CARE and value is None:
                value = False
            setattr(profile, key, value)
        db.add(profile)
    if new_weight is not ... and new_weight is not None:
        from src.services.weight_helpers import record_weight

        record_weight(db, db_animal.id, new_weight, source="ficha")
    db.commit()
    loaded = _load_animal(db, animal_id)
    return AnimalResponse.model_validate(loaded)


@detail_router.post("/{animal_id}/photo", response_model=AnimalResponse)
async def upload_animal_photo(
    animal_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    """Foto de perfil permanente de la mascota (no es el chat del dueño)."""
    db_animal = db.query(Animal).filter(Animal.id == animal_id).first()
    if not db_animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Archivo vacío")
    if len(content) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="La foto no puede superar 8 MB")
    ctype = (file.content_type or "").lower()
    if ctype and not ctype.startswith("image/"):
        raise HTTPException(status_code=400, detail="Solo se permiten imágenes")

    from src.services.storage_service import delete_by_url, upload_bytes
    from src.services.vision_service import prepare_profile_photo_for_storage

    storage_bytes, storage_name, storage_type = prepare_profile_photo_for_storage(
        content,
        filename=file.filename or "profile.jpg",
    )

    old_url = db_animal.photo_url
    new_url = upload_bytes(
        storage_bytes,
        folder=f"{PROFILE_PHOTO_FOLDER}/{animal_id}",
        original_filename=storage_name,
        content_type=storage_type,
    )
    db_animal.photo_url = new_url
    db.commit()
    if old_url and old_url != new_url:
        try:
            delete_by_url(old_url)
        except Exception as e:
            print(f"animal photo delete old: {e}")
    loaded = _load_animal(db, animal_id)
    return AnimalResponse.model_validate(loaded)


@detail_router.delete("/{animal_id}/photo", response_model=AnimalResponse)
def delete_animal_photo(
    animal_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    db_animal = db.query(Animal).filter(Animal.id == animal_id).first()
    if not db_animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")
    old_url = db_animal.photo_url
    db_animal.photo_url = None
    db.commit()
    if old_url:
        try:
            from src.services.storage_service import delete_by_url

            delete_by_url(old_url)
        except Exception as e:
            print(f"animal photo delete: {e}")
    loaded = _load_animal(db, animal_id)
    return AnimalResponse.model_validate(loaded)


@detail_router.delete("/{animal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_animal(animal_id: int, db: Session = Depends(get_db), current_admin=Depends(get_current_admin)):
    db_animal = db.query(Animal).filter(Animal.id == animal_id).first()
    if not db_animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")

    # Soft delete + revocar portal del dueño (limpia chat/fotos temporales)
    db_animal.is_active = False
    from src.routes.animals.owner_share import clear_owner_share

    clear_owner_share(db, db_animal)
    db.commit()
    return None