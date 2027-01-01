from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    """Konfiguration aus Umgebungsvariablen bzw. einer lokalen .env-Datei."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    log_level: str = "INFO"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "thermopilot"
    postgres_password: SecretStr = SecretStr("thermopilot")
    postgres_db: str = "thermopilot"

    mqtt_host: str = "localhost"
    mqtt_port: int = 1883

    readiness_timeout_seconds: float = 2.0
    gateway_timeout_minutes: float = Field(default=5.0, gt=0)
    gateway_check_interval_seconds: float = Field(default=30.0, gt=0)
    api_key: SecretStr = SecretStr("dev-api-key")
    ui_dir: Path = Path(__file__).parents[1] / "ui" / "dist"

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
