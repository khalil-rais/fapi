"""Ausführung von Befehlen: Das Gateway leitet sie an seine Heizungsanlage weiter."""

from typing import Any

from pydantic import ValidationError

from client.schemas import (
    CommandAck,
    CommandMessage,
    FlowTemperatureParameters,
    GatewaySettings,
    GatewayStatus,
    NightSetback,
)
from client.store import HEATING_SYSTEMS, Entity, EntityStore

MAX_REMEMBERED_COMMANDS = 50


def describe(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in error.errors()
    )[:1000]


def _settings_for(message: CommandMessage) -> dict[str, Any]:
    if message.command_type == "set_flow_temperature":
        return FlowTemperatureParameters.model_validate(message.parameters).model_dump()
    if message.command_type == "set_night_setback":
        setback = NightSetback.model_validate(message.parameters)
        return {"night_setback": setback.model_dump()}
    raise LookupError(f"Unbekannter Befehl: {message.command_type[:80]}")


def execute_command(
    store: EntityStore, gateway: Entity[GatewaySettings, GatewayStatus], message: CommandMessage
) -> CommandAck:
    current = gateway.read()
    processed = current.status.processed_commands
    if (previous := processed.get(message.command_id)) is not None:
        return previous

    error: str | None = None
    try:
        changes = _settings_for(message)
        system = store.find(HEATING_SYSTEMS, current.settings.heating_system)
        if system is None:
            raise LookupError(f"Heizungsanlage {current.settings.heating_system} fehlt.")
        system.update_settings(changes)
    except ValidationError as exc:
        error = describe(exc)
    except LookupError as exc:
        error = str(exc.args[0])

    ack = CommandAck(
        command_id=message.command_id,
        status="acknowledged" if error is None else "failed",
        error_message=error,
    )
    remembered = [*processed.items(), (message.command_id, ack)][-MAX_REMEMBERED_COMMANDS:]
    gateway.update_status(processed_commands=dict(remembered))
    return ack
