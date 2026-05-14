import logging

from fastapi import FastAPI

# Surface INFO-level logs from our service modules (gemini_startup, chat_message_received,
# gemini_request_start, etc.) under uvicorn, which would otherwise hide non-uvicorn INFO.
_app_logger = logging.getLogger("app")
_app_logger.setLevel(logging.INFO)
if not _app_logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
    _app_logger.addHandler(_handler)
    _app_logger.propagate = False

from app.api.routes.auth import router as auth_router
from app.api.routes.admin import router as admin_router
from app.api.routes.appointments import router as appointments_router
from app.api.routes.chat import router as chat_router
from app.api.routes.clinics import healthcare_router, router as clinics_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.health import router as health_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.symptoms import router as symptoms_router
from app.api.routes.tips import router as tips_router
from app.api.routes.medications import router as medications_router
from app.api.routes.profile import router as profile_router
from app.api.routes.timeline import router as timeline_router
from app.api.routes.metrics import router as metrics_router
from app.core.config import settings
from app.services.gemini_client import build_generate_content_url, normalize_model_name
from app.services.reminder_scheduler import start_reminder_scheduler, stop_reminder_scheduler

logger = logging.getLogger(__name__)

app = FastAPI(title="Digital Health Assistant API")


@app.on_event("startup")
def startup():
    configured = bool(settings.gemini_api_key.strip())
    final_model = normalize_model_name(settings.gemini_model)
    logger.info(
        "gemini_startup configured=%s model_raw=%s model=%s url=%s",
        configured,
        settings.gemini_model,
        final_model,
        build_generate_content_url(final_model) if configured else "(not_built_no_key)",
    )
    start_reminder_scheduler()
    return


@app.on_event("shutdown")
def shutdown():
    stop_reminder_scheduler()
    return


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(tips_router)
app.include_router(symptoms_router)
app.include_router(notifications_router)
app.include_router(chat_router)
app.include_router(clinics_router)
app.include_router(healthcare_router)
app.include_router(appointments_router)
app.include_router(medications_router)
app.include_router(admin_router)
app.include_router(profile_router)
app.include_router(timeline_router)
app.include_router(metrics_router)
