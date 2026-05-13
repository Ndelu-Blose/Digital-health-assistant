from __future__ import annotations

import html
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlencode

from app.core.config import settings
from app.services.email_service import EmailSendResult, send_email

logger = logging.getLogger(__name__)

ACTION_CONFIRM = "confirm"
ACTION_DECLINE = "decline"
ACTION_NEEDS_INFO = "needs_more_info"
ACTIONS = (ACTION_CONFIRM, ACTION_DECLINE, ACTION_NEEDS_INFO)

ACTION_TO_STATUS = {
    ACTION_CONFIRM: "confirmed",
    ACTION_DECLINE: "declined",
    ACTION_NEEDS_INFO: "needs_more_info",
}


@dataclass
class DispatchResult:
    facility_email: EmailSendResult | None
    user_email: EmailSendResult | None


def generate_reference_number(now: datetime | None = None) -> str:
    """Build a human-friendly reference like DHA-260510-AB12CD."""
    moment = now or datetime.now(timezone.utc)
    suffix = secrets.token_hex(3).upper()
    return f"DHA-{moment.strftime('%y%m%d')}-{suffix}"


def generate_response_token() -> str:
    """URL-safe token for the public confirm/decline endpoint."""
    return secrets.token_urlsafe(24)


def _public_base_url() -> str:
    raw = settings.public_app_url.strip() or "http://localhost:8000"
    return raw.rstrip("/")


def build_action_urls(token: str) -> dict[str, str]:
    base = _public_base_url()
    return {
        action: f"{base}/appointments/respond?{urlencode({'token': token, 'action': action})}"
        for action in ACTIONS
    }


def _format_datetime_label(date_str: str, time_str: str) -> str:
    return f"{date_str} at {time_str}"


def build_facility_email(request: dict, action_urls: dict[str, str]) -> tuple[str, str, str]:
    """Return (subject, html, text) for the facility-bound email."""
    facility_name = str(request.get("facility_name", "your facility"))
    user_name = str(request.get("user_name", "")).strip() or "A patient"
    user_email = str(request.get("user_email", "")).strip()
    phone = str(request.get("phone", "")).strip()
    reason = str(request.get("reason", ""))
    urgency = str(request.get("urgency", "routine"))
    notes = str(request.get("notes", "")).strip()
    when = _format_datetime_label(str(request.get("preferred_date", "")), str(request.get("preferred_time", "")))
    reference_number = str(request.get("reference_number", ""))

    subject = f"[{reference_number}] Appointment request for {facility_name}"

    safe = {
        "facility": html.escape(facility_name),
        "user_name": html.escape(user_name),
        "user_email": html.escape(user_email),
        "phone": html.escape(phone) if phone else "",
        "reason": html.escape(reason),
        "urgency": html.escape(urgency),
        "notes": html.escape(notes) if notes else "",
        "when": html.escape(when),
        "reference": html.escape(reference_number),
    }

    notes_block = (
        f"<p style='margin:0 0 12px 0;'><strong>Patient notes:</strong> {safe['notes']}</p>"
        if safe["notes"]
        else ""
    )
    phone_line = f"<li><strong>Phone:</strong> {safe['phone']}</li>" if safe["phone"] else ""

    html_body = f"""
<!doctype html>
<html lang="en">
<body style="font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; color: #1a1a1a; max-width: 600px; margin: 0 auto; padding: 24px;">
  <h2 style="margin-top:0;">New appointment request</h2>
  <p>You have received an appointment request via the Digital Health Assistant.</p>
  <p><strong>Reference:</strong> {safe['reference']}</p>
  <p><strong>Facility:</strong> {safe['facility']}</p>
  <h3 style="margin-bottom:4px;">Patient details</h3>
  <ul style="margin-top:0;">
    <li><strong>Name:</strong> {safe['user_name']}</li>
    <li><strong>Email:</strong> {safe['user_email']}</li>
    {phone_line}
  </ul>
  <h3 style="margin-bottom:4px;">Request details</h3>
  <ul style="margin-top:0;">
    <li><strong>Preferred:</strong> {safe['when']}</li>
    <li><strong>Urgency:</strong> {safe['urgency']}</li>
    <li><strong>Reason:</strong> {safe['reason']}</li>
  </ul>
  {notes_block}
  <p style="margin-top:24px;"><strong>Please respond using one of the buttons below:</strong></p>
  <p>
    <a href="{action_urls[ACTION_CONFIRM]}" style="display:inline-block;background:#16a34a;color:#fff;text-decoration:none;padding:10px 16px;border-radius:6px;margin-right:8px;">Confirm appointment</a>
    <a href="{action_urls[ACTION_DECLINE]}" style="display:inline-block;background:#dc2626;color:#fff;text-decoration:none;padding:10px 16px;border-radius:6px;margin-right:8px;">Decline appointment</a>
    <a href="{action_urls[ACTION_NEEDS_INFO]}" style="display:inline-block;background:#d97706;color:#fff;text-decoration:none;padding:10px 16px;border-radius:6px;">Request more info</a>
  </p>
  <p style="font-size:12px;color:#555;margin-top:24px;">If the buttons don't work, copy and paste these links:<br>
    Confirm: {action_urls[ACTION_CONFIRM]}<br>
    Decline: {action_urls[ACTION_DECLINE]}<br>
    More info: {action_urls[ACTION_NEEDS_INFO]}
  </p>
  <p style="font-size:12px;color:#555;">You can also reply to this email to contact the patient directly.</p>
</body>
</html>
""".strip()

    text_body = (
        f"New appointment request\n"
        f"Reference: {reference_number}\n"
        f"Facility: {facility_name}\n\n"
        f"Patient: {user_name}\n"
        f"Email: {user_email}\n"
        + (f"Phone: {phone}\n" if phone else "")
        + f"\nPreferred: {when}\n"
        f"Urgency: {urgency}\n"
        f"Reason: {reason}\n"
        + (f"Notes: {notes}\n" if notes else "")
        + "\nPlease respond:\n"
        f"  Confirm: {action_urls[ACTION_CONFIRM]}\n"
        f"  Decline: {action_urls[ACTION_DECLINE]}\n"
        f"  Request more info: {action_urls[ACTION_NEEDS_INFO]}\n"
    )

    return subject, html_body, text_body


def build_user_email(request: dict) -> tuple[str, str, str]:
    """Return (subject, html, text) for the user confirmation copy."""
    facility_name = str(request.get("facility_name", "the facility"))
    when = _format_datetime_label(str(request.get("preferred_date", "")), str(request.get("preferred_time", "")))
    reference_number = str(request.get("reference_number", ""))
    reason = str(request.get("reason", ""))

    subject = f"We sent your appointment request to {facility_name} (ref {reference_number})"

    safe = {
        "facility": html.escape(facility_name),
        "when": html.escape(when),
        "reference": html.escape(reference_number),
        "reason": html.escape(reason),
    }

    html_body = f"""
<!doctype html>
<html lang="en">
<body style="font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; color: #1a1a1a; max-width: 600px; margin: 0 auto; padding: 24px;">
  <h2 style="margin-top:0;">Your appointment request was sent</h2>
  <p>We emailed your request to <strong>{safe['facility']}</strong>. They will reply by email to accept, decline, or ask for more information.</p>
  <ul>
    <li><strong>Reference:</strong> {safe['reference']}</li>
    <li><strong>Preferred:</strong> {safe['when']}</li>
    <li><strong>Reason:</strong> {safe['reason']}</li>
  </ul>
  <p style="background:#fff7ed;border-left:4px solid #d97706;padding:12px;border-radius:6px;">
    This is a request, not a confirmation. The appointment is not booked until the facility responds.
    For an emergency, call your local emergency number now or use the in-app emergency guidance.
  </p>
  <p>You can track the status in the Digital Health Assistant app under "My Appointments".</p>
</body>
</html>
""".strip()

    text_body = (
        f"Your appointment request was sent to {facility_name}.\n"
        f"Reference: {reference_number}\n"
        f"Preferred: {when}\n"
        f"Reason: {reason}\n\n"
        "This is a request, not a confirmation. The appointment is not booked until the facility responds.\n"
        "For an emergency, call your local emergency number or use the in-app emergency guidance.\n"
    )

    return subject, html_body, text_body


def dispatch_request_emails(request: dict) -> DispatchResult:
    """Send facility + user copy. Failures are logged and returned, not raised."""
    token = str(request.get("response_token", "")).strip()
    facility_email_addr = str(request.get("facility_email", "")).strip()
    user_email_addr = str(request.get("user_email", "")).strip()
    user_name = str(request.get("user_name", "")).strip() or None

    facility_result: EmailSendResult | None = None
    user_result: EmailSendResult | None = None

    if facility_email_addr and token:
        action_urls = build_action_urls(token)
        subject, html_body, text_body = build_facility_email(request, action_urls)
        facility_result = send_email(
            to=facility_email_addr,
            subject=subject,
            html=html_body,
            text=text_body,
            reply_to=user_email_addr or None,
        )
    else:
        logger.warning(
            "[email_workflow] skipping facility email (missing facility_email or token) ref=%s",
            request.get("reference_number"),
        )

    if user_email_addr:
        subject, html_body, text_body = build_user_email(request)
        user_result = send_email(
            to=user_email_addr,
            subject=subject,
            html=html_body,
            text=text_body,
            reply_to=facility_email_addr or None,
        )

    # Intentionally do NOT log user_name / reason / notes at INFO; those are PII.
    if user_name:
        logger.debug("[email_workflow] user copy queued (name redacted at info level)")

    return DispatchResult(facility_email=facility_result, user_email=user_result)


_ACTION_LABEL = {
    ACTION_CONFIRM: ("Confirm appointment", "#16a34a"),
    ACTION_DECLINE: ("Decline appointment", "#dc2626"),
    ACTION_NEEDS_INFO: ("Request more information", "#d97706"),
}


def render_confirm_page(
    *,
    token: str,
    action: str,
    reference_number: str,
    facility_name: str,
) -> str:
    """Render the GET-side confirmation page.

    The page contains a single POST form. We deliberately render this on GET so
    that link prefetchers (Outlook safelinks, Gmail snippet generators, AV email
    scanners) cannot accidentally mutate state — only the explicit button click
    submits a POST.
    """
    label, colour = _ACTION_LABEL.get(action, ("Submit response", "#0f172a"))
    safe = {
        "token": html.escape(token),
        "action": html.escape(action),
        "label": html.escape(label),
        "ref": html.escape(reference_number),
        "facility": html.escape(facility_name),
    }
    return f"""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Confirm your response</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
</head>
<body style="font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; background:#f8fafc; color:#0f172a; margin:0; padding:48px 16px;">
  <div style="max-width:520px; margin:0 auto; background:#fff; border-radius:12px; padding:32px; box-shadow:0 1px 3px rgba(0,0,0,0.08);">
    <h1 style="margin-top:0; font-size:22px;">Confirm your response</h1>
    <p>You are about to record: <strong>{safe['label']}</strong></p>
    <p style="font-size:13px; color:#475569; margin:4px 0;">Reference: <strong>{safe['ref']}</strong></p>
    <p style="font-size:13px; color:#475569; margin:4px 0 24px;">Facility: {safe['facility']}</p>
    <form method="post" action="/appointments/respond" style="margin:0;">
      <input type="hidden" name="token" value="{safe['token']}">
      <input type="hidden" name="action" value="{safe['action']}">
      <button type="submit" style="display:inline-block;background:{colour};color:#fff;border:none;cursor:pointer;text-decoration:none;padding:12px 18px;border-radius:6px;font-size:15px;">
        {safe['label']}
      </button>
    </form>
    <p style="font-size:12px; color:#64748b; margin-top:24px;">Nothing is recorded until you click the button above.</p>
  </div>
</body>
</html>
""".strip()


def render_response_page(*, status_label: str, reference_number: str, facility_name: str, message: str) -> str:
    """Render the small HTML page the clinic sees after clicking an action link."""
    safe_status = html.escape(status_label)
    safe_ref = html.escape(reference_number)
    safe_facility = html.escape(facility_name)
    safe_message = html.escape(message)
    return f"""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Appointment response recorded</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
</head>
<body style="font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; background:#f8fafc; color:#0f172a; margin:0; padding:48px 16px;">
  <div style="max-width:520px; margin:0 auto; background:#fff; border-radius:12px; padding:32px; box-shadow:0 1px 3px rgba(0,0,0,0.08);">
    <h1 style="margin-top:0; font-size:22px;">Response recorded</h1>
    <p style="font-size:16px;">Status: <strong>{safe_status}</strong></p>
    <p>{safe_message}</p>
    <hr style="border:none; border-top:1px solid #e2e8f0; margin:24px 0;">
    <p style="font-size:13px; color:#475569; margin:0;">Reference: <strong>{safe_ref}</strong></p>
    <p style="font-size:13px; color:#475569; margin:4px 0 0;">Facility: {safe_facility}</p>
    <p style="font-size:12px; color:#64748b; margin-top:24px;">You can close this tab. The patient will be notified inside the Digital Health Assistant app.</p>
  </div>
</body>
</html>
""".strip()
