import logging
from datetime import datetime, date
from sqlalchemy.orm import Session, joinedload

from src.models.models import Animal

logger = logging.getLogger(__name__)


def _load_animal(db: Session, animal_id: int) -> Animal | None:
    return (
        db.query(Animal)
        .options(
            joinedload(Animal.species),
            joinedload(Animal.breed),
            joinedload(Animal.care_profile),
        )
        .filter(Animal.id == animal_id)
        .first()
    )


def _parse_schedule_time(t_str):
    """Acepta HH:MM o HH:MM:SS (input type=time en móviles a veces manda segundos)."""
    if t_str is None:
        return None
    raw = str(t_str).strip()
    if not raw:
        return None
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(raw, fmt).time()
        except ValueError:
            continue
    return None


def _parse_optional_int(value):
    if value is None or value == "":
        return None
    return int(value)


def _parse_date(value, fallback=None):
    if value is None or value == "":
        return fallback
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()


def _serialize_lab(item) -> dict:
    return {
        "id": item.id,
        "animal_id": item.animal_id,
        "laboratory_id": item.laboratory_id,
        "date": item.date.isoformat() if item.date else None,
        "document_url": item.document_url,
        "laboratory": {"id": item.laboratory.id, "name": item.laboratory.name} if item.laboratory else None,
    }


def _serialize_vaccine(v) -> dict:
    return {
        "id": v.id,
        "vaccine_id": v.vaccine_id,
        "date_administered": v.date_administered.isoformat() if v.date_administered else None,
        "next_due_date": v.next_due_date.isoformat() if v.next_due_date else None,
        "lot_number": v.lot_number,
        "veterinarian_id": v.veterinarian_id,
        "veterinarian_name": v.veterinarian.name if v.veterinarian else None,
        "document_url": v.document_url,
        "vaccine_catalog": {"id": v.vaccine_catalog.id, "name": v.vaccine_catalog.name} if v.vaccine_catalog else None,
    }


def _serialize_deworming(item):
    return {
        "id": item.id,
        "date": item.date.isoformat() if item.date else None,
        "next_due_date": item.next_due_date.isoformat() if item.next_due_date else None,
        "product_id": item.product_id,
        "product": {"id": item.product.id, "name": item.product.name, "type": item.product.type} if item.product else None,
    }