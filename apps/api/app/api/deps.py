from secrets import token_hex

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_token, get_password_hash
from app.db.session import get_db
from app.models.user import User, UserRole
from app.services.firebase_id_token import verify_firebase_id_token

bearer_scheme = HTTPBearer(auto_error=False)


def _firebase_credentials_configured() -> bool:
    return bool(settings.firebase_service_account_path.strip() or settings.firebase_service_account_json.strip())


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not creds or creds.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    token_str = creds.credentials

    try:
        payload = decode_token(token_str)
        user_id = payload.get("sub")
        if not user_id:
            raise ValueError("missing sub")
    except ValueError:
        user_id = None
    else:
        user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
        if user:
            return user
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    if not _firebase_credentials_configured():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    try:
        claims = verify_firebase_id_token(token_str)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from None

    uid = claims.get("uid")
    if not uid or not isinstance(uid, str):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    user = db.execute(select(User).where(User.id == uid)).scalar_one_or_none()
    if user:
        return user

    email_raw = claims.get("email")
    email = email_raw.strip() if isinstance(email_raw, str) else ""
    if email:
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user:
            return user

    name_raw = claims.get("name")
    name_from_claim = name_raw.strip() if isinstance(name_raw, str) else ""
    safe_email = email or f"{uid[:48]}@firebase.localhost"
    derived_name = (
        name_from_claim
        or (email.split("@", 1)[0] if email and "@" in email else None)
        or "User"
    )[:120]

    user = User(
        id=uid[:128],
        name=derived_name,
        email=safe_email[:255],
        password_hash=get_password_hash(token_hex(24)),
        role=UserRole.USER,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return current_user
