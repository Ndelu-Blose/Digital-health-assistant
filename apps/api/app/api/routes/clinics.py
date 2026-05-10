from fastapi import APIRouter, HTTPException, Query, status

from app.schemas.clinics import ClinicResponse
from app.services.firestore_repositories import get_clinic, list_clinics as list_clinics_repo

router = APIRouter(prefix="/clinics", tags=["clinics"])


@router.get("", response_model=list[ClinicResponse])
def list_clinics(
    search: str | None = Query(default=None),
    city: str | None = Query(default=None),
    type: str | None = Query(default=None),
):
    rows = list_clinics_repo(search=search, city=city, clinic_type=type)
    return [ClinicResponse(**row) for row in rows]


@router.get("/{clinic_id}", response_model=ClinicResponse)
def clinic_details(clinic_id: str):
    clinic = get_clinic(clinic_id)
    if not clinic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinic not found")
    return ClinicResponse(**clinic)
