from pydantic import BaseModel, Field


class RegisterDeviceRequest(BaseModel):
    token: str = Field(min_length=10, max_length=4096)
    platform: str | None = Field(default=None, max_length=32)


class RegisterDeviceResponse(BaseModel):
    ok: bool = True
    message: str = "Device registered"


class DispatchMedicationRemindersResponse(BaseModel):
    ok: bool = True
    sent: int = 0
    failed: int = 0
    skipped: int = 0


class RetryNotificationDispatchesResponse(BaseModel):
    ok: bool = True
    retried: int = 0
    sent: int = 0
