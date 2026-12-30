import asyncio
import logging
from collections.abc import Callable
from enum import Enum, auto
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from paho.mqtt.properties import Properties
from paho.mqtt.reasoncodes import ReasonCode

logger = logging.getLogger(__name__)

MessageCallback = Callable[[str, bytes], None]

PUBLISH_TIMEOUT_SECONDS = 5.0


class PublishResult(Enum):
    CONFIRMED = auto()
    # paho hält die Nachricht vor und sendet sie eventuell erst nach einem Reconnect.
    UNCONFIRMED = auto()
    REJECTED = auto()


class MqttClient:
    """Dauerhafte Broker-Verbindung; paho verbindet sich im Hintergrund-Thread selbst neu."""

    def __init__(self, host: str, port: int) -> None:
        self._host = host
        self._port = port
        self._subscriptions: list[tuple[str, MessageCallback]] = []
        self._client = mqtt.Client(CallbackAPIVersion.VERSION2)
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

    def subscribe(self, topic_filter: str, callback: MessageCallback) -> None:
        """Registriert ein Topic-Filter inkl. Callback (wird bei Reconnect erneut abonniert)."""
        self._subscriptions.append((topic_filter, callback))
        if self._client.is_connected():
            self._client.subscribe(topic_filter, qos=1)

    def start(self) -> None:
        # connect_async blockiert nicht: Die API startet auch ohne erreichbaren Broker.
        self._client.connect_async(self._host, self._port, keepalive=30)
        self._client.loop_start()

    def stop(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()

    async def publish(self, topic: str, payload: bytes) -> PublishResult:
        """Sendet mit QoS 1 und wartet auf die Empfangsbestätigung des Brokers."""
        # Ohne Verbindung würde paho puffern und einen veralteten Befehl später zustellen.
        if not self._client.is_connected():
            return PublishResult.REJECTED
        info = self._client.publish(topic, payload, qos=1)
        try:
            await asyncio.to_thread(info.wait_for_publish, PUBLISH_TIMEOUT_SECONDS)
        except ValueError:  # Ausgangspuffer voll, Nachricht wurde nicht übernommen
            return PublishResult.REJECTED
        except RuntimeError:  # Verbindung während des Sendens verloren
            return PublishResult.UNCONFIRMED
        return PublishResult.CONFIRMED if info.is_published() else PublishResult.UNCONFIRMED

    def is_connected(self) -> bool:
        return self._client.is_connected()

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: mqtt.ConnectFlags,
        reason_code: ReasonCode,
        properties: Properties | None,
    ) -> None:
        if reason_code.is_failure:
            logger.error("MQTT connection refused", extra={"reason": str(reason_code)})
            return
        logger.info("MQTT connected", extra={"host": self._host, "port": self._port})
        for topic_filter, _callback in self._subscriptions:
            client.subscribe(topic_filter, qos=1)
            logger.info("MQTT subscribed", extra={"topic_filter": topic_filter})

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: mqtt.DisconnectFlags,
        reason_code: ReasonCode,
        properties: Properties | None,
    ) -> None:
        level = logging.WARNING if reason_code.is_failure else logging.INFO
        logger.log(level, "MQTT disconnected", extra={"reason": str(reason_code)})

    def _on_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        message: mqtt.MQTTMessage,
    ) -> None:
        for topic_filter, callback in self._subscriptions:
            if mqtt.topic_matches_sub(topic_filter, message.topic):
                try:
                    callback(message.topic, bytes(message.payload))
                except Exception as exc:
                    logger.exception(
                        "Unhandled error in MQTT message callback",
                        extra={"topic": message.topic, "error": repr(exc)},
                    )
