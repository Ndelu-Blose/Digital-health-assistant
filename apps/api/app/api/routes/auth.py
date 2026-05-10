from fastapi import APIRouter, Depends, HTTPException, status
from app.api.deps import get_current_user
from app.core.config import settings
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserResponse
from app.services.auth_service import login_user, register_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest):
    try:
        return register_user(payload.name, payload.email, payload.password, settings.jwt_access_token_expire_days)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest):
    try:
        return login_user(payload.email, payload.password, settings.jwt_access_token_expire_days)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc


@router.get("/me", response_model=UserResponse)
def me(current_user=Depends(get_current_user)):
    return UserResponse(
        id=current_user.id,
        name=current_user.name,
        email=current_user.email,
        role=str(current_user.role),
        created_at=current_user.created_at,
    )


@router.post("/logout")
def logout():
    return {"message": "Logged out"}
