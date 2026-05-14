from uuid import uuid4

from app.core.security import create_access_token, get_password_hash, verify_password
from app.schemas.auth import AuthResponse, UserResponse
from app.services.firestore_store import FirestoreStore, now_utc


def get_user_by_email(email: str) -> dict | None:
    store = FirestoreStore()
    normalized = email.lower().strip()
    rows = store.query_eq(store.users, "email", normalized, limit=1)
    return rows[0] if rows else None


def register_user(name: str, email: str, password: str, expires_days: int) -> AuthResponse:
    normalized_email = email.lower().strip()
    store = FirestoreStore()
    existing = get_user_by_email(normalized_email)
    if existing:
        raise ValueError("Email already exists")

    user_id = str(uuid4())
    created_at = now_utc()
    user = store.set(
        store.users,
        user_id,
        {
            "name": name.strip(),
            "email": normalized_email,
            "password_hash": get_password_hash(password),
            "role": "user",
            "created_at": created_at,
            "updated_at": created_at,
        },
        merge=False,
    )
    token = create_access_token(user_id)
    return AuthResponse(
        access_token=token,
        expires_in_days=expires_days,
        user=UserResponse(
            id=user_id,
            name=user["name"],
            email=user["email"],
            role=user["role"],
            created_at=user["created_at"],
        ),
    )


def login_user(email: str, password: str, expires_days: int) -> AuthResponse:
    user = get_user_by_email(email)
    if not user or not verify_password(password, user.get("password_hash", "")):
        raise ValueError("Invalid credentials")
    token = create_access_token(user["id"])
    return AuthResponse(
        access_token=token,
        expires_in_days=expires_days,
        user=UserResponse(
            id=user["id"],
            name=user["name"],
            email=user["email"],
            role=user.get("role", "user"),
            created_at=user["created_at"],
        ),
    )
