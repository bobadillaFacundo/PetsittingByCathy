"""Helpers de inserts NLP → eventos/diagnósticos de reportes (sin medicación automática)."""

from __future__ import annotations

from sqlalchemy.orm import Session, joinedload

from src.models.models import (
    Animal,
    EventType,
    Report,
    ReportEvent,
    TagSet,
    DiagnosisCatalog,
    AnimalDiagnosis,
    AnimalObservation,
)
from src.services.tag_helpers import add_tag_variant
from src.timezone_ar import today_ar


def get_or_create_event_type(db: Session, event_type_name: str) -> EventType:
    name = (event_type_name or "").strip()
    event_type = db.query(EventType).filter(EventType.name.ilike(name)).first()
    if not event_type:
        event_type = EventType(name=name)
        db.add(event_type)
        db.flush()
    return event_type


def upsert_report_event(db: Session, report_id: int, event_type_id: int, value: str) -> None:
    existing = db.query(ReportEvent).filter(
        ReportEvent.report_id == report_id,
        ReportEvent.event_type_id == event_type_id,
    ).first()
    if existing:
        existing.value = value
    else:
        db.add(ReportEvent(report_id=report_id, event_type_id=event_type_id, value=value))
        db.flush()


def map_nlp_to_extracted_data(nlp_result, animal_name: str, db: Session) -> list:
    """Mapea resultado NLP al formato legacy del frontend."""
    extracted_data = nlp_result.get("data", []) if isinstance(nlp_result, dict) else []
    if isinstance(extracted_data, dict):
        extracted_data = [extracted_data]

    mapped_extracted_data = []
    for animal_d in extracted_data:
        mapped_inserts = []
        for item in animal_d.get("inserts", []):
            std_set = item.get("standard_set")
            spk_var = (item.get("spoken_variant") or "").lower().strip()
            val = item.get("value")
            if not std_set:
                continue
            tag_record = (
                db.query(TagSet)
                .options(joinedload(TagSet.variants_rel))
                .filter(TagSet.name.ilike(std_set))
                .first()
            )
            if tag_record and spk_var:
                add_tag_variant(db, tag_record, spk_var)
            if std_set.lower() in ["enfermedad", "diagnóstico", "diagnostico"]:
                mapped_inserts.append({
                    "table_name": "AnimalDiagnosis",
                    "fields": {"diagnosis_name": val, "spoken_variant": spk_var},
                })
            else:
                # Medicación/remedio → evento del reporte; nunca AnimalMedication.
                mapped_inserts.append({
                    "table_name": "ReportEvent",
                    "fields": {
                        "event_type_name": std_set,
                        "value": val,
                        "spoken_variant": spk_var,
                    },
                })
        mapped_extracted_data.append({
            "animal": animal_d.get("animal", animal_d.get("animal_name", animal_name)),
            "inserts": mapped_inserts,
            "severity": animal_d.get("severity"),
        })
    return mapped_extracted_data


def apply_inserts_to_report(db: Session, report: Report, animal: Animal, inserts: list) -> list[str]:
    """Aplica inserts a un reporte existente. No crea AnimalMedication."""
    event_values: list[str] = []
    for insert in inserts:
        table_name = insert.get("table_name")
        fields = insert.get("fields", {})
        if table_name == "ReportEvent":
            event_type_name = fields.get("event_type_name")
            if not event_type_name:
                continue
            event_type = get_or_create_event_type(db, event_type_name)
            val = fields.get("value")
            if val:
                event_values.append(str(val))
            upsert_report_event(db, report.id, event_type.id, val)
            if val and (event_type_name or "").strip().lower() == "peso":
                from src.services.weight_helpers import record_weight
                record_weight(
                    db,
                    animal.id,
                    val,
                    source="reporte",
                    report_id=report.id,
                    recorded_at=report.created_at,
                )
        elif table_name == "AnimalDiagnosis":
            diag_name = (fields.get("diagnosis_name") or "").strip()
            if not diag_name:
                continue
            catalog = (
                db.query(DiagnosisCatalog)
                .filter(DiagnosisCatalog.name.ilike(diag_name))
                .first()
            )
            if not catalog:
                catalog = DiagnosisCatalog(name=diag_name)
                db.add(catalog)
                db.flush()
            db.add(AnimalDiagnosis(
                animal_id=animal.id,
                diagnosis_id=catalog.id,
                date_diagnosed=today_ar(),
            ))
        elif table_name == "AnimalObservation":
            text = fields.get("observation")
            if text:
                db.add(AnimalObservation(
                    animal_id=animal.id,
                    observation=text,
                    report_id=report.id,
                ))
    return event_values
