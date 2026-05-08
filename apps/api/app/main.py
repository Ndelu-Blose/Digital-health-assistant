from fastapi import FastAPI

from app.api.routes.auth import router as auth_router
from app.api.routes.admin import router as admin_router
from app.api.routes.appointments import router as appointments_router
from app.api.routes.chat import router as chat_router
from app.api.routes.clinics import router as clinics_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.health import router as health_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.symptoms import router as symptoms_router
from app.api.routes.tips import router as tips_router
from app.api.routes.medications import router as medications_router
from app.db.base import Base
from app.db.session import engine
from app.models.appointment import Appointment  # noqa: F401
from app.models.health_tip import HealthTip  # noqa: F401
from app.models.medication import Medication  # noqa: F401
from app.models.medication_log import MedicationLog  # noqa: F401
from app.models.notification_dispatch import NotificationDispatch  # noqa: F401
from app.models.device_token import DeviceToken  # noqa: F401
from app.models.chat_message import ChatMessage  # noqa: F401
from app.models.clinic import Clinic  # noqa: F401
from app.models.symptom_check import SymptomCheck  # noqa: F401
from app.models.user import User  # noqa: F401

app = FastAPI(title="Digital Health Assistant API")


@app.on_event("startup")
def startup():
    # Schema creation is handled by migrations (see db/alembic).
    return


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(tips_router)
app.include_router(symptoms_router)
app.include_router(notifications_router)
app.include_router(chat_router)
app.include_router(clinics_router)
app.include_router(appointments_router)
app.include_router(medications_router)
app.include_router(admin_router)
