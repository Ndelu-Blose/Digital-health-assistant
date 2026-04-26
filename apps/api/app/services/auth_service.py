from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, get_password_hash, verify_password
from app.models.user import User, UserRole
from app.schemas.auth import AuthResponse, UserResponse


def get_user_by_email(db: Session, email: str) -> User | None:
    stmt = select(User).where(User.email == email.lower().strip())
    return db.execute(stmt).scalar_one_or_none()


def register_user(db: Session, name: str, email: str, password: str, expires_days: int) -> AuthResponse:
    normalized_email = email.lower().strip()
    existing = get_user_by_email(db, normalized_email)
    if existing:
        raise ValueError("Email already exists")

    user = User(
        id=str(uuid4()),
        name=name.strip(),
        email=normalized_email,
        password_hash=get_password_hash(password),
        role=UserRole.USER,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id)
    return AuthResponse(
        access_token=token,
        expires_in_days=expires_days,
        user=UserResponse.model_validate(user, from_attributes=True),
    )


def login_user(db: Session, email: str, password: str, expires_days: int) -> AuthResponse:
    user = get_user_by_email(db, email)
    if not user or not verify_password(password, user.password_hash):
        raise ValueError("Invalid credentials")
    token = create_access_token(user.id)
    return AuthResponse(
        access_token=token,
        expires_in_days=expires_days,
        user=UserResponse.model_validate(user, from_attributes=True),
    )
