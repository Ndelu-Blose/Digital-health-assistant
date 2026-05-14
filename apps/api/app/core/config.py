from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Digital Health Assistant API"
    environment: str = "development"
    jwt_secret_key: str = "replace_me"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_days: int = 7
    seed_admin_name: str = "Admin User"
    seed_admin_email: str = "admin@example.com"
    seed_admin_password: str = "ChangeMe123!"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    google_places_api_key: str = ""
    # Firebase Admin credentials for verifying mobile ID tokens (JSON string or path to service account file).
    firebase_service_account_json: str = ""
    firebase_service_account_path: str = ""
    reminders_scheduler_enabled: bool = True
    reminders_scheduler_interval_seconds: int = 60
    # Transactional email (Resend). Leave key empty to fall back to console-only logging in dev.
    resend_api_key: str = ""
    email_from_address: str = "noreply@dha.local"
    email_from_name: str = "Digital Health Assistant"
    # Public base URL the API is reachable at, used to build clinic action links inside outgoing emails.
    public_app_url: str = "http://localhost:8000"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
