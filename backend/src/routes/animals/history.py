from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from src.auth import get_current_user
from src.database.session import get_db
from src.dtos.animal_dto import (
    AnimalHistoryResponse,
    ReportHistoryDTO,
    EventDTO,
    AnimalMedicationResponse,
    ObservationDTO,
    AttachmentDTO,
    AnimalResponse,
    WeightHistoryDTO,
)
from src.models.models import Animal, AnimalMedication
from src.timezone_ar import now_ar

router = APIRouter()


class EvolutionAnalysisResponse(BaseModel):
    analysis: str


@router.get("/{animal_id}/history", response_model=AnimalHistoryResponse)
def get_animal_history(
    animal_id: int,
    days: int | None = None,
    limit: int = 40,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Historial del animal.
    - days: si se pasa (ej. 7), solo reportes/obs de esa ventana (tablero rápido).
    - limit: tope de reportes (default 40).
    """
    from src.models.models import Report, ReportEvent, AnimalObservation

    animal = (
        db.query(Animal)
        .options(joinedload(Animal.species), joinedload(Animal.breed), joinedload(Animal.care_profile))
        .filter(Animal.id == animal_id)
        .first()
    )
    if not animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")

    safe_limit = max(1, min(int(limit or 40), 100))
    reports_q = (
        db.query(Report)
        .options(
            joinedload(Report.events).joinedload(ReportEvent.event_type),
            joinedload(Report.user),
            joinedload(Report.attachments),
        )
        .filter(Report.animal_id == animal_id)
    )
    since = None
    if days is not None and int(days) > 0:
        since = now_ar() - timedelta(days=int(days))
        reports_q = reports_q.filter(Report.created_at >= since)

    reports = reports_q.order_by(Report.created_at.desc()).limit(safe_limit).all()

    history = []
    for r in reports:
        event_dtos = [
            EventDTO(
                type=e.event_type.name if e.event_type else "Desconocido",
                value=e.value,
            )
            for e in (r.events or [])
        ]
        attachment_dtos = [
            AttachmentDTO(id=a.id, file_url=a.file_url, file_type=a.file_type)
            for a in (r.attachments or [])
            if a.observation_id is None
        ]
        history.append(ReportHistoryDTO(
            id=r.id,
            created_at=r.created_at,
            transcript=r.audio_transcript,
            user_name=r.user.name if r.user else "Desconocido",
            events=event_dtos,
            attachments=attachment_dtos,
        ))

    obs_rows = (
        db.query(AnimalObservation)
        .options(joinedload(AnimalObservation.attachments), joinedload(AnimalObservation.user))
        .filter(AnimalObservation.animal_id == animal_id)
        .order_by(AnimalObservation.created_at.desc())
        .limit(safe_limit)
        .all()
    )

    observation_dtos = [
        ObservationDTO(
            id=o.id,
            observation=o.observation,
            created_at=o.created_at,
            report_id=o.report_id,
            user_name=o.user.name if o.user else None,
            attachments=[
                AttachmentDTO(id=a.id, file_url=a.file_url, file_type=a.file_type)
                for a in (o.attachments or [])
            ],
        )
        for o in obs_rows
    ]

    active_meds = (
        db.query(AnimalMedication)
        .options(joinedload(AnimalMedication.medication), joinedload(AnimalMedication.schedules))
        .filter(
            AnimalMedication.animal_id == animal_id,
            AnimalMedication.is_current == True,  # noqa: E712
        )
        .all()
    )
    med_dtos = [
        AnimalMedicationResponse(
            id=m.id,
            medication_id=m.medication_id,
            medication_name=m.medication.name if m.medication else "",
            dosage=m.dosage,
            frequency=m.frequency,
            is_current=m.is_current,
            amount_per_day=m.amount_per_day,
            duration_days=m.duration_days,
            is_forever=m.is_forever,
            start_date=m.start_date,
            schedules=[s.scheduled_time.strftime("%H:%M") for s in m.schedules] if m.schedules else []
        )
        for m in active_meds
    ]

    from src.services.weight_helpers import list_weight_history

    weight_items = list_weight_history(db, animal_id)
    if since is not None and len(weight_items) > 12:
        weight_items = weight_items[:12]
    weight_history = [WeightHistoryDTO(**item) for item in weight_items]

    return AnimalHistoryResponse(
        animal=AnimalResponse.model_validate(animal),
        reports=history,
        observations=observation_dtos,
        active_medications=med_dtos,
        weight_history=weight_history,
    )


@router.get("/{animal_id}/weights")
def get_animal_weights(animal_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    animal = db.query(Animal).filter(Animal.id == animal_id).first()
    if not animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")
    from src.services.weight_helpers import list_weight_history

    return list_weight_history(db, animal_id)


@router.get("/{animal_id}/evolution-analysis", response_model=EvolutionAnalysisResponse)
def get_evolution_analysis(animal_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    from src.models.models import Report, ReportEvent
    from src.services.audio_service import NLPService

    animal = db.query(Animal).filter(Animal.id == animal_id).first()
    if not animal:
        raise HTTPException(status_code=404, detail="Animal no encontrado")

    week_ago = now_ar() - timedelta(days=7)
    reports = (
        db.query(Report)
        .filter(Report.animal_id == animal_id, Report.created_at >= week_ago)
        .order_by(Report.created_at.desc())
        .limit(8)
        .all()
    )

    if not reports:
        return EvolutionAnalysisResponse(
            analysis="No hay reportes de la última semana para analizar la evolución."
        )

    reports = list(reversed(reports))
    report_ids = [r.id for r in reports]
    events_by_report: dict[int, list] = {rid: [] for rid in report_ids}
    if report_ids:
        events = (
            db.query(ReportEvent)
            .options(joinedload(ReportEvent.event_type))
            .filter(ReportEvent.report_id.in_(report_ids))
            .all()
        )
        for e in events:
            events_by_report.setdefault(e.report_id, []).append(e)

    context_lines = []
    for r in reports:
        date_str = r.created_at.strftime("%Y-%m-%d %H:%M")
        event_descriptions = []
        for e in events_by_report.get(r.id, []):
            type_name = e.event_type.name if e.event_type else "Desconocido"
            val = e.value if e.value else ""
            event_descriptions.append(f"{type_name}: {val}")
        event_str = ", ".join(event_descriptions) or "Sin eventos registrados"
        context_lines.append(f"[{date_str}] {event_str}")

    history_context = "\n".join(context_lines)
    analysis_result = NLPService.analyze_animal_evolution(animal.name, history_context)

    return EvolutionAnalysisResponse(analysis=analysis_result)