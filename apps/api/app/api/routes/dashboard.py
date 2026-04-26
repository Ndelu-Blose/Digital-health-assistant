from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.dashboard import DashboardResponse, QuickAction
from app.services.tips_service import get_daily_tip

router = APIRouter(tags=["dashboard"])

DISCLAIMER_TEXT = (
    "This app provides general health guidance only and does not replace professional medical advice."
)


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    daily_tip = get_daily_tip(db)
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
            daily_tip.content
            if daily_tip
            else "Drink water throughout the day and get enough rest."
        ),
        quick_actions=quick_actions,
        upcoming_appointment="No upcoming appointments yet.",
        medication_preview="No medications scheduled for today.",
        show_admin_shortcut=current_user.role == UserRole.ADMIN,
        disclaimer=DISCLAIMER_TEXT,
    )
