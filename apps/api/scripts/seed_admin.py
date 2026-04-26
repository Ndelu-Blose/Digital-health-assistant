from uuid import uuid4

from sqlalchemy import select

from app.core.config import settings
from app.core.security import get_password_hash
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models.user import User, UserRole


def run_seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.execute(
            select(User).where(User.email == settings.seed_admin_email.lower().strip())
        ).scalar_one_or_none()
        if existing:
            print("Admin already exists.")
            return
        admin = User(
            id=str(uuid4()),
            name=settings.seed_admin_name,
            email=settings.seed_admin_email.lower().strip(),
            password_hash=get_password_hash(settings.seed_admin_password),
            role=UserRole.ADMIN,
        )
        db.add(admin)
        db.commit()
        print("Admin user seeded successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
