from __future__ import annotations

from datetime import date
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from src.auth import get_current_admin
from src.database.session import get_db
from src.dtos.animal_dto import split_care_profile
from src.models.models import Animal, AnimalCareProfile, Breed, Species, User
from src.routes.animals.common import _load_animal
from src.routes.animals.crud import _BOOL_CARE
from src.services.intake_form_import import (
    BOOL_FIELDS,
    IMPORTABLE_FIELDS,
    current_animal_fields,
    extract_csv_payloads,
    match_breed_id,
    resolve_animal_match,
    parse_google_form_csv,
    preview_changes,
    sanitize_import_fields,
    species_kind_from_name,
)

router = APIRouter(prefix="/intake-import", tags=["Intake import"])


class ApplyItem(BaseModel):
    row_key: str
    animal_id: Optional[int] = None
    create: bool = False
    name: Optional[str] = None
    species_id: Optional[int] = None
    fields: dict[str, Any] = Field(default_factory=dict)


class ApplyBody(BaseModel):
    overwrite: bool = False
    items: List[ApplyItem]


SPECIES_FALLBACK_NAMES = {
    "dog": "Perros",
    "cat": "Gatos",
    "rabbit": "Conejos",
}


def _species_id_for_kind(species_list: list[Species], kind: str) -> Optional[int]:
    for species in species_list:
        if species_kind_from_name(species.name) == kind:
            return species.id
    return None


def _ensure_species_id(db: Session, species_list: list[Species], kind: str) -> Optional[int]:
    found = _species_id_for_kind(species_list, kind)
    if found:
        return found
    name = SPECIES_FALLBACK_NAMES.get(kind)
    if not name:
        return None
    species = Species(name=name)
    db.add(species)
    db.flush()
    species_list.append(species)
    return species.id


def _prepare_row_fields(
    parsed: dict[str, Any],
    species_list: list[Species],
    breeds: list[Breed],
    animal: Optional[Animal] = None,
) -> dict[str, Any]:
    fields = dict(parsed.get("fields") or {})
    species_id = animal.species_id if animal is not None else _species_id_for_kind(
        species_list, parsed.get("species_kind") or "dog"
    )
    breed_id = match_breed_id(parsed.get("breed_raw"), breeds, species_id)
    if breed_id:
        fields["breed_id"] = breed_id
    if animal is None and species_id:
        fields["species_id"] = species_id
    return sanitize_import_fields(fields)


@router.post("/preview")
async def preview_intake_import(
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    if not files:
        raise HTTPException(status_code=400, detail="Subí al menos un CSV o ZIP")

    parsed_rows: list[dict[str, Any]] = []
    sources = []
    try:
        for upload in files:
            content = await upload.read()
            filename = upload.filename or "formulario.csv"
            for inner_name, inner_bytes in extract_csv_payloads(filename, content):
                rows = parse_google_form_csv(inner_name, inner_bytes)
                parsed_rows.extend(rows)
                sources.append({"file": inner_name, "rows": len(rows)})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not parsed_rows:
        raise HTTPException(status_code=400, detail="No encontré filas con nombre en esos archivos")

    animals = (
        db.query(Animal)
        .options(joinedload(Animal.species), joinedload(Animal.breed), joinedload(Animal.care_profile))
        .filter(Animal.is_daycare == False)
        .all()
    )
    species_list = db.query(Species).all()
    breeds = db.query(Breed).all()

    preview = []
    for parsed in parsed_rows:
        animal, matches, match_reason = resolve_animal_match(parsed, animals)
        fields = _prepare_row_fields(parsed, species_list, breeds, animal)
        current = current_animal_fields(animal) if animal is not None else {}
        status = "unmatched"
        if animal is not None:
            status = "matched"
        elif len(matches) > 1:
            status = "ambiguous"
        species_id = (
            animal.species_id
            if animal is not None
            else _species_id_for_kind(species_list, parsed.get("species_kind") or "dog")
        )
        preview.append(
            {
                "row_key": f"{parsed.get('species_kind')}:{parsed.get('display_name')}".lower(),
                "raw_name": parsed.get("raw_name"),
                "display_name": parsed.get("display_name"),
                "form_kind": parsed.get("form_kind"),
                "species_kind": parsed.get("species_kind"),
                "species_id": species_id,
                "breed_raw": parsed.get("breed_raw"),
                "submitted_at": parsed.get("submitted_at"),
                "source_file": parsed.get("source_file"),
                "status": status,
                "animal_id": animal.id if animal is not None else None,
                "animal_name": animal.name if animal is not None else None,
                "match_reason": match_reason,
                "candidates": [
                    {
                        "id": m.id,
                        "name": m.name,
                        "species_name": m.species.name if m.species else None,
                        "is_daycare": m.is_daycare,
                        "is_active": m.is_active,
                        "contact_phone": getattr(m.care_profile, "contact_phone", None) if m.care_profile else None,
                        "contact_email": getattr(m.care_profile, "contact_email", None) if m.care_profile else None,
                        "sex": m.sex,
                    }
                    for m in matches
                ],
                "fields": fields,
                "create": status == "unmatched",
                "changes": preview_changes(current, fields, overwrite=status == "unmatched"),
            }
        )

    preview.sort(key=lambda r: (r["status"] != "matched", r["display_name"] or ""))
    return {
        "sources": sources,
        "total": len(preview),
        "matched": sum(1 for r in preview if r["status"] == "matched"),
        "unmatched": sum(1 for r in preview if r["status"] == "unmatched"),
        "ambiguous": sum(1 for r in preview if r["status"] == "ambiguous"),
        "rows": preview,
    }


ADMIN_COMPLETE_FIELDS = (
    ("sex", "Sexo"),
    ("breed_id", "Raza"),
    ("age_years", "Edad"),
    ("coat_color", "Pelaje"),
    ("weight_kg", "Peso"),
    ("residence", "Residencia"),
    ("housing_type", "Vive en"),
    ("contact_name", "Contacto"),
    ("contact_phone", "Teléfono"),
    ("food_brand", "Alimento"),
    ("intake_vaccines", "Vacunas"),
)


def _missing_admin_fields(animal: Animal) -> list[str]:
    current = current_animal_fields(animal)
    missing = []
    for key, label in ADMIN_COMPLETE_FIELDS:
        value = current.get(key) if key in current else getattr(animal, key, None)
        if value in (None, ""):
            missing.append(label)
    return missing


def _apply_fields(db: Session, animal: Animal, fields: dict[str, Any], overwrite: bool) -> list[str]:
    current = current_animal_fields(animal)
    applied = []
    animal_data, care_data = split_care_profile(fields)
    for key, value in animal_data.items():
        if key not in IMPORTABLE_FIELDS:
            continue
        old = current.get(key)
        if key == "birth_date" and isinstance(value, str):
            value = date.fromisoformat(value)
            old = old
        if key in BOOL_FIELDS:
            if not overwrite and old is True and value is False:
                continue
        elif not overwrite and old not in (None, ""):
            continue
        if old == (value.isoformat() if isinstance(value, date) else value):
            continue
        setattr(animal, key, value)
        applied.append(key)

    if care_data:
        profile = animal.care_profile
        if profile is None:
            profile = AnimalCareProfile(animal_id=animal.id)
            db.add(profile)
            db.flush()
            animal.care_profile = profile
        for key, value in care_data.items():
            if key not in IMPORTABLE_FIELDS:
                continue
            if key in _BOOL_CARE and value is None:
                value = False
            old = current.get(key)
            if key in BOOL_FIELDS:
                if not overwrite and old is True and value is False:
                    continue
            elif not overwrite and old not in (None, ""):
                continue
            if old == value:
                continue
            setattr(profile, key, value)
            applied.append(key)
        db.add(profile)
    return applied


@router.post("/apply")
def apply_intake_import(
    body: ApplyBody,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    if not body.items:
        raise HTTPException(status_code=400, detail="No hay filas para importar")

    species_list = db.query(Species).all()
    results = []
    created_count = 0
    for item in body.items:
        fields = sanitize_import_fields(item.fields)
        created = False
        animal = None
        if item.animal_id:
            animal = _load_animal(db, item.animal_id)
            if not animal:
                results.append({"row_key": item.row_key, "ok": False, "error": "Mascota no encontrada"})
                continue
            target_species = item.species_id or fields.get("species_id")
            if not target_species:
                kind = "cat" if str(item.row_key).startswith("cat:") else "dog"
                if str(item.row_key).startswith("rabbit:"):
                    kind = "rabbit"
                target_species = _ensure_species_id(db, species_list, kind)
            if animal.is_daycare:
                results.append(
                    {
                        "row_key": item.row_key,
                        "ok": False,
                        "error": "La importación no modifica animales de Mascotas",
                    }
                )
                continue
            if target_species and animal.species_id != int(target_species):
                animal.species_id = int(target_species)
                animal.breed_id = None
        elif item.create:
            name = (item.name or "").strip()
            species_id = item.species_id or fields.get("species_id")
            if not species_id:
                kind = "cat" if str(item.row_key).startswith("cat:") else "dog"
                if str(item.row_key).startswith("rabbit:"):
                    kind = "rabbit"
                species_id = _ensure_species_id(db, species_list, kind)
            if not name or not species_id:
                results.append(
                    {"row_key": item.row_key, "ok": False, "error": "Falta nombre o especie para crear"}
                )
                continue
            animal = Animal(
                name=name,
                species_id=int(species_id),
                is_daycare=False,
                is_active=True,
                sex=fields.get("sex"),
                is_castrated=bool(fields.get("is_castrated", False)),
            )
            db.add(animal)
            db.flush()
            db.add(AnimalCareProfile(animal_id=animal.id))
            db.flush()
            animal = _load_animal(db, animal.id)
            created = True
            created_count += 1
        else:
            results.append({"row_key": item.row_key, "ok": False, "error": "Sin mascota de Guardería asignada"})
            continue

        fields.pop("species_id", None)
        applied = _apply_fields(db, animal, fields, overwrite=True if created else body.overwrite)
        animal = _load_animal(db, animal.id)
        results.append(
            {
                "row_key": item.row_key,
                "ok": True,
                "created": created,
                "animal_id": animal.id,
                "animal_name": animal.name,
                "applied": applied,
                "missing": _missing_admin_fields(animal),
            }
        )

    db.commit()
    ok = sum(1 for r in results if r.get("ok"))
    return {
        "ok": ok,
        "failed": len(results) - ok,
        "created": created_count,
        "results": results,
    }
