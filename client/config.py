from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings


class ClientSettings(BaseSettings):
    """Konfiguration des Containers. Schlüssel stehen in den .env-Dateien der Entitäten."""

    log_level: str = "INFO"
    entities_dir: Path = Path("client/entities")
    backend_url: str = "http://localhost:8000"
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    sync_retry_seconds: float = Field(default=15.0, gt=0)
