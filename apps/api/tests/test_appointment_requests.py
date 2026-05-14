import pytest

from app.services import appointment_email_workflow as workflow_module
from app.services.appointment_email_workflow import (
    generate_reference_number,
    generate_response_token,
)
from app.services.email_service import EmailSendResult
from app.services.firestore_store import FirestoreStore, now_utc
from app.services.rate_limit import reset_rate_limiter


@pytest.fixture(autouse=True)
def _reset_rate_limiter_between_tests():
    reset_rate_limiter()
    yield
    reset_rate_limiter()


def register_and_login(client, email: str):
    client.post(
        "/auth/register",
        json={"name": "Request User", "email": email, "password": "StrongPass123!"},
    )
    login = client.post("/auth/login", json={"email": email, "password": "StrongPass123!"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def seed_facility(*, with_email: bool = True, accepts: bool = True, collection: str = "clinics") -> str:
    store = FirestoreStore()
    target = getattr(store, collection)
    payload = {
        "name": "Email Booking Clinic",
        "type": "Clinic",
        "province": "KwaZulu-Natal",
        "city": "Durban",
        "address": "1 Wellness Way",
        "phone": "+27 31 000 0000",
        "email": "booking@clinic.test" if with_email else None,
        "booking_email": "appointments@clinic.test" if with_email else None,
        "accepts_email_booking": accepts,
        "latitude": -29.85,
        "longitude": 31.02,
        "services": "General care",
        "opening_hours": "Mon-Fri 08:00-17:00",
        "created_at": now_utc(),
        "updated_at": now_utc(),
    }
    facility = store.add(target, payload)
    return facility["id"]


def submit_request(client, headers, facility_id: str, **overrides):
    body = {
        "facility_id": facility_id,
        "preferred_date": "2099-05-01",
        "preferred_time": "10:00",
        "reason": "Follow-up consultation",
        "user_email": "patient@example.com",
        "phone": "+27821234567",
        "urgency": "routine",
        "notes": "I would prefer the morning if possible.",
    }
    body.update(overrides)
    return client.post("/appointments/request", headers=headers, json=body)


def test_reference_number_and_token_are_unique_ish():
    refs = {generate_reference_number() for _ in range(50)}
    tokens = {generate_response_token() for _ in range(50)}
    assert len(refs) >= 45
    assert len(tokens) == 50


def test_create_appointment_request_success(client, caplog):
    headers = register_and_login(client, "request-create@example.com")
    facility_id = seed_facility()
    with caplog.at_level("INFO"):
        response = submit_request(client, headers, facility_id)
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["status"] == "pending_facility_response"
    assert data["facility_id"] == facility_id
    assert data["facility_collection"] == "clinics"
    assert data["reference_number"].startswith("DHA-")
    assert data["urgency"] == "routine"
    facility_logs = [
        message
        for message in caplog.messages
        if "[email:console]" in message and "appointments@clinic.test" in message
    ]
    assert facility_logs, "Expected console email provider log for facility"
    user_logs = [
        message
        for message in caplog.messages
        if "[email:console]" in message and "patient@example.com" in message
    ]
    assert user_logs, "Expected console email provider log for user"


def test_create_request_rejects_unknown_facility(client):
    headers = register_and_login(client, "request-unknown@example.com")
    response = submit_request(client, headers, "does-not-exist")
    assert response.status_code == 400
    assert response.json()["detail"] == "Facility not found"


def test_create_request_rejects_facility_without_email(client):
    headers = register_and_login(client, "request-noemail@example.com")
    facility_id = seed_facility(with_email=False)
    response = submit_request(client, headers, facility_id)
    assert response.status_code == 400


def test_create_request_rejects_facility_when_accepts_email_booking_false(client):
    headers = register_and_login(client, "request-disabled@example.com")
    facility_id = seed_facility(with_email=True, accepts=False)
    response = submit_request(client, headers, facility_id)
    assert response.status_code == 400


def test_create_request_rejects_past_datetime(client):
    headers = register_and_login(client, "request-past@example.com")
    facility_id = seed_facility()
    response = submit_request(client, headers, facility_id, preferred_date="2000-01-01")
    assert response.status_code == 400


def test_list_my_requests(client):
    headers = register_and_login(client, "request-list@example.com")
    facility_id = seed_facility()
    submit_request(client, headers, facility_id)
    response = client.get("/appointments/requests", headers=headers)
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 1
    assert rows[0]["status"] == "pending_facility_response"


def test_cancel_pending_request(client):
    headers = register_and_login(client, "request-cancel@example.com")
    facility_id = seed_facility()
    created = submit_request(client, headers, facility_id).json()
    response = client.patch(f"/appointments/requests/{created['id']}/cancel", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_cancel_other_user_returns_404(client):
    user_a = register_and_login(client, "request-a@example.com")
    user_b = register_and_login(client, "request-b@example.com")
    facility_id = seed_facility()
    created = submit_request(client, user_a, facility_id).json()
    response = client.patch(f"/appointments/requests/{created['id']}/cancel", headers=user_b)
    assert response.status_code == 404


def test_respond_endpoint_get_is_preview_only(client):
    """GET must NOT mutate state; link prefetchers must not be able to confirm appointments."""
    headers = register_and_login(client, "request-respond-preview@example.com")
    facility_id = seed_facility()
    created = submit_request(client, headers, facility_id).json()
    request_id = created["id"]

    store = FirestoreStore()
    record = store.get(store.appointment_requests, request_id)
    assert record is not None
    token = record["response_token"]

    preview = client.get(
        "/appointments/respond",
        params={"token": token, "action": "confirm"},
    )
    assert preview.status_code == 200
    assert 'method="post"' in preview.text.lower()
    assert 'name="token"' in preview.text.lower()

    listing = client.get("/appointments/requests", headers=headers).json()
    assert listing[0]["status"] == "pending_facility_response"


def test_respond_endpoint_post_confirms_and_is_idempotent(client):
    headers = register_and_login(client, "request-respond@example.com")
    facility_id = seed_facility()
    created = submit_request(client, headers, facility_id).json()
    request_id = created["id"]

    store = FirestoreStore()
    record = store.get(store.appointment_requests, request_id)
    assert record is not None
    token = record["response_token"]

    confirm = client.post(
        "/appointments/respond",
        data={"token": token, "action": "confirm"},
    )
    assert confirm.status_code == 200
    assert "Confirmed" in confirm.text

    listing = client.get("/appointments/requests", headers=headers).json()
    assert listing[0]["status"] == "confirmed"

    repeat = client.post(
        "/appointments/respond",
        data={"token": token, "action": "decline"},
    )
    assert repeat.status_code == 200
    assert "already recorded" in repeat.text.lower()
    listing_after = client.get("/appointments/requests", headers=headers).json()
    assert listing_after[0]["status"] == "confirmed"


def test_respond_endpoint_rejects_unknown_token(client):
    response = client.post(
        "/appointments/respond",
        data={"token": "abcdefghijklmnop", "action": "confirm"},
    )
    assert response.status_code == 404
    assert "not valid" in response.text.lower()


def test_respond_endpoint_validates_action(client):
    response = client.post(
        "/appointments/respond",
        data={"token": "abcdefghijklmnop", "action": "explode"},
    )
    assert response.status_code == 422


def test_create_request_rejects_invalid_payload(client):
    """Pydantic should reject bad date, bad email, missing required fields, oversized strings."""
    headers = register_and_login(client, "request-invalid@example.com")
    facility_id = seed_facility()

    bad_date = client.post(
        "/appointments/request",
        headers=headers,
        json={
            "facility_id": facility_id,
            "preferred_date": "not-a-date",
            "preferred_time": "10:00",
            "reason": "ok",
            "user_email": "patient@example.com",
        },
    )
    assert bad_date.status_code == 422

    bad_email = client.post(
        "/appointments/request",
        headers=headers,
        json={
            "facility_id": facility_id,
            "preferred_date": "2099-05-01",
            "preferred_time": "10:00",
            "reason": "ok",
            "user_email": "not-an-email",
        },
    )
    assert bad_email.status_code == 422

    missing_reason = client.post(
        "/appointments/request",
        headers=headers,
        json={
            "facility_id": facility_id,
            "preferred_date": "2099-05-01",
            "preferred_time": "10:00",
            "user_email": "patient@example.com",
        },
    )
    assert missing_reason.status_code == 422


def test_create_request_handles_email_send_failure(client, monkeypatch):
    """A provider failure must NOT crash the endpoint or lose the request."""
    captured: list[dict] = []

    def fake_send(**kwargs):
        captured.append(kwargs)
        return EmailSendResult(ok=False, provider="test", error="simulated SMTP outage")

    monkeypatch.setattr(workflow_module, "send_email", fake_send)
    headers = register_and_login(client, "request-emailfail@example.com")
    facility_id = seed_facility()
    response = submit_request(client, headers, facility_id)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "pending_facility_response"
    assert body["reference_number"].startswith("DHA-")
    assert captured, "send_email should have been attempted even though it failed"


def test_create_request_per_facility_rate_limit(client):
    """A second request to the same facility within the window is rejected with 429."""
    headers = register_and_login(client, "request-ratelimit@example.com")
    facility_id = seed_facility()
    first = submit_request(client, headers, facility_id)
    assert first.status_code == 201
    second = submit_request(client, headers, facility_id, preferred_time="11:00")
    assert second.status_code == 429
    assert "Retry-After" in second.headers
    assert "wait" in second.json()["detail"].lower() or "again" in second.json()["detail"].lower()


def test_timeline_marks_symptom_when_follow_up_request_sent(client):
    headers = register_and_login(client, "timeline-followup@example.com")
    facility_id = seed_facility()
    sym = client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["Headache"], "duration": "today", "severity": "mild"},
    )
    assert sym.status_code == 200
    check_id = sym.json()["id"]
    req = submit_request(client, headers, facility_id, symptom_check_id=check_id)
    assert req.status_code == 201
    assert req.json().get("symptom_check_id") == check_id
    tl = client.get("/timeline", headers=headers)
    assert tl.status_code == 200
    symptom_items = [i for i in tl.json()["items"] if i["event_type"] == "symptom_checked"]
    assert symptom_items
    assert symptom_items[0]["metadata"].get("symptom_check_id") == check_id
    assert symptom_items[0]["metadata"].get("booked_follow_up") is True
