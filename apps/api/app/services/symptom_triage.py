from __future__ import annotations

from dataclasses import dataclass

from app.schemas.symptoms import (
    AppActions,
    RiskContext,
    SymptomCheckRequest,
    UrgencyLevel,
)

EMERGENCY_SA = "For medical emergencies in South Africa, call 10177 or go to the nearest emergency department."

DISCLAIMER = (
    "Many different conditions can cause similar symptoms. This app does not diagnose a specific illness "
    "and cannot replace an in-person assessment."
)


@dataclass(frozen=True)
class TriageResult:
    urgency: UrgencyLevel
    possible_causes_disclaimer: str
    reason_for_recommendation: str
    next_steps: list[str]
    app_actions: AppActions


def _norm_symptoms(payload: SymptomCheckRequest) -> set[str]:
    return {s.strip().lower() for s in payload.symptoms}


def _severity(payload: SymptomCheckRequest) -> str:
    return payload.severity.strip().lower()


def _duration(payload: SymptomCheckRequest) -> str:
    return payload.duration.strip().lower()


def _red_flag_triage(payload: SymptomCheckRequest) -> UrgencyLevel | None:
    rf = payload.red_flags
    emergency_keys = {
        "severe_bleeding",
        "confusion_new",
        "severe_breathlessness",
        "facial_drooping_weakness_numbness",
        "crushing_chest_pain",
        "stiff_neck_with_fever",
        "sudden_severe_worst_headache",
    }
    same_day_keys = {
        "fainting_or_near_faint",
        "cant_keep_fluids_down",
        "pregnancy_severe_pain_or_bleeding",
    }
    if any(rf.get(k) for k in emergency_keys):
        return UrgencyLevel.emergency
    if any(rf.get(k) for k in same_day_keys):
        return UrgencyLevel.same_day_clinic
    return None


def _symptom_hard_rules(symptoms: set[str], sev: str, dur: str) -> UrgencyLevel | None:
    chest = "chest pain" in symptoms
    breath = "difficulty breathing" in symptoms
    if chest and breath and sev in {"moderate", "severe"}:
        return UrgencyLevel.emergency
    if breath and sev == "severe":
        return UrgencyLevel.emergency
    if breath and sev == "moderate":
        return UrgencyLevel.same_day_clinic
    if chest and sev == "severe":
        return UrgencyLevel.emergency
    if chest and sev in {"mild", "moderate"}:
        return UrgencyLevel.same_day_clinic
    if "fever" in symptoms and dur in {"3_plus_days", "1_week_plus"} and sev in {"moderate", "severe"}:
        return UrgencyLevel.routine_clinic
    vom = "vomiting" in symptoms
    dizzy = "dizziness" in symptoms
    if vom and dizzy and (dur in {"3_plus_days", "1_week_plus"} or sev in {"moderate", "severe"}):
        return UrgencyLevel.same_day_clinic
    return None


def _uri_mild_cluster(symptoms: set[str], sev: str, dur: str) -> bool:
    if sev != "mild" or dur not in {"today", "1_2_days"}:
        return False
    uri = {"cough", "sore throat", "runny or stuffy nose"}
    if not symptoms.intersection(uri):
        return False
    high_concern = {
        "chest pain",
        "difficulty breathing",
        "severe bleeding",
    }
    # symptom names don't include severe_bleeding as chip — use breathing/chest
    if symptoms.intersection({"chest pain", "difficulty breathing"}):
        return False
    return True


def _self_care_mild(symptoms: set[str], sev: str, dur: str) -> bool:
    if sev != "mild" or dur not in {"today", "1_2_days"}:
        return False
    allowed = {"headache", "fatigue", "nausea"}
    if symptoms.issubset(allowed):
        return True
    if symptoms == {"headache"} or symptoms == {"fatigue"} or symptoms == {"headache", "fatigue"}:
        return True
    return False


def _bump_for_risk(level: UrgencyLevel, risk: RiskContext) -> UrgencyLevel:
    vulnerable = (
        risk.higher_risk_conditions
        or risk.age_band.value == "under_5"
        or risk.age_band.value == "age_65_plus"
        or risk.pregnant is True
    )
    if not vulnerable:
        return level
    order = [
        UrgencyLevel.self_care,
        UrgencyLevel.pharmacy,
        UrgencyLevel.routine_clinic,
        UrgencyLevel.same_day_clinic,
        UrgencyLevel.emergency,
    ]
    try:
        i = order.index(level)
    except ValueError:
        return level
    if i >= len(order) - 1:
        return level
    return order[i + 1]


def _app_actions(level: UrgencyLevel) -> AppActions:
    if level == UrgencyLevel.emergency:
        return AppActions(book_appointment=False, find_clinic=True, chat=True, reminder=False)
    if level == UrgencyLevel.same_day_clinic:
        return AppActions(book_appointment=True, find_clinic=True, chat=True, reminder=True)
    if level == UrgencyLevel.routine_clinic:
        return AppActions(book_appointment=True, find_clinic=True, chat=True, reminder=True)
    if level == UrgencyLevel.pharmacy:
        return AppActions(book_appointment=False, find_clinic=True, chat=True, reminder=True)
    return AppActions(book_appointment=False, find_clinic=True, chat=True, reminder=True)


def _copy_for(
    level: UrgencyLevel,
    reason: str,
    next_steps: list[str],
) -> TriageResult:
    return TriageResult(
        urgency=level,
        possible_causes_disclaimer=DISCLAIMER,
        reason_for_recommendation=reason,
        next_steps=next_steps,
        app_actions=_app_actions(level),
    )


def evaluate_triage(
    payload: SymptomCheckRequest,
    *,
    recurrence_count: int = 0,
    recent_skipped_meds: int = 0,
) -> TriageResult:
    symptoms = _norm_symptoms(payload)
    sev = _severity(payload)
    dur = _duration(payload)
    risk = payload.risk_context

    # --- escalation-first ---
    rf_level = _red_flag_triage(payload)
    if rf_level is not None:
        if rf_level == UrgencyLevel.emergency:
            reason = (
                "You reported a warning sign that can be associated with a serious or time-sensitive condition. "
                "That combination needs urgent in-person assessment."
            )
            steps = [
                "Call 10177 for emergencies or go to the nearest emergency department now.",
                "Do not drive yourself if you feel faint, confused, very short of breath, or if symptoms are rapidly worsening.",
                "Bring a list of medicines and allergies if you can do so safely.",
            ]
            return _copy_for(UrgencyLevel.emergency, reason, steps)

        reason = (
            "You reported a symptom pattern that should be reviewed by a clinician today, "
            "even if you also feel tired or uncertain."
        )
        steps = [
            "Arrange same-day in-person care (clinic, GP, or emergency department if you cannot be seen quickly).",
            "If symptoms worsen suddenly (e.g. much harder to breathe, fainting, confusion), treat that as an emergency and call 10177.",
            "Write down when each symptom started and what makes it better or worse.",
        ]
        out = _copy_for(UrgencyLevel.same_day_clinic, reason, steps)
        return _merge_result(out, risk)

    hard = _symptom_hard_rules(symptoms, sev, dur)
    if hard is not None:
        if hard == UrgencyLevel.emergency:
            reason = (
                "Your selected symptoms and severity can overlap with conditions that need immediate assessment "
                "(for example breathing difficulty or chest symptoms)."
            )
            steps = [
                f"{EMERGENCY_SA}",
                "If you are not in immediate danger but feel very unwell, go to the nearest emergency department.",
                "Do not delay seeking help if symptoms are getting worse quickly.",
            ]
            return _copy_for(UrgencyLevel.emergency, reason, steps)
        if hard == UrgencyLevel.same_day_clinic:
            reason = (
                "Your symptom combination or intensity suggests you should be seen by a clinician today "
                "for assessment and safety checks."
            )
            steps = [
                "Book same-day care or go to an urgent-care setting appropriate to your area.",
                "Hydrate as tolerated and avoid strenuous activity until you are assessed.",
                "Return sooner if vomiting increases, breathing worsens, or you feel faint.",
            ]
            out = _copy_for(UrgencyLevel.same_day_clinic, reason, steps)
            return _merge_result(out, risk)
        reason = (
            "Your symptoms have gone on long enough or feel intense enough that a routine clinical review is sensible "
            "to look for treatable causes."
        )
        steps = [
            "Book a routine appointment within the next few days (sooner if you feel worse).",
            "Keep a simple symptom diary (times, temperatures, fluids in/out).",
            "Seek same-day care if you develop new warning signs such as difficulty breathing, confusion, or severe pain.",
        ]
        out = _copy_for(UrgencyLevel.routine_clinic, reason, steps)
        return _merge_result(out, risk)

    if sev == "severe" and recurrence_count >= 2:
        reason = "Similar symptoms have come back repeatedly at a severe level; that pattern deserves timely review."
        steps = [
            "Arrange same-day clinical assessment.",
            "Note what changed between episodes and any triggers you suspect.",
            EMERGENCY_SA + " if you suddenly worsen.",
        ]
        out = _copy_for(UrgencyLevel.same_day_clinic, reason, steps)
        return _merge_result(out, risk)

    if recent_skipped_meds >= 2 and sev in {"moderate", "severe"}:
        reason = (
            "You may have missed recent medication doses; with moderate or severe symptoms, "
            "a clinician should review whether your treatment plan needs adjustment."
        )
        steps = [
            "Contact your prescriber or a clinic today for medication advice—do not change doses on your own.",
            "Bring your medication list and recent missed doses to the visit.",
            EMERGENCY_SA + " if you develop chest pain, severe shortness of breath, or confusion.",
        ]
        out = _copy_for(UrgencyLevel.same_day_clinic, reason, steps)
        return _merge_result(out, risk)

    if sev == "severe":
        reason = "You rated symptoms as severe; that usually warrants a same-day clinical assessment even without extra warning signs."
        steps = [
            "Arrange same-day in-person care.",
            "Rest, hydrate if safe, and avoid driving if dizzy or faint.",
            EMERGENCY_SA + " if symptoms escalate suddenly.",
        ]
        out = _copy_for(UrgencyLevel.same_day_clinic, reason, steps)
        return _merge_result(out, risk)

    if sev == "moderate" and dur in {"3_plus_days", "1_week_plus"}:
        reason = "Moderate symptoms that have lasted several days often benefit from a routine clinical review."
        steps = [
            "Book a routine appointment in the next few days.",
            "Continue supportive care and monitor for new warning signs.",
            "Move to urgent care if breathing becomes hard, you cannot keep fluids down, or pain becomes severe.",
        ]
        out = _copy_for(UrgencyLevel.routine_clinic, reason, steps)
        return _merge_result(out, risk)

    if _uri_mild_cluster(symptoms, sev, dur):
        reason = (
            "With mild cold-like symptoms over a short time, many people improve with supportive care; "
            "a pharmacist can help you choose safe over-the-counter options for your situation."
        )
        steps = [
            "Visit a pharmacist for tailored self-care advice (this app does not recommend specific medicines).",
            "Rest, fluids, and simple symptom tracking for 48–72 hours.",
            "Book a routine visit if symptoms last beyond a few days or worsen.",
        ]
        out = _copy_for(UrgencyLevel.pharmacy, reason, steps)
        return _merge_result(out, risk)

    if _self_care_mild(symptoms, sev, dur):
        reason = "Mild symptoms over a short period are often compatible with self-care and careful monitoring."
        steps = [
            "Rest, hydrate, and pace activities.",
            "Recheck how you feel twice daily; keep notes if anything changes.",
            "Seek advice sooner if symptoms intensify or new concerns appear.",
        ]
        out = _copy_for(UrgencyLevel.self_care, reason, steps)
        return _merge_result(out, risk)

    if sev == "moderate" and dur in {"today", "1_2_days"}:
        reason = "Moderate symptoms that are still new can sometimes be managed at first with close monitoring and pharmacist advice."
        steps = [
            "Consider pharmacist advice today for supportive options appropriate for you.",
            "Rest, hydrate, and avoid strenuous activity until you feel clearly better.",
            "Book a routine appointment if symptoms are not improving within 48 hours.",
        ]
        out = _copy_for(UrgencyLevel.pharmacy, reason, steps)
        return _merge_result(out, risk)

    # default: routine clinic (not generic “consult” panic copy)
    reason = (
        "Based on your answers, in-person advice is reasonable to rule out causes that need examination or tests "
        "— this is precautionary, not a diagnosis."
    )
    steps = [
        "Book a routine clinic visit when convenient over the next week (sooner if you feel worse).",
        "Continue general self-care and monitor symptoms.",
        EMERGENCY_SA + " if red-flag symptoms develop.",
    ]
    out = _copy_for(UrgencyLevel.routine_clinic, reason, steps)
    return _merge_result(out, risk)


def _merge_result(base: TriageResult, risk: RiskContext) -> TriageResult:
    bumped = _bump_for_risk(base.urgency, risk)
    if bumped == base.urgency:
        return base
    extra = (
        " Because of higher-risk context (age, pregnancy, or long-term conditions), a slightly more cautious "
        "care level is suggested."
    )
    steps = list(base.next_steps)
    if bumped == UrgencyLevel.emergency and base.urgency != UrgencyLevel.emergency:
        if not any(EMERGENCY_SA in step for step in steps):
            steps.insert(0, EMERGENCY_SA)
    return TriageResult(
        urgency=bumped,
        possible_causes_disclaimer=base.possible_causes_disclaimer,
        reason_for_recommendation=base.reason_for_recommendation + extra,
        next_steps=steps,
        app_actions=_app_actions(bumped),
    )
