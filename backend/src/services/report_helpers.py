"""Utilidades compartidas para reportes: severidad y alertas críticas."""

from __future__ import annotations

import re
from typing import Optional

from sqlalchemy.orm import Session

from src.models.models import CriticalAlert, Animal
from src.services.tag_helpers import load_color_rules, detect_keywords_in_text
from src.timezone_ar import now_ar

_WORD_RE = re.compile(r"[\wáéíóúñü]+", re.IGNORECASE | re.UNICODE)

CRITICAL_EVENT_TYPES = ("enfermedad", "medicación", "medicacion")
OBSERVATION_EVENT_TYPES = ("observacion", "observación", "nota")
CRITICAL_VALUE_KEYWORDS = ("no", "nada", "sangre", "líquido", "liquido", "diarrea", "vomit", "herida")
OBSERVATION_VALUE_KEYWORDS = ("poco", "blanda", "mitad", "observación", "observacion")


def _tokens(text: str) -> set[str]:
    return {m.group(0).lower() for m in _WORD_RE.finditer(text or "")}


def _keyword_in_value(val: str, keywords: tuple[str, ...]) -> bool:
    """Match por palabra completa (evita 'no' dentro de 'normal')."""
    text = (val or "").lower().strip()
    if not text:
        return False
    tokens = _tokens(text)
    for raw in keywords:
        key = raw.lower()
        if " " in key:
            if key in text:
                return True
        elif key in tokens:
            return True
        # prefijos clínicos: "vomit" → vómito/vomitó
        elif len(key) >= 4 and any(t.startswith(key) for t in tokens):
            return True
    return False


def calculate_severity_from_inserts(inserts: list) -> str:
    severity = "normal"
    for insert in inserts:
        table = insert.get("table_name")
        fields = insert.get("fields") or {}
        if table == "ReportEvent":
            etype = (fields.get("event_type_name") or "").lower()
            val = (fields.get("value") or "").lower()
            if any(k in etype for k in CRITICAL_EVENT_TYPES):
                return "critical"
            if any(k in etype for k in OBSERVATION_EVENT_TYPES):
                if severity != "critical":
                    severity = "observation"
            if _keyword_in_value(val, CRITICAL_VALUE_KEYWORDS):
                severity = "critical"
            elif _keyword_in_value(val, OBSERVATION_VALUE_KEYWORDS):
                if severity != "critical":
                    severity = "observation"
        elif table == "AnimalObservation":
            if severity != "critical":
                severity = "observation"
    return severity


def create_critical_alerts_for_report(
    db: Session,
    animal: Animal,
    report_id: int,
    transcript: str,
    event_values: list[str],
) -> list[CriticalAlert]:
    all_text = transcript + " " + " ".join(event_values)

    red_rules = load_color_rules(db, color="red")
    yellow_rules = load_color_rules(db, color="yellow")

    red_keywords = detect_keywords_in_text(all_text, red_rules)
    yellow_keywords = detect_keywords_in_text(all_text, yellow_rules)

    alerts = []
    has_red = False

    for kw in red_keywords:
        alert = CriticalAlert(
            animal_id=animal.id,
            report_id=report_id,
            keyword_detected=kw,
            severity="red",
        )
        db.add(alert)
        alerts.append(alert)
        has_red = True

    for kw in yellow_keywords:
        if kw not in red_keywords:
            alert = CriticalAlert(
                animal_id=animal.id,
                report_id=report_id,
                keyword_detected=kw,
                severity="yellow",
            )
            db.add(alert)
            alerts.append(alert)

    if has_red:
        animal.severity = "critical"
    elif alerts and animal.severity != "critical":
        animal.severity = "observation"

    return alerts


def resolve_critical_alert(db: Session, alert_id: int) -> Optional[CriticalAlert]:
    alert = db.query(CriticalAlert).filter(CriticalAlert.id == alert_id).first()
    if not alert:
        return None
    alert.is_resolved = True
    alert.resolved_at = now_ar()
    return alert


def format_critical_alert_message(keyword: str) -> str:
    return f'Palabra crítica detectada: "{keyword}"'
