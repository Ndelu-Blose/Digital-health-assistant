from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.schemas.dashboard import DashboardResponse, QuickAction
from app.services.care_plan_service import calculate_care_plan_score
from app.services.firestore_repositories import daily_tip, list_appointments, list_medications
from app.services.profile_service import get_or_create_profile

router = APIRouter(tags=["dashboard"])

DISCLAIMER_TEXT = (
    "This app provides general health guidance only and does not replace professional medical advice."
)


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(current_user=Depends(get_current_user)):
    profile = get_or_create_profile(current_user.id)
    care_plan_score, adaptive_cards = calculate_care_plan_score(current_user.id)
    tip = daily_tip()
    upcoming_rows = [
        a
        for a in list_appointments(current_user.id)
        if str(a.get("status", "")).lower() in {"pending", "sent", "confirmed"}
    ]
    upcoming = upcoming_rows[0] if upcoming_rows else None
    active_med_count = [m for m in list_medications(current_user.id) if bool(m.get("active", True))]
    quick_actions = [
        QuickAction(
            key="symptoms",
            title="Check Symptoms",
            subtitle="Guided symptom safety wizard",
            target="Symptoms",
        ),
        QuickAction(
            key="chat",
            title="AI Assistant",
            subtitle="General health guidance chat",
            target="Chat",
        ),
        QuickAction(
            key="appointments",
            title="Book Appointment",
            subtitle="Request a clinic consultation",
            target="Appointments",
        ),
        QuickAction(
            key="medications",
            title="Medication Reminders",
            subtitle="Track doses and adherence",
            target="Medications",
        ),
        QuickAction(
            key="clinics",
            title="Clinic Locator",
            subtitle="Find nearby healthcare services",
            target="Clinics",
        ),
        QuickAction(
            key="tips",
            title="Health Tips",
            subtitle="Read daily wellness guidance",
            target="HealthTips",
        ),
    ]
    return DashboardResponse(
        greeting=f"Hello, {current_user.name}",
        daily_tip=(
            str(tip.get("content", ""))
            if tip
            else "Drink water throughout the day and get enough rest."
        ),
        quick_actions=quick_actions,
        upcoming_appointment=(
            f"{upcoming['clinic_name']} on {upcoming['preferred_date']} at {upcoming['preferred_time']}"
            if upcoming
            else "No upcoming appointments yet."
        ),
        medication_preview=(
            f"{len(active_med_count)} active medication reminder(s)."
            if active_med_count
            else "No medications scheduled for today."
        ),
        show_admin_shortcut=str(current_user.role).lower() == "admin",
        disclaimer=DISCLAIMER_TEXT,
        profile_summary=str(profile.get("profile_summary", "")),
        care_plan_score=care_plan_score,
        adaptive_cards=adaptive_cards,
    )
