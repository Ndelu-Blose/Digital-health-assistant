from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Digital Health Assistant API"
    environment: str = "development"
    database_url: str = "sqlite+pysqlite:///:memory:"
    jwt_secret_key: str = "replace_me"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_days: int = 7
    seed_admin_name: str = "Admin User"
    seed_admin_email: str = "admin@example.com"
    seed_admin_password: str = "ChangeMe123!"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
