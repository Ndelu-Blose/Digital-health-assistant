from uuid import uuid4

from app.db.session import SessionLocal
from app.models.clinic import Clinic


def seed_clinic(name: str, city: str, type_value: str):
    db = SessionLocal()
    try:
        clinic = Clinic(
            id=str(uuid4()),
            name=name,
            type=type_value,
            province="Gauteng",
            city=city,
            address="123 Main Road",
            phone="+27 11 000 0000",
            email="clinic@example.com",
            latitude=-26.0,
            longitude=28.0,
            services="Primary care",
            opening_hours="Mon-Fri 08:00-17:00",
        )
        db.add(clinic)
        db.commit()
        db.refresh(clinic)
        return clinic.id
    finally:
        db.close()


def test_clinic_listing(client):
    seed_clinic("Alpha Clinic", "Johannesburg", "Clinic")
    seed_clinic("Beta Pharmacy", "Durban", "Pharmacy")
    response = client.get("/clinics")
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) >= 2
    assert {row["name"] for row in rows}.issuperset({"Alpha Clinic", "Beta Pharmacy"})


def test_clinic_detail(client):
    clinic_id = seed_clinic("Detail Clinic", "Pretoria", "Clinic")
    response = client.get(f"/clinics/{clinic_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == clinic_id
    assert data["city"] == "Pretoria"


def test_clinic_search_filter(client):
    seed_clinic("Durban City Hospital", "Durban", "Hospital")
    seed_clinic("Cape Community Clinic", "Cape Town", "Clinic")
    response = client.get("/clinics", params={"search": "Durban"})
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) >= 1
    assert all("durban" in (f'{row["name"]} {row["city"]} {row["address"]} {row["services"]}').lower() for row in rows)


def test_clinic_city_type_filter(client):
    seed_clinic("A One", "Johannesburg", "Clinic")
    seed_clinic("A Two", "Johannesburg", "Hospital")
    seed_clinic("A Three", "Durban", "Clinic")
    response = client.get("/clinics", params={"city": "Johannesburg", "type": "Clinic"})
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 1
    assert rows[0]["name"] == "A One"


def test_clinic_invalid_id(client):
    response = client.get("/clinics/does-not-exist")
    assert response.status_code == 404
