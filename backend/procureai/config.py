from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    auth_per_minute: PositiveInt = 600
    failures_per_minute: PositiveInt = 30
    requests_per_minute: PositiveInt = 300
    concurrent: PositiveInt = 10
    agent_per_minute: PositiveInt = 30
    optimize_per_minute: PositiveInt = 20
    upload_per_minute: PositiveInt = 15
    extract_per_minute: PositiveInt = 10
    transcribe_per_minute: PositiveInt = 10
    synthesize_per_minute: PositiveInt = 10
    translate_per_minute: PositiveInt = 20
    provider_per_day: PositiveInt = 200
    global_provider_per_day: PositiveInt = 1000
    documents_per_day: PositiveInt = 10
    audio_seconds_per_day: PositiveInt = 600
    upload_bytes_per_day: PositiveInt = 25000000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )
    limits: Limits = Field(default_factory=Limits)
    credential_hours: int = Field(default=168, ge=1, le=720)
    idle_minutes: int = Field(default=720, ge=1, le=43200)
    demo_mode: bool = False
    demo_minutes: int = Field(default=45, ge=5, le=120)
    providers_disabled: bool = False
    disabled_providers: set[
        Literal["105b", "saaras", "bulbul", "mayura", "prism", "document"]
    ] = Field(default_factory=set)
    postgres_sslmode: Literal["prefer", "require", "verify-ca", "verify-full"] = (
        "prefer"
    )
    postgres_pool_size: int = Field(default=8, ge=2, le=50)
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

    @model_validator(mode="after")
    def separate_demo(self):
        if self.app_env != "test" and self.demo_mode != (
            self.postgres_db == "procureai_demo"
        ):
            raise ValueError("Demo requires a dedicated procureai_demo database")
        if self.demo_mode:
            self.providers_disabled = True
            self.limits = self.limits.model_copy(
                update={
                    k: min(getattr(self.limits, k), v)
                    for k, v in {
                        "requests_per_minute": 90,
                        "agent_per_minute": 8,
                        "optimize_per_minute": 5,
                        "concurrent": 3,
                    }.items()
                }
            )
        return self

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
