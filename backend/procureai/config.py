from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )
    agent_enabled: bool = False
    saaras_model: SecretStr = SecretStr("saaras:v4")
    bulbul_model: SecretStr = SecretStr("bulbul:v4-flash")
    document_ai_enabled: bool = False
    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"
    cors_origins: list[str] = Field(default_factory=list)
    postgres_host: str = Field(default="127.0.0.1", min_length=1)
    postgres_port: int = Field(default=55432, ge=1, le=65535)
    postgres_db: str = Field(default="procureai", min_length=1)
    postgres_user: str = Field(default="procureai", min_length=1)
    postgres_password: SecretStr | None = None
    sarvam_api_key: SecretStr | None = None
    sarvam_model: Literal["sarvam-105b", "sarvam-105b-conversations"] = (
        "sarvam-105b-conversations"
    )
    sarvam_timeout_seconds: float = Field(default=20, gt=0, le=120)
    sarvam_retries: int = Field(default=1, ge=0, le=2)

    @field_validator("cors_origins")
    @classmethod
    def valid_origins(cls, origins):
        for value in origins:
            url = urlsplit(value)
            if (
                url.scheme not in {"https", "http"}
                or not url.hostname
                or url.username is not None
                or value != f"{url.scheme}://{url.netloc}"
                or "*" in value
                or url.port == 0
            ):
                raise ValueError("Expected explicit HTTP origins")
        return origins

    @field_validator("sarvam_api_key")
    @classmethod
    def valid_key(cls, key):
        if key is not None and not all(
            33 <= ord(c) <= 126 for c in key.get_secret_value()
        ):
            raise ValueError("Invalid API key format")
        return key


def load_settings():
    try:
        return Settings()
    except (ValidationError, SettingsError):
        raise RuntimeError(
            "Invalid server settings. Check local configuration."
        ) from None
