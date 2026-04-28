from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.appointment import Appointment, AppointmentStatus
from app.models.clinic import Clinic
from app.models.health_tip import HealthTip
from app.models.user import User
from app.schemas.appointments import AppointmentStatusUpdateRequest

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/dashboard")
def admin_dashboard(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    total_users = db.execute(select(func.count(User.id))).scalar_one()
    total_clinics = db.execute(select(func.count(Clinic.id))).scalar_one()
    total_tips = db.execute(select(func.count(HealthTip.id))).scalar_one()
    total_appointments = db.execute(select(func.count(Appointment.id))).scalar_one()
    pending_appointments = db.execute(
        select(func.count(Appointment.id)).where(Appointment.status == AppointmentStatus.PENDING)
    ).scalar_one()
    recent = db.execute(select(Appointment).order_by(Appointment.created_at.desc()).limit(5)).scalars().all()
    return {
        "total_users": total_users,
        "total_clinics": total_clinics,
        "total_tips": total_tips,
        "total_appointments": total_appointments,
        "pending_appointments": pending_appointments,
        "recent_appointments": [
            {
                "id": row.id,
                "clinic_name": row.clinic_name,
                "status": row.status.value,
                "preferred_date": row.preferred_date,
                "preferred_time": row.preferred_time,
            }
            for row in recent
        ],
    }


@router.get("/appointments")
def list_admin_appointments(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(Appointment).order_by(Appointment.created_at.desc())).scalars().all()
    return [
        {
            "id": row.id,
            "user_id": row.user_id,
            "clinic_name": row.clinic_name,
            "status": row.status.value,
            "reason": row.reason,
            "preferred_date": row.preferred_date,
            "preferred_time": row.preferred_time,
        }
        for row in rows
    ]


@router.patch("/appointments/{appointment_id}/status")
def update_admin_appointment_status(
    appointment_id: str,
    payload: AppointmentStatusUpdateRequest,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    appointment = db.execute(select(Appointment).where(Appointment.id == appointment_id)).scalar_one_or_none()
    if not appointment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
    try:
        appointment.status = AppointmentStatus(payload.status)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid status") from exc
    db.add(appointment)
    db.commit()
    db.refresh(appointment)
    return {"id": appointment.id, "status": appointment.status.value}


@router.post("/clinics")
def create_clinic(payload: dict, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    clinic = Clinic(id=str(uuid4()), **payload)
    db.add(clinic)
    db.commit()
    db.refresh(clinic)
    return {"id": clinic.id}


@router.patch("/clinics/{clinic_id}")
def update_clinic(clinic_id: str, payload: dict, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    clinic = db.execute(select(Clinic).where(Clinic.id == clinic_id)).scalar_one_or_none()
    if not clinic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinic not found")
    for key, value in payload.items():
        if hasattr(clinic, key):
            setattr(clinic, key, value)
    db.add(clinic)
    db.commit()
    return {"updated": True}


@router.delete("/clinics/{clinic_id}")
def delete_clinic(clinic_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    clinic = db.execute(select(Clinic).where(Clinic.id == clinic_id)).scalar_one_or_none()
    if not clinic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinic not found")
    linked = db.execute(select(Appointment).where(Appointment.clinic_id == clinic_id).limit(1)).scalar_one_or_none()
    if linked:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Clinic has appointments")
    db.delete(clinic)
    db.commit()
    return {"deleted": True}


@router.post("/tips")
def create_tip(payload: dict, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    tip = HealthTip(id=str(uuid4()), **payload)
    db.add(tip)
    db.commit()
    db.refresh(tip)
    return {"id": tip.id}


@router.patch("/tips/{tip_id}")
def update_tip(tip_id: str, payload: dict, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    tip = db.execute(select(HealthTip).where(HealthTip.id == tip_id)).scalar_one_or_none()
    if not tip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Health tip not found")
    for key, value in payload.items():
        if hasattr(tip, key):
            setattr(tip, key, value)
    db.add(tip)
    db.commit()
    return {"updated": True}


@router.delete("/tips/{tip_id}")
def delete_tip(tip_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    tip = db.execute(select(HealthTip).where(HealthTip.id == tip_id)).scalar_one_or_none()
    if not tip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Health tip not found")
    db.delete(tip)
    db.commit()
    return {"deleted": True}
