from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"

# Policy dates such as "return until 1 July" are Indian calendar dates.
BUSINESS_TZ = ZoneInfo("Asia/Kolkata")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str
    jwt_secret: SecretStr
    demo_password: SecretStr
    access_token_minutes: int = Field(default=60, ge=1, le=1440)
    web_origin: str = "http://localhost:5173"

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
