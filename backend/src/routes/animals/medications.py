from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from src.auth import get_current_user, get_current_admin
from src.database.session import get_db
from src.dtos.animal_dto import AnimalMedicationCreate, AnimalMedicationUpdate, AnimalMedicationResponse
from src.models.models import Animal, AnimalMedication, MedicationCatalog, AnimalMedicationSchedule
from src.timezone_ar import today_ar

from .common import _parse_schedule_time

router = APIRouter()


@router.get("/{animal_id}/medications", response_model=List[AnimalMedicationResponse])
def get_animal_medications(animal_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    medications = (
        db.query(AnimalMedication)
        .options(joinedload(AnimalMedication.schedules), joinedload(AnimalMedication.medication))
        .filter(AnimalMedication.animal_id == animal_id)
        .all()
    )
    result = []
    for m in medications:
        schedules = sorted(
            [s.scheduled_time.strftime("%H:%M") for s in (m.schedules or [])],
        )
        result.append({
            "id": m.id,
            "medication_id": m.medication_id,
            "medication_name": m.medication.name if m.medication else "",
            "dosage": m.dosage,
            "frequency": m.frequency,
            "is_current": m.is_current,
            "amount_per_day": m.amount_per_day,
            "duration_days": m.duration_days,
            "is_forever": m.is_forever,
            "start_date": m.start_date.isoformat() if m.start_date else None,
            "schedules": schedules,
        })
    return result


@router.post("/{animal_id}/medications", response_model=AnimalMedicationResponse)
def add_animal_medication(
    animal_id: int, med_in: AnimalMedicationCreate, db: Session = Depends(get_db), current_admin=Depends(get_current_admin)
):
    if not db.query(Animal).filter(Animal.id == animal_id).first():
        raise HTTPException(status_code=404, detail="Animal no encontrado")
    catalog = db.query(MedicationCatalog).filter(MedicationCatalog.name.ilike(med_in.medication_name)).first()
    if not catalog:
        catalog = MedicationCatalog(name=med_in.medication_name)
        db.add(catalog)
        db.commit()
        db.refresh(catalog)

    start = med_in.start_date or today_ar()
    db_med = AnimalMedication(
        animal_id=animal_id,
        medication_id=catalog.id,
        dosage=med_in.dosage,
        frequency=med_in.frequency,
        is_current=med_in.is_current,
        amount_per_day=med_in.amount_per_day,
        duration_days=med_in.duration_days,
        is_forever=med_in.is_forever,
        start_date=start,
    )
    db.add(db_med)
    db.flush()

    saved_times = []
    for t_str in (med_in.schedules or []):
        t = _parse_schedule_time(t_str)
        if t is None:
            continue
        db.add(AnimalMedicationSchedule(animal_medication_id=db_med.id, scheduled_time=t))
        saved_times.append(t.strftime("%H:%M"))

    db.commit()
    db.refresh(db_med)

    return {
        "id": db_med.id,
        "medication_id": db_med.medication_id,
        "medication_name": catalog.name,
        "dosage": db_med.dosage,
        "frequency": db_med.frequency,
        "is_current": db_med.is_current,
        "amount_per_day": db_med.amount_per_day,
        "duration_days": db_med.duration_days,
        "is_forever": db_med.is_forever,
        "start_date": db_med.start_date.isoformat() if db_med.start_date else None,
        "schedules": saved_times,
    }


@router.put("/{animal_id}/medications/{medication_id}", response_model=AnimalMedicationResponse)
def update_animal_medication(
    animal_id: int,
    medication_id: int,
    med_update: AnimalMedicationUpdate,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    db_med = (
        db.query(AnimalMedication)
        .options(joinedload(AnimalMedication.schedules))
        .filter(AnimalMedication.id == medication_id, AnimalMedication.animal_id == animal_id)
        .first()
    )
    if not db_med:
        raise HTTPException(status_code=404, detail="Medicacion no encontrada")

    if med_update.medication_name is not None:
        catalog = db.query(MedicationCatalog).filter(MedicationCatalog.name.ilike(med_update.medication_name)).first()
        if not catalog:
            catalog = MedicationCatalog(name=med_update.medication_name)
            db.add(catalog)
            db.commit()
            db.refresh(catalog)
        db_med.medication_id = catalog.id

    update_data = med_update.model_dump(exclude_unset=True, exclude={"medication_name", "schedules"})
    for k, v in update_data.items():
        setattr(db_med, k, v)

    saved_times = None
    if med_update.schedules is not None:
        db.query(AnimalMedicationSchedule).filter(
            AnimalMedicationSchedule.animal_medication_id == db_med.id
        ).delete(synchronize_session=False)
        saved_times = []
        for t_str in med_update.schedules:
            t = _parse_schedule_time(t_str)
            if t is None:
                continue
            db.add(AnimalMedicationSchedule(animal_medication_id=db_med.id, scheduled_time=t))
            saved_times.append(t.strftime("%H:%M"))

    db.commit()
    db.refresh(db_med)

    catalog_name = db.query(MedicationCatalog).filter(MedicationCatalog.id == db_med.medication_id).first().name
    if saved_times is None:
        saved_times = sorted(
            [s.scheduled_time.strftime("%H:%M") for s in (db_med.schedules or [])]
        )

    return {
        "id": db_med.id,
        "medication_id": db_med.medication_id,
        "medication_name": catalog_name,
        "dosage": db_med.dosage,
        "frequency": db_med.frequency,
        "is_current": db_med.is_current,
        "amount_per_day": db_med.amount_per_day,
        "duration_days": db_med.duration_days,
        "is_forever": db_med.is_forever,
        "start_date": db_med.start_date.isoformat() if db_med.start_date else None,
        "schedules": saved_times,
    }


@router.delete("/{animal_id}/medications/{medication_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_animal_medication(
    animal_id: int, medication_id: int, db: Session = Depends(get_db), current_admin=Depends(get_current_admin)
):
    db_med = db.query(AnimalMedication).filter(
        AnimalMedication.id == medication_id, AnimalMedication.animal_id == animal_id
    ).first()
    if not db_med:
        raise HTTPException(status_code=404, detail="Medicacion no encontrada")
    db.delete(db_med)
    db.commit()
    return None