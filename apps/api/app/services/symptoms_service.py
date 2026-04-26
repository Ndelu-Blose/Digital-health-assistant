import json
from uuid import uuid4

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.symptom_check import SymptomCheck
from app.schemas.symptoms import SymptomCheckHistoryItem, SymptomCheckRequest, UrgencyLevel

EMERGENCY_NUMBER_TEXT = (
    "For medical emergencies in South Africa, call 10177 or go to the nearest emergency department."
)


def evaluate_symptoms(payload: SymptomCheckRequest) -> tuple[UrgencyLevel, str, str]:
    symptoms = {symptom.strip().lower() for symptom in payload.symptoms}
    severity = payload.severity.strip().lower()
    duration = payload.duration.strip().lower()

    if ("chest pain" in symptoms or "difficulty breathing" in symptoms) and severity == "severe":
        return (
            UrgencyLevel.EMERGENCY,
            "These symptoms may be associated with a serious urgent condition that needs immediate medical attention.",
            f"Seek emergency care immediately. {EMERGENCY_NUMBER_TEXT} Please consult a healthcare professional.",
        )

    if "vomiting" in symptoms and "dizziness" in symptoms:
        return (
            UrgencyLevel.CONSULT,
            "These symptoms may be associated with dehydration or another condition requiring clinical review.",
            "Please arrange a clinic visit soon and monitor your symptoms closely. Please consult a healthcare professional.",
        )

    if "fever" in symptoms and duration in {"3-5 days", "more than 5 days"}:
        return (
            UrgencyLevel.CONSULT,
            "These symptoms may be associated with an infection or inflammation needing assessment.",
            "Please book a healthcare appointment for further evaluation. Please consult a healthcare professional.",
        )

    if severity == "mild" and symptoms.issubset({"headache", "fatigue"}):
        return (
            UrgencyLevel.SELF_CARE,
            "These symptoms may be associated with temporary stress, fatigue, or mild viral illness.",
            "Rest, hydrate, and monitor for changes. If symptoms persist or worsen, please consult a healthcare professional.",
        )

    if severity == "severe":
        return (
            UrgencyLevel.CONSULT,
            "These symptoms may be associated with a condition that should be assessed promptly.",
            "Please seek urgent medical assessment today. Please consult a healthcare professional.",
        )

    return (
        UrgencyLevel.CONSULT,
        "These symptoms may be associated with a non-specific health concern that needs clinical advice.",
        "Please arrange a consultation if symptoms continue, worsen, or worry you. Please consult a healthcare professional.",
    )


def create_symptom_check(db: Session, user_id: str, payload: SymptomCheckRequest) -> SymptomCheck:
    level, explanation, next_steps = evaluate_symptoms(payload)
    check = SymptomCheck(
        id=str(uuid4()),
        user_id=user_id,
        symptoms=json.dumps(payload.symptoms),
        duration=payload.duration,
        severity=payload.severity,
        result_level=level.value,
        possible_explanation=explanation,
        recommended_next_steps=next_steps,
    )
    db.add(check)
    db.commit()
    db.refresh(check)
    return check


def get_symptom_history(db: Session, user_id: str) -> list[SymptomCheckHistoryItem]:
    stmt = select(SymptomCheck).where(SymptomCheck.user_id == user_id).order_by(desc(SymptomCheck.created_at))
    rows = db.execute(stmt).scalars().all()
    return [
        SymptomCheckHistoryItem(
            id=row.id,
            symptoms=json.loads(row.symptoms),
            duration=row.duration,
            severity=row.severity,
            result_level=UrgencyLevel(row.result_level),
            possible_explanation=row.possible_explanation,
            recommended_next_steps=row.recommended_next_steps,
            created_at=row.created_at,
        )
        for row in rows
    ]
