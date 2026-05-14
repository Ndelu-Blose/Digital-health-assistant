from uuid import uuid4

from app.core.config import settings
from app.core.security import get_password_hash
from app.services.firestore_store import FirestoreStore, now_utc


def run_seed() -> None:
    store = FirestoreStore()
    email = settings.seed_admin_email.lower().strip()
    existing = store.query_eq(store.users, "email", email, limit=1)
    if existing:
        print("Admin already exists.")
        return
    store.add(
        store.users,
        {
            "name": settings.seed_admin_name,
            "email": email,
            "password_hash": get_password_hash(settings.seed_admin_password),
            "role": "admin",
            "created_at": now_utc(),
            "updated_at": now_utc(),
        },
        doc_id=str(uuid4()),
    )
    print("Admin user seeded successfully.")


if __name__ == "__main__":
    run_seed()
