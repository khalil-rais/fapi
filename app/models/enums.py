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


class AlertRule(StrEnum):
    LOW_PRESSURE = "low_pressure"
    FLOW_TEMP_BELOW_TARGET = "flow_temp_below_target"
    GATEWAY_TIMEOUT = "gateway_timeout"


class AlertStatus(StrEnum):
    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class CommandType(StrEnum):
    SET_FLOW_TEMPERATURE = "set_flow_temperature"
    SET_NIGHT_SETBACK = "set_night_setback"


class CommandStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    ACKNOWLEDGED = "acknowledged"
    FAILED = "failed"
