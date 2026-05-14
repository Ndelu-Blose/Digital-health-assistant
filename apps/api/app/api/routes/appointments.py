import logging
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import APIRouter, Depends, Form, HTTPException, Query, status
from fastapi.responses import HTMLResponse

from app.api.deps import get_current_user
from app.schemas.events import EventType
from app.schemas.appointments import (
    AppointmentCreateRequest,
    AppointmentRequestCreate,
    AppointmentRequestResponse,
    AppointmentRespondAction,
    AppointmentResponse,
    AppointmentStatus,
)
from app.services.appointment_email_workflow import (
    ACTION_TO_STATUS,
    dispatch_request_emails,
    generate_reference_number,
    generate_response_token,
    render_confirm_page,
    render_response_page,
)
from app.services.event_service import log_health_event
from app.services.firestore_repositories import (
    create_appointment as create_appointment_repo,
    create_appointment_request as create_appointment_request_repo,
    find_appointment_request_by_token,
    find_facility,
    get_appointment_request,
    get_clinic,
    list_appointment_requests as list_appointment_requests_repo,
    list_appointments as list_appointments_repo,
    update_appointment_request,
    update_appointment_status,
)
from app.services.rate_limit import get_rate_limiter

REQUESTS_PER_USER_PER_HOUR = 10
REQUESTS_PER_USER_PER_FACILITY_WINDOW_SECONDS = 300

router = APIRouter(prefix="/appointments", tags=["appointments"])
logger = logging.getLogger(__name__)


@router.get("", response_model=list[AppointmentResponse])
def list_appointments(current_user=Depends(get_current_user)):
    rows = list_appointments_repo(current_user.id)
    return [AppointmentResponse(**row) for row in rows]


@router.post("", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
def create_appointment(
    payload: AppointmentCreateRequest,
    current_user=Depends(get_current_user),
):
    preferred_datetime = datetime.fromisoformat(f"{payload.preferred_date}T{payload.preferred_time}")
    if preferred_datetime <= datetime.now():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Preferred appointment must be in the future")
    clinic = get_clinic(payload.clinic_id)
    if not clinic:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid clinic")
    appointment = create_appointment_repo(current_user.id, clinic, payload.model_dump())
    appt_meta: dict = {"appointment_id": appointment["id"], "clinic_name": appointment.get("clinic_name", "")}
    if payload.symptom_check_id:
        appt_meta["symptom_check_id"] = payload.symptom_check_id.strip()
    log_health_event(
        current_user.id,
        EventType.APPOINTMENT_CREATED,
        appt_meta,
    )
    logger.info("Simulated appointment email send for appointment_id=%s clinic_email=%s", appointment["id"], clinic.get("email"))
    return AppointmentResponse(**appointment)


@router.patch("/{appointment_id}/cancel", response_model=AppointmentResponse)
def cancel_appointment(
    appointment_id: str,
    current_user=Depends(get_current_user),
):
    appointments = list_appointments_repo(current_user.id)
    appointment = next((a for a in appointments if a["id"] == appointment_id), None)
    if not appointment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
    if str(appointment.get("status", "")).lower() in {"confirmed", "cancelled", "declined"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Appointment cannot be cancelled")
    updated = update_appointment_status(appointment_id, "cancelled")
    log_health_event(
        current_user.id,
        EventType.APPOINTMENT_CANCELLED,
        {"appointment_id": appointment_id, "summary": "Appointment cancelled by user"},
    )
    return AppointmentResponse(**updated)


def _ensure_future_datetime(date_str: str, time_str: str) -> None:
    try:
        candidate = datetime.fromisoformat(f"{date_str}T{time_str}")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid preferred date or time",
        ) from exc
    if candidate <= datetime.now():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Preferred appointment must be in the future",
        )


def _facility_can_receive_email(facility: dict) -> bool:
    if not bool(facility.get("accepts_email_booking", False)):
        return False
    return bool(
        (isinstance(facility.get("booking_email"), str) and facility["booking_email"].strip())
        or (isinstance(facility.get("email"), str) and facility["email"].strip())
    )


def _user_display_name(current_user: SimpleNamespace) -> str | None:
    name = getattr(current_user, "name", None)
    if isinstance(name, str) and name.strip():
        return name.strip()
    email = getattr(current_user, "email", None)
    if isinstance(email, str) and "@" in email:
        return email.split("@", 1)[0]
    return None


@router.post(
    "/request",
    response_model=AppointmentRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_appointment_request_endpoint(
    payload: AppointmentRequestCreate,
    current_user=Depends(get_current_user),
):
    _ensure_future_datetime(payload.preferred_date, payload.preferred_time)

    limiter = get_rate_limiter()
    allowed, retry_after = limiter.check(
        f"appt-req:user:{current_user.id}",
        max_events=REQUESTS_PER_USER_PER_HOUR,
        window_seconds=3600,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You have sent too many booking requests recently. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )
    allowed, retry_after = limiter.check(
        f"appt-req:user:{current_user.id}:facility:{payload.facility_id}",
        max_events=1,
        window_seconds=REQUESTS_PER_USER_PER_FACILITY_WINDOW_SECONDS,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="A booking request for this facility was just sent. Please wait a few minutes before retrying.",
            headers={"Retry-After": str(retry_after)},
        )

    facility = find_facility(payload.facility_id)
    if not facility:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Facility not found")
    if not _facility_can_receive_email(facility):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This facility is not set up for email booking yet. Please call them directly.",
        )

    reference_number = generate_reference_number()
    response_token = generate_response_token()
    record = create_appointment_request_repo(
        current_user.id,
        facility=facility,
        payload=payload.model_dump(),
        user_name=_user_display_name(current_user),
        reference_number=reference_number,
        response_token=response_token,
    )

    try:
        dispatch_request_emails(record)
    except Exception as exc:
        logger.exception(
            "appointment_request email dispatch raised; status remains pending. ref=%s err=%s",
            reference_number,
            exc,
        )

    req_meta: dict = {
        "appointment_request_id": record["id"],
        "facility_name": record.get("facility_name", ""),
        "reference_number": reference_number,
    }
    sid = record.get("symptom_check_id")
    if isinstance(sid, str) and sid.strip():
        req_meta["symptom_check_id"] = sid.strip()
    log_health_event(
        current_user.id,
        EventType.APPOINTMENT_CREATED,
        req_meta,
    )

    return AppointmentRequestResponse(**record)


@router.get("/requests", response_model=list[AppointmentRequestResponse])
def list_appointment_requests_endpoint(current_user=Depends(get_current_user)):
    rows = list_appointment_requests_repo(current_user.id)
    return [AppointmentRequestResponse(**row) for row in rows]


@router.patch(
    "/requests/{request_id}/cancel",
    response_model=AppointmentRequestResponse,
)
def cancel_appointment_request_endpoint(
    request_id: str,
    current_user=Depends(get_current_user),
):
    record = get_appointment_request(request_id)
    if not record or record.get("user_id") != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment request not found")
    current_status = str(record.get("status", ""))
    if current_status != AppointmentStatus.PENDING_FACILITY_RESPONSE.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only pending requests can be cancelled.",
        )
    updated = update_appointment_request(
        request_id,
        {
            "status": AppointmentStatus.CANCELLED.value,
            "status_reason": "Cancelled by user",
        },
    )
    log_health_event(
        current_user.id,
        EventType.APPOINTMENT_CANCELLED,
        {
            "appointment_request_id": request_id,
            "reference_number": record.get("reference_number", ""),
            "summary": "Appointment request cancelled by user",
        },
    )
    return AppointmentRequestResponse(**updated)


def _render_status_page(
    *,
    title_status: str,
    message: str,
    record: dict,
) -> HTMLResponse:
    html_body = render_response_page(
        status_label=title_status,
        reference_number=str(record.get("reference_number", "")),
        facility_name=str(record.get("facility_name", "")),
        message=message,
    )
    return HTMLResponse(content=html_body)


@router.get("/respond", response_class=HTMLResponse)
def respond_to_appointment_request_preview(
    token: str = Query(..., min_length=8, max_length=200),
    action: AppointmentRespondAction = Query(...),
):
    """Render a confirmation page. NO state change happens on GET.

    This is critical: email clients (Outlook safelinks, Gmail snippet generation,
    enterprise AV link scanners) routinely pre-fetch URLs found in emails. If a
    GET request mutated state, those prefetches would silently confirm or decline
    real appointments. The actual mutation is gated behind the POST handler below.
    """
    cleaned_token = token.strip()
    record = find_appointment_request_by_token(cleaned_token)
    if not record:
        return HTMLResponse(
            content=render_response_page(
                status_label="Link not recognised",
                reference_number="",
                facility_name="",
                message="This response link is not valid or has been replaced. Please reply directly to the patient by email.",
            ),
            status_code=status.HTTP_404_NOT_FOUND,
        )

    current_status = str(record.get("status", ""))
    if current_status not in {
        AppointmentStatus.PENDING_FACILITY_RESPONSE.value,
        AppointmentStatus.NEEDS_MORE_INFO.value,
    }:
        return _render_status_page(
            title_status=current_status.replace("_", " ").title() or "Already recorded",
            message=(
                "We have already recorded a response for this appointment request. "
                "If you need to change it, please reply to the patient directly by email."
            ),
            record=record,
        )

    return HTMLResponse(
        content=render_confirm_page(
            token=cleaned_token,
            action=action.value,
            reference_number=str(record.get("reference_number", "")),
            facility_name=str(record.get("facility_name", "")),
        )
    )


@router.post("/respond", response_class=HTMLResponse)
def respond_to_appointment_request(
    token: str = Form(..., min_length=8, max_length=200),
    action: AppointmentRespondAction = Form(...),
):
    record = find_appointment_request_by_token(token.strip())
    if not record:
        return HTMLResponse(
            content=render_response_page(
                status_label="Link not recognised",
                reference_number="",
                facility_name="",
                message="This response link is not valid or has been replaced. Please reply directly to the patient by email.",
            ),
            status_code=status.HTTP_404_NOT_FOUND,
        )

    new_status = ACTION_TO_STATUS[action.value]
    current_status = str(record.get("status", ""))
    if current_status not in {
        AppointmentStatus.PENDING_FACILITY_RESPONSE.value,
        AppointmentStatus.NEEDS_MORE_INFO.value,
    }:
        return _render_status_page(
            title_status=current_status.replace("_", " ").title() or "Already recorded",
            message=(
                "We have already recorded a response for this appointment request. "
                "If you need to change it, please reply to the patient directly by email."
            ),
            record=record,
        )

    updated = update_appointment_request(
        record["id"],
        {
            "status": new_status,
            "responded_at": datetime.now(timezone.utc),
            "status_reason": (
                "Confirmed by facility"
                if new_status == AppointmentStatus.CONFIRMED.value
                else "Declined by facility"
                if new_status == AppointmentStatus.DECLINED.value
                else "Facility requested more information"
            ),
        },
    )

    if new_status == AppointmentStatus.CONFIRMED.value:
        message = (
            "Thank you. The appointment is marked as confirmed and the patient will be notified in their app."
        )
        title = "Confirmed"
    elif new_status == AppointmentStatus.DECLINED.value:
        message = (
            "Thank you. The appointment has been marked declined and the patient will be notified in their app."
        )
        title = "Declined"
    else:
        message = (
            "Thank you. We have flagged this request as needing more information. "
            "Please reply to the patient directly by email."
        )
        title = "Needs more info"

    return _render_status_page(title_status=title, message=message, record=updated or record)
