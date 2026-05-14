from secrets import token_hex
from types import SimpleNamespace

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.core.security import decode_token, get_password_hash
from app.services.firebase_id_token import verify_firebase_id_token
from app.services.firestore_store import FirestoreStore, now_utc
ROLE_ADMIN = "admin"
ROLE_USER = "user"


bearer_scheme = HTTPBearer(auto_error=False)


def _firebase_credentials_configured() -> bool:
    return bool(settings.firebase_service_account_path.strip() or settings.firebase_service_account_json.strip())


def _normalized_claim_string(claims: dict, key: str, fallback: str = "") -> str:
    value = claims.get(key)
    if not isinstance(value, str):
        return fallback
    return value.strip() or fallback


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    if not creds or creds.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    store = FirestoreStore()

    token_str = creds.credentials

    try:
        payload = decode_token(token_str)
        user_id = payload.get("sub")
        if not user_id:
            raise ValueError("missing sub")
    except ValueError:
        user_id = None
    else:
        user = store.get(store.users, user_id)
        if user:
            return SimpleNamespace(**user)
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

    email = _normalized_claim_string(claims, "email")
    name_from_claim = _normalized_claim_string(claims, "name")
    picture = _normalized_claim_string(claims, "picture")
    provider_data = claims.get("firebase")
    provider = ""
    if isinstance(provider_data, dict):
        provider = _normalized_claim_string(provider_data, "sign_in_provider")
    email_verified = bool(claims.get("email_verified"))
    user = store.get(store.users, uid)
    if user:
        merged_payload = {
            "email": email or str(user.get("email", "")),
            "name": name_from_claim or str(user.get("name", "User")),
            "photo_url": picture or user.get("photo_url"),
            "email_verified": email_verified,
            "auth_provider": provider or user.get("auth_provider", "firebase"),
            "updated_at": now_utc(),
            "last_login_at": now_utc(),
        }
        merged = store.set(store.users, uid, merged_payload, merge=True)
        return SimpleNamespace(**merged)

    if email:
        user_by_email = store.query_eq(store.users, "email", email, limit=1)
        if user_by_email:
            linked = store.set(
                store.users,
                user_by_email[0]["id"],
                {
                    "firebase_uid": uid,
                    "name": name_from_claim or str(user_by_email[0].get("name", "User")),
                    "photo_url": picture or user_by_email[0].get("photo_url"),
                    "email_verified": email_verified,
                    "auth_provider": provider or user_by_email[0].get("auth_provider", "firebase"),
                    "updated_at": now_utc(),
                    "last_login_at": now_utc(),
                },
                merge=True,
            )
            return SimpleNamespace(**linked)

    safe_email = email or f"{uid[:48]}@firebase.localhost"
    derived_name = (
        name_from_claim
        or (email.split("@", 1)[0] if email and "@" in email else None)
        or "User"
    )[:120]

    user = store.set(
        store.users,
        uid[:128],
        {
            "name": derived_name,
            "email": safe_email[:255],
            "password_hash": get_password_hash(token_hex(24)),
            "role": ROLE_USER,
            "photo_url": picture or None,
            "email_verified": email_verified,
            "auth_provider": provider or "firebase",
            "firebase_uid": uid[:128],
            "created_at": now_utc(),
            "updated_at": now_utc(),
            "last_login_at": now_utc(),
        },
        merge=False,
    )
    return SimpleNamespace(**user)


def require_admin(current_user=Depends(get_current_user)):
    role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    if role != ROLE_ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return current_user
