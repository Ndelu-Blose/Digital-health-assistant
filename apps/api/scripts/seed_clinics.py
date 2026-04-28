from uuid import uuid4

from sqlalchemy import select

from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models.clinic import Clinic

SEED_CLINICS = [
    {"name": "Groote Schuur Hospital", "type": "Hospital", "province": "Western Cape", "city": "Cape Town", "address": "Main Road, Observatory, Cape Town", "phone": "+27 21 404 9111", "email": "info@gsh.gov.za", "latitude": -33.9406, "longitude": 18.4631, "services": "Emergency, Surgery, Specialist care", "opening_hours": "24 hours"},
    {"name": "Charlotte Maxeke Johannesburg Academic Hospital", "type": "Hospital", "province": "Gauteng", "city": "Johannesburg", "address": "17 Jubilee Road, Parktown, Johannesburg", "phone": "+27 11 488 4911", "email": "info@cmjah.co.za", "latitude": -26.1828, "longitude": 28.0398, "services": "Emergency, Internal medicine, Trauma", "opening_hours": "24 hours"},
    {"name": "King Edward VIII Hospital", "type": "Hospital", "province": "KwaZulu-Natal", "city": "Durban", "address": "Sydney Road, Congella, Durban", "phone": "+27 31 360 3000", "email": "info@keh.gov.za", "latitude": -29.8735, "longitude": 30.9932, "services": "Emergency, Specialist clinics", "opening_hours": "24 hours"},
    {"name": "Hillbrow Community Health Centre", "type": "Clinic", "province": "Gauteng", "city": "Johannesburg", "address": "Hillbrow, Johannesburg", "phone": "+27 11 725 4000", "email": None, "latitude": -26.1929, "longitude": 28.0473, "services": "Primary care, HIV care, Immunisation", "opening_hours": "Mon-Fri 07:00-16:00"},
    {"name": "Ubuntu Student Health Clinic", "type": "Student Clinic", "province": "Western Cape", "city": "Cape Town", "address": "University Campus Health Centre, Rondebosch", "phone": "+27 21 650 1010", "email": "studenthealth@university.ac.za", "latitude": -33.9577, "longitude": 18.4607, "services": "Student primary care, Mental wellness", "opening_hours": "Mon-Fri 08:00-17:00"},
    {"name": "Wits Campus Health and Wellness Centre", "type": "Student Clinic", "province": "Gauteng", "city": "Johannesburg", "address": "Wits University, Braamfontein", "phone": "+27 11 717 9111", "email": "campushealth@wits.ac.za", "latitude": -26.1929, "longitude": 28.0305, "services": "Student health, Counselling, Sexual health", "opening_hours": "Mon-Fri 08:00-16:30"},
    {"name": "Clicks Pharmacy Gateway", "type": "Pharmacy", "province": "KwaZulu-Natal", "city": "Durban", "address": "Gateway Theatre of Shopping, Umhlanga", "phone": "+27 31 566 2000", "email": None, "latitude": -29.7264, "longitude": 31.0684, "services": "Medication dispensing, Vaccination", "opening_hours": "Daily 08:00-20:00"},
    {"name": "Dis-Chem Sandton City", "type": "Pharmacy", "province": "Gauteng", "city": "Johannesburg", "address": "Sandton City, Sandton", "phone": "+27 11 217 6000", "email": None, "latitude": -26.1076, "longitude": 28.0567, "services": "Medication, Clinic nurse, Wellness checks", "opening_hours": "Daily 08:00-20:00"},
    {"name": "Green Point Community Clinic", "type": "Clinic", "province": "Western Cape", "city": "Cape Town", "address": "Somerset Road, Green Point", "phone": "+27 21 417 4401", "email": None, "latitude": -33.9076, "longitude": 18.4041, "services": "Primary care, Family planning", "opening_hours": "Mon-Fri 07:30-16:00"},
    {"name": "Port Elizabeth Provincial Hospital", "type": "Hospital", "province": "Eastern Cape", "city": "Gqeberha", "address": "Govan Mbeki Avenue, Gqeberha", "phone": "+27 41 392 6111", "email": "info@peph.gov.za", "latitude": -33.9649, "longitude": 25.6022, "services": "Emergency, Paediatrics, Surgical", "opening_hours": "24 hours"},
    {"name": "Bloemfontein City Clinic", "type": "Clinic", "province": "Free State", "city": "Bloemfontein", "address": "Nelson Mandela Drive, Bloemfontein", "phone": "+27 51 405 3111", "email": None, "latitude": -29.1211, "longitude": 26.2140, "services": "Primary care, Chronic meds", "opening_hours": "Mon-Fri 07:00-15:30"},
    {"name": "Pretoria Central Student Clinic", "type": "Student Clinic", "province": "Gauteng", "city": "Pretoria", "address": "Hatfield Campus Wellness Centre", "phone": "+27 12 420 2310", "email": "wellness@campus.ac.za", "latitude": -25.7542, "longitude": 28.2311, "services": "Student consultations, Basic lab checks", "opening_hours": "Mon-Fri 08:00-17:00"},
]


def run_seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.execute(select(Clinic)).scalars().all()
        if existing:
            print("Clinics already seeded.")
            return
        for row in SEED_CLINICS:
            db.add(Clinic(id=str(uuid4()), **row))
        db.commit()
        print(f"Seeded {len(SEED_CLINICS)} clinics.")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
