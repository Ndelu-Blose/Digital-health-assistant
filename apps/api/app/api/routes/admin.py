from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import require_admin
from app.schemas.appointments import AppointmentStatusUpdateRequest
from app.services.firestore_repositories import admin_counts
from app.services.firestore_store import FirestoreStore, now_utc

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/dashboard")
def admin_dashboard(_=Depends(require_admin)):
    stats = admin_counts()
    recent = stats["recent_appointments"]
    return {
        "total_users": stats["total_users"],
        "total_clinics": stats["total_clinics"],
        "total_tips": stats["total_tips"],
        "total_appointments": stats["total_appointments"],
        "pending_appointments": stats["pending_appointments"],
        "recent_appointments": [
            {
                "id": row["id"],
                "clinic_name": row.get("clinic_name"),
                "status": row.get("status"),
                "preferred_date": row.get("preferred_date"),
                "preferred_time": row.get("preferred_time"),
            }
            for row in recent
        ],
    }


@router.get("/appointments")
def list_admin_appointments(_=Depends(require_admin)):
    store = FirestoreStore()
    rows = store.query_all(store.appointments, order_by="created_at", desc=True)
    return [
        {
            "id": row["id"],
            "user_id": row.get("user_id"),
            "clinic_name": row.get("clinic_name"),
            "status": row.get("status"),
            "reason": row.get("reason"),
            "preferred_date": row.get("preferred_date"),
            "preferred_time": row.get("preferred_time"),
        }
        for row in rows
    ]


@router.patch("/appointments/{appointment_id}/status")
def update_admin_appointment_status(
    appointment_id: str,
    payload: AppointmentStatusUpdateRequest,
    _=Depends(require_admin),
):
    store = FirestoreStore()
    appointment = store.get(store.appointments, appointment_id)
    if not appointment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
    appointment["status"] = payload.status.lower()
    appointment["updated_at"] = now_utc()
    store.set(store.appointments, appointment_id, appointment)
    return {"id": appointment["id"], "status": appointment["status"]}


@router.post("/clinics")
def create_clinic(payload: dict, _=Depends(require_admin)):
    store = FirestoreStore()
    row = store.add(store.clinics, {"created_at": now_utc(), "updated_at": now_utc(), **payload}, doc_id=str(uuid4()))
    return {"id": row["id"]}


@router.patch("/clinics/{clinic_id}")
def update_clinic(clinic_id: str, payload: dict, _=Depends(require_admin)):
    store = FirestoreStore()
    clinic = store.get(store.clinics, clinic_id)
    if not clinic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinic not found")
    clinic.update(payload)
    clinic["updated_at"] = now_utc()
    store.set(store.clinics, clinic_id, clinic)
    return {"updated": True}


@router.delete("/clinics/{clinic_id}")
def delete_clinic(clinic_id: str, _=Depends(require_admin)):
    store = FirestoreStore()
    clinic = store.get(store.clinics, clinic_id)
    if not clinic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinic not found")
    linked = store.query_eq(store.appointments, "clinic_id", clinic_id, limit=1)
    if linked:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Clinic has appointments")
    store.delete(store.clinics, clinic_id)
    return {"deleted": True}


@router.post("/tips")
def create_tip(payload: dict, _=Depends(require_admin)):
    store = FirestoreStore()
    tip = store.add(store.tips, {"created_at": now_utc(), **payload}, doc_id=str(uuid4()))
    return {"id": tip["id"]}


@router.patch("/tips/{tip_id}")
def update_tip(tip_id: str, payload: dict, _=Depends(require_admin)):
    store = FirestoreStore()
    tip = store.get(store.tips, tip_id)
    if not tip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Health tip not found")
    tip.update(payload)
    tip["updated_at"] = now_utc()
    store.set(store.tips, tip_id, tip)
    return {"updated": True}


@router.delete("/tips/{tip_id}")
def delete_tip(tip_id: str, _=Depends(require_admin)):
    store = FirestoreStore()
    tip = store.get(store.tips, tip_id)
    if not tip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Health tip not found")
    store.delete(store.tips, tip_id)
    return {"deleted": True}
