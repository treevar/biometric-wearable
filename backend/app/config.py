"""Runtime configuration loaded from environment variables or a local .env."""

from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WRISTLY_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    environment: Literal["development", "test", "production"] = "development"
    host: str = Field(default="127.0.0.1", min_length=1)
    port: int = Field(default=8000, ge=1, le=65535)
    database_host: str | None = None
    database_port: int = Field(default=5432, ge=1, le=65535)
    database_user: str | None = None
    database_password: SecretStr | None = None
    user_data_database: str = "biowear"
    user_account_database: str = "biowear"
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    google_redirect_uri: str = "http://127.0.0.1:8000/api/calendar/callback"
    calendar_token_encryption_key: SecretStr | None = None
    mock_device_token: SecretStr | None = None
    pwa_url: str = "http://localhost:3000"

    @property
    def database_configured(self) -> bool:
        """Return whether the minimum Azure PostgreSQL settings are present."""
        return all(
            (self.database_host, self.database_user, self.database_password)
        )

    @property
    def google_calendar_configured(self) -> bool:
        """Return whether Google Calendar OAuth settings are present."""
        return all((self.google_client_id, self.google_client_secret))
