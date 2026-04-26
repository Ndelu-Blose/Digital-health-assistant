from uuid import uuid4

from sqlalchemy import select

from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models.health_tip import HealthTip

SEED_TIPS = [
    {
        "title": "Hydration first",
        "content": "Start your day with water and keep sipping through the day to stay hydrated.",
        "category": "Preventive care",
        "language": "English",
        "featured": True,
    },
    {
        "title": "Balanced student meals",
        "content": "Aim for a plate with vegetables, protein, and whole grains whenever possible.",
        "category": "Nutrition",
        "language": "English",
        "featured": False,
    },
    {
        "title": "Move for 20 minutes",
        "content": "A brisk walk, light jog, or stretching helps improve mood and energy.",
        "category": "Exercise",
        "language": "English",
        "featured": False,
    },
    {
        "title": "Protect your sleep",
        "content": "Try to keep a consistent sleep schedule and reduce screen time before bed.",
        "category": "Mental wellness",
        "language": "English",
        "featured": False,
    },
    {
        "title": "Wash hands often",
        "content": "Wash your hands before meals and after public transport or crowded spaces.",
        "category": "Hygiene",
        "language": "English",
        "featured": False,
    },
    {
        "title": "Medication safety check",
        "content": "Always follow label instructions and ask a pharmacist when unsure.",
        "category": "Medication safety",
        "language": "English",
        "featured": False,
    },
]


def run_seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing_count = len(db.execute(select(HealthTip)).scalars().all())
        if existing_count > 0:
            print("Health tips already seeded.")
            return
        for tip in SEED_TIPS:
            db.add(HealthTip(id=str(uuid4()), **tip))
        db.commit()
        print(f"Seeded {len(SEED_TIPS)} health tips.")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
