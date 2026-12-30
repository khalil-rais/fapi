from enum import StrEnum


class SystemType(StrEnum):
    GAS = "gas"
    HEAT_PUMP = "heat_pump"
    DISTRICT_HEATING = "district_heating"
    HYBRID = "hybrid"


class GatewayStatus(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"


class AlertSeverity(StrEnum):
    WARNING = "warning"
    CRITICAL = "critical"


class AlertStatus(StrEnum):
    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class CommandStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    ACKNOWLEDGED = "acknowledged"
    FAILED = "failed"
