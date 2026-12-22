from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"

# Policy dates such as "return until 1 July" are Indian calendar dates.
BUSINESS_TZ = ZoneInfo("Asia/Kolkata")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        extra="ignore",
        hide_input_in_errors=True,  # an error message would otherwise quote passwords and keys
    )

    database_url: str
    jwt_secret: SecretStr
    demo_password: SecretStr
    access_token_minutes: int = Field(default=60, ge=1, le=1440)
    web_origin: str = "http://localhost:5173"

    llm_provider: Literal["mock", "gemini", "groq"] = "mock"
    llm_timeout_seconds: float = Field(default=30, gt=0, le=120)
    # The pause between model calls in an evaluation. The mock doesn't need one.
    eval_min_interval_seconds: float = Field(default=20, ge=0, le=120)
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-20b"

    @field_validator("jwt_secret")
    @classmethod
    def secret_is_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET must have at least 32 characters")
        return value

    @field_validator("demo_password")
    @classmethod
    def password_is_set(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 8:
            raise ValueError("DEMO_PASSWORD must have at least 8 characters")
        return value

    @model_validator(mode="after")
    def provider_has_a_key(self) -> Self:
        keys = {"gemini": self.gemini_api_key, "groq": self.groq_api_key}
        key = keys.get(self.llm_provider)
        if key is not None and not key.get_secret_value().strip():
            name = f"{self.llm_provider.upper()}_API_KEY"
            raise ValueError(f"LLM_PROVIDER={self.llm_provider} needs {name} in .env")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
