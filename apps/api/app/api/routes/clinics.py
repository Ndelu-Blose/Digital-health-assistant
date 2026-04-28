from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.clinic import Clinic
from app.schemas.clinics import ClinicResponse

router = APIRouter(prefix="/clinics", tags=["clinics"])


@router.get("", response_model=list[ClinicResponse])
def list_clinics(
    search: str | None = Query(default=None),
    city: str | None = Query(default=None),
    type: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(Clinic)
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Clinic.name.ilike(term),
                Clinic.city.ilike(term),
                Clinic.address.ilike(term),
                Clinic.services.ilike(term),
            )
        )
    if city:
        stmt = stmt.where(Clinic.city.ilike(city.strip()))
    if type:
        stmt = stmt.where(Clinic.type.ilike(type.strip()))
    stmt = stmt.order_by(Clinic.name.asc())
    rows = db.execute(stmt).scalars().all()
    return [ClinicResponse.model_validate(row, from_attributes=True) for row in rows]


@router.get("/{clinic_id}", response_model=ClinicResponse)
def get_clinic(clinic_id: str, db: Session = Depends(get_db)):
    clinic = db.execute(select(Clinic).where(Clinic.id == clinic_id)).scalar_one_or_none()
    if not clinic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinic not found")
    return ClinicResponse.model_validate(clinic, from_attributes=True)
