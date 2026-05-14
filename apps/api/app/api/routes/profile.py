from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.schemas.profile import OnboardingStepUpdateRequest, UserProfileResponse, UserProfileUpsertRequest
from app.services.profile_service import get_or_create_profile, update_onboarding_step, upsert_profile

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=UserProfileResponse)
def get_profile(current_user=Depends(get_current_user)):
    row = get_or_create_profile(current_user.id)
    return UserProfileResponse(**row)


@router.patch("", response_model=UserProfileResponse)
def patch_profile(payload: UserProfileUpsertRequest, current_user=Depends(get_current_user)):
    row = upsert_profile(current_user.id, payload.model_dump(exclude_unset=True))
    return UserProfileResponse(**row)


@router.patch("/onboarding", response_model=UserProfileResponse)
def patch_onboarding(payload: OnboardingStepUpdateRequest, current_user=Depends(get_current_user)):
    row = update_onboarding_step(
        current_user.id,
        step_key=payload.step_key,
        completed=payload.completed,
        skipped=payload.skipped,
        payload=payload.payload.model_dump(exclude_unset=True) if payload.payload else None,
    )
    return UserProfileResponse(**row)
