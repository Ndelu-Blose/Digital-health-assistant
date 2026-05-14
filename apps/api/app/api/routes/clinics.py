from fastapi import APIRouter, HTTPException, Query, status

from app.schemas.clinics import ClinicResponse, NearbyHealthcareResponse
from app.services.firestore_repositories import (
    get_clinic,
    list_clinics as list_clinics_repo,
    list_healthcare_nearby,
)

router = APIRouter(prefix="/clinics", tags=["clinics"])
healthcare_router = APIRouter(prefix="/healthcare", tags=["healthcare"])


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


@healthcare_router.get("/nearby", response_model=NearbyHealthcareResponse)
def healthcare_nearby(
    lat: float = Query(...),
    lng: float = Query(...),
    radius_km: float = Query(default=15.0, ge=0.5, le=100.0),
    category: str = Query(default="all"),
    urgency: str = Query(default="normal"),
    open_now: bool = Query(default=False),
):
    return list_healthcare_nearby(
        lat=lat,
        lng=lng,
        radius_km=radius_km,
        category=category,
        urgency=urgency,
        open_now=open_now,
    )
