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


class SimulatorSettings(BaseSettings):
    log_level: str = "INFO"
    entities_dir: Path = Path("client/entities")
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    simulator_interval_seconds: float = Field(default=5.0, gt=0)
    # Mittlerer Abstand zwischen zwei Störungen je Anlage; 0 schaltet Störungen ab.
    simulator_fault_interval_seconds: float = Field(default=300.0, ge=0)
    simulator_timezone: str = "Europe/Berlin"
