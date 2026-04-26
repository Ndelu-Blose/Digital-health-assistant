from fastapi import FastAPI

from app.api.routes.auth import router as auth_router
from app.api.routes.chat import router as chat_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.health import router as health_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.symptoms import router as symptoms_router
from app.api.routes.tips import router as tips_router
from app.db.base import Base
from app.db.session import engine
from app.models.health_tip import HealthTip  # noqa: F401
from app.models.device_token import DeviceToken  # noqa: F401
from app.models.chat_message import ChatMessage  # noqa: F401
from app.models.symptom_check import SymptomCheck  # noqa: F401
from app.models.user import User  # noqa: F401

app = FastAPI(title="Digital Health Assistant API")


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(tips_router)
app.include_router(symptoms_router)
app.include_router(notifications_router)
app.include_router(chat_router)
