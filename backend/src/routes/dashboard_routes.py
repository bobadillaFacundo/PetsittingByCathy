from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from datetime import datetime, timedelta
from src.timezone_ar import now_ar, today_ar
from pydantic import BaseModel
from typing import List, Optional

from src.database.session import get_db
from src.models.models import Animal, Report, ReportEvent, EventType, CriticalAlert
from src.dtos.animal_dto import AnimalResponse
from src.services.report_helpers import resolve_critical_alert, format_critical_alert_message
from src.auth import get_current_user, get_current_admin

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

class AlertDTO(BaseModel):
    animal_id: int
    animal_name: str
    message: str
    severity: str # "high", "medium"

class CriticalAlertDTO(BaseModel):
    id: int
    animal_id: int
    animal_name: str
    report_id: Optional[int] = None
    message: str
    keyword_detected: str
    severity: str
    created_at: datetime

class DashboardResponse(BaseModel):
    normal_animals: List[AnimalResponse]
    observation_animals: List[AnimalResponse]
    alerts: List[AlertDTO]
    critical_alerts: List[CriticalAlertDTO]

@router.get("", response_model=DashboardResponse)
def get_dashboard(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    from fastapi import HTTPException
    try:
        return _build_dashboard(db)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"dashboard: {type(e).__name__}: {e}") from e


def _build_dashboard(db: Session) -> DashboardResponse:
    # 1. Animales Activos solamente (is_active=True)
    animals = (
        db.query(Animal)
        .options(
            joinedload(Animal.species),
            joinedload(Animal.breed),
            joinedload(Animal.care_profile),
        )
        .filter(Animal.is_active == True)
        .all()
    )
    
    # 2. Agrupar por severidad dinámica
    normal_animals = [a for a in animals if getattr(a, 'severity', 'normal') == 'normal']
    observation_animals = [a for a in animals if getattr(a, 'severity', 'normal') in ['observation', 'critical']]

    # 3. Alertas de Vacunas y Desparasitaciones (próximos 15 días o vencidas)
    alerts_list = []
    from src.models.models import Vaccine, Deworming, HealthRecord, VaccineCatalog, VeterinaryProduct
    from sqlalchemy.orm import joinedload as jl
    
    threshold_date = today_ar() + timedelta(days=15)
    
    # Vacunas — primero la última por animal+vacuna, después el umbral de vencimiento.
    # Si se filtra por fecha antes del max(id), una dosis nueva a futuro no reemplaza la vencida.
    latest_vaccine_ids = (
        db.query(func.max(Vaccine.id))
        .join(HealthRecord)
        .join(Animal, HealthRecord.animal_id == Animal.id)
        .filter(
            Vaccine.next_due_date.isnot(None),
            Animal.is_active == True
        )
        .group_by(HealthRecord.animal_id, Vaccine.vaccine_id)
    ).all()
    latest_vax_ids = [row[0] for row in latest_vaccine_ids]
    
    if latest_vax_ids:
        expiring_vaccines = db.query(Vaccine).filter(
            Vaccine.id.in_(latest_vax_ids),
            Vaccine.next_due_date <= threshold_date,
        ).all()
        for v in expiring_vaccines:
            hr = db.query(HealthRecord).filter(HealthRecord.id == v.health_record_id).first()
            if hr:
                animal = db.query(Animal).filter(Animal.id == hr.animal_id, Animal.is_active == True).first()
                if animal:
                    days_left = (v.next_due_date - today_ar()).days
                    msg = f"Vacuna vence en {days_left} días" if days_left >= 0 else f"Vacuna VENCIDA hace {-days_left} días"
                    alerts_list.append(AlertDTO(
                        animal_id=animal.id,
                        animal_name=animal.name,
                        message=msg,
                        severity="high" if days_left < 0 else "medium"
                    ))
                
    # Desparasitaciones — primero la última por animal+producto, después el umbral.
    latest_deworming_ids = (
        db.query(func.max(Deworming.id))
        .join(Animal)
        .filter(
            Deworming.next_due_date.isnot(None),
            Animal.is_active == True
        )
        .group_by(Deworming.animal_id, Deworming.product_id)
    ).all()
    latest_dew_ids = [row[0] for row in latest_deworming_ids]
    
    if latest_dew_ids:
        expiring_dewormings = db.query(Deworming).options(
            jl(Deworming.product)
        ).filter(
            Deworming.id.in_(latest_dew_ids),
            Deworming.next_due_date <= threshold_date,
        ).all()
        for de in expiring_dewormings:
            animal = db.query(Animal).filter(Animal.id == de.animal_id, Animal.is_active == True).first()
            if animal:
                days_left = (de.next_due_date - today_ar()).days
                tipo = "Interna" if de.product and de.product.type == "INTERNAL" else "Externa"
                msg = f"Desparasitación {tipo} vence en {days_left} días" if days_left >= 0 else f"Desparasitación {tipo} VENCIDA hace {-days_left} días"
                alerts_list.append(AlertDTO(
                    animal_id=animal.id,
                    animal_name=animal.name,
                    message=msg,
                    severity="high" if days_left < 0 else "medium"
                ))

    # 4. Alertas críticas no resueltas (palabras clave rojas)
    critical_alerts_list = []
    unresolved = db.query(CriticalAlert).filter(
        CriticalAlert.is_resolved == False
    ).order_by(CriticalAlert.created_at.desc()).all()
    for ca in unresolved:
        animal = db.query(Animal).filter(Animal.id == ca.animal_id, Animal.is_active == True).first()
        if animal:
            critical_alerts_list.append(CriticalAlertDTO(
                id=ca.id,
                animal_id=animal.id,
                animal_name=animal.name,
                report_id=ca.report_id,
                message=format_critical_alert_message(ca.keyword_detected),
                keyword_detected=ca.keyword_detected,
                severity=ca.severity or "red",
                created_at=ca.created_at,
            ))

    # 5. Retornar (validar animales acá, con la sesión abierta y care_profile cargado)
    return DashboardResponse(
        normal_animals=[AnimalResponse.model_validate(a) for a in normal_animals],
        observation_animals=[AnimalResponse.model_validate(a) for a in observation_animals],
        alerts=alerts_list,
        critical_alerts=critical_alerts_list,
    )

@router.get("/weather")
def get_weather_report(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    from src.services.audio_service import NLPService

    # Solo última semana (más rápido y relevante para el tablero)
    week_ago = now_ar() - timedelta(days=7)
    recent_reports = (
        db.query(Report)
        .options(joinedload(Report.animal))
        .filter(Report.created_at >= week_ago)
        .order_by(Report.created_at.desc())
        .limit(80)
        .all()
    )

    if not recent_reports:
        return {
            "weather": "No hay reportes en la última semana. El clima está despejado.",
            "alerts": []
        }

    reports_data = []
    for r in reversed(recent_reports):
        animal = r.animal
        transcript = (r.audio_transcript or "").strip()
        # Truncar transcripts largos para acelerar el análisis
        if len(transcript) > 280:
            transcript = transcript[:277] + "..."
        reports_data.append({
            "animal": animal.name if animal else "Desconocido",
            "transcript": transcript or "(sin texto)",
            "date": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "?"
        })

    result = NLPService.generate_global_weather_report(reports_data)

    # Enriquecer alertas con animal_id (match exacto, no substring)
    for alert in result.get("alerts", []):
        animal_name = (alert.get("animal_name") or "").strip()
        if not animal_name:
            continue
        animal = db.query(Animal).filter(Animal.name.ilike(animal_name)).first()
        if not animal:
            continue
        alert["animal_id"] = animal.id
        alert_sev = alert.get("severity", "").lower()
        if alert_sev in ["high", "critical", "alto"]:
            animal.severity = "critical"
        elif alert_sev in ["medium", "observation", "medio"] and animal.severity != "critical":
            animal.severity = "observation"

    db.commit()
    return result

@router.patch("/critical-alerts/{alert_id}/resolve")
def resolve_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Marca una alerta crítica como leída/resuelta."""
    alert = resolve_critical_alert(db, alert_id)
    if not alert:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Alerta no encontrada")
    db.commit()
    return {"status": "success", "alert_id": alert_id}

@router.get("/dictionary")
def get_dictionary(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    from src.services.tag_helpers import (
        ensure_required_tag_sets,
        ensure_optional_tag_sets,
        tag_set_to_dict,
    )
    ensure_optional_tag_sets(db)
    tags = ensure_required_tag_sets(db)
    return [tag_set_to_dict(tag) for tag in tags]


@router.get("/ai-usage")
def get_ai_usage(db: Session = Depends(get_db), current_admin=Depends(get_current_admin)):
    """Saldo DeepSeek + consumo local de tokens (hoy / semana / mes)."""
    from src.services.ai_usage import build_usage_report

    return build_usage_report(db)
