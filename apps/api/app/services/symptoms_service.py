from app.schemas.symptoms import SymptomCheckRequest, UrgencyLevel

EMERGENCY_NUMBER_TEXT = (
    "For medical emergencies in South Africa, call 10177 or go to the nearest emergency department."
)


def evaluate_symptoms(payload: SymptomCheckRequest, *, recurrence_count: int = 0, recent_skipped_meds: int = 0) -> tuple[UrgencyLevel, str, str]:
    symptoms = {symptom.strip().lower() for symptom in payload.symptoms}
    severity = payload.severity.strip().lower()
    duration = payload.duration.strip().lower()

    if ("chest pain" in symptoms or "difficulty breathing" in symptoms) and severity == "severe":
        return (
            UrgencyLevel.EMERGENCY,
            "These symptoms may be associated with a serious urgent condition that needs immediate medical attention.",
            f"Seek emergency care immediately. {EMERGENCY_NUMBER_TEXT} Please consult a healthcare professional.",
        )

    if severity == "severe" and recurrence_count >= 2:
        return (
            UrgencyLevel.URGENT,
            "These symptoms appear to be recurring with severe intensity and may need urgent assessment.",
            "Seek urgent same-day care. If symptoms worsen suddenly, call 10177 immediately.",
        )

    if recent_skipped_meds >= 2 and severity in {"moderate", "severe"}:
        return (
            UrgencyLevel.URGENT,
            "Recent missed medication doses may be contributing to worsening symptoms.",
            "Consult a healthcare professional urgently and review your medication plan today.",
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
