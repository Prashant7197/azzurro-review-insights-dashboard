from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", ROOT_DIR / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://azzurro:azzurro@localhost:5434/azzurro_reviews"
    test_database_url: str | None = None
    cors_origins: str = "http://localhost:5173"

    reporting_timezone: str = "Australia/Sydney"

    # Optional override for app/services/analysis/rules.json
    analysis_rules_path: str | None = None

    booking_api_base_url: str = ""
    booking_api_username: str = ""
    booking_api_password: str = ""

    booking_automation_authorized: bool = False

    max_upload_bytes: int = 10 * 1024 * 1024

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.reporting_timezone)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
