from pydantic import BaseModel, Field


class RegisterDeviceRequest(BaseModel):
    token: str = Field(min_length=10, max_length=4096)
    platform: str | None = Field(default=None, max_length=32)


class RegisterDeviceResponse(BaseModel):
    ok: bool = True
    message: str = "Device registered"
