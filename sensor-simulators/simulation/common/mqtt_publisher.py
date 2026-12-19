from __future__ import annotations

import json
import socket
import threading
from dataclasses import dataclass
from ssl import create_default_context

import paho.mqtt.client as mqtt


@dataclass(frozen=True)
class MqttConfig:
    host: str
    port: int
    client_id: str
    username: str
    password: str
    topic: str


def normalize_topic(topic: str) -> str:
    base_topic = topic.strip()
    json_props = "$.ct=application%2Fjson&$.ce=utf-8"

    if not base_topic:
        raise ValueError("No valid MQTT topic was provided.")

    if "$.ct=" in base_topic or "$.ce=" in base_topic:
        return base_topic

    separator = "" if base_topic.endswith("/") else "/"
    return f"{base_topic}{separator}{json_props}"


def mqtt_error_label(code: int) -> str:
    try:
        return mqtt.error_string(code)
    except Exception:
        return f"MQTT code {code}"


class MqttPublisher:
    def __init__(
        self,
        config: MqttConfig,
        timeout_seconds: float = 10.0,
        qos: int = 1,
    ) -> None:
        if not config.password.strip():
            raise ValueError("No valid SAS token was provided.")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than 0.")
        if qos not in (0, 1):
            raise ValueError("qos must be 0 or 1.")

        self.config = config
        self.timeout_seconds = float(timeout_seconds)
        self.qos = int(qos)
        self.topic = normalize_topic(config.topic)
        self._connect_event = threading.Event()
        self._connect_rc: int | None = None
        self._disconnect_rc: int | None = None
        self._loop_started = False
        self.client = mqtt.Client(
            client_id=config.client_id.strip(),
            protocol=mqtt.MQTTv311,
        )
        self.client.username_pw_set(
            username=config.username.strip(),
            password=config.password.strip(),
        )
        self.client.tls_set_context(create_default_context())
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.connected = False

    def _on_connect(self, client, userdata, flags, rc, properties=None) -> None:
        self._connect_rc = int(rc)
        self.connected = self._connect_rc == mqtt.MQTT_ERR_SUCCESS
        self._connect_event.set()

    def _on_disconnect(self, client, userdata, rc, properties=None) -> None:
        self._disconnect_rc = int(rc)
        self.connected = False

    def connect(self) -> None:
        if self.connected and self.client.is_connected():
            return

        self._connect_event.clear()
        self._connect_rc = None
        self._disconnect_rc = None
        previous_timeout = socket.getdefaulttimeout()
        socket.setdefaulttimeout(self.timeout_seconds)
        try:
            self.client.connect(
                self.config.host.strip(),
                int(self.config.port),
                keepalive=60,
            )
        finally:
            socket.setdefaulttimeout(previous_timeout)

        if not self._loop_started:
            self.client.loop_start()
            self._loop_started = True

        if not self._connect_event.wait(self.timeout_seconds):
            self.close()
            raise TimeoutError(
                "Timeout connecting to MQTT "
                f"device_id={self.config.client_id!r}, "
                f"host={self.config.host!r}, timeout={self.timeout_seconds}s."
            )
        if self._connect_rc != mqtt.MQTT_ERR_SUCCESS:
            self.close()
            raise ConnectionError(
                "MQTT connection refused "
                f"device_id={self.config.client_id!r}, "
                f"rc={self._connect_rc} ({mqtt_error_label(self._connect_rc)})."
            )
        self.connected = True

    def publish(self, payload: dict[str, object]) -> None:
        if not self.connected or not self.client.is_connected():
            self.connect()

        payload_str = json.dumps(payload, ensure_ascii=False)
        publish_result = self.client.publish(self.topic, payload_str, qos=self.qos)
        if publish_result.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(
                "MQTT publish could not be queued "
                f"device_id={self.config.client_id!r}, "
                f"rc={publish_result.rc} ({mqtt_error_label(publish_result.rc)}), "
                f"disconnect_rc={self._disconnect_rc}."
            )

        if self.qos == 0:
            return

        publish_result.wait_for_publish(timeout=self.timeout_seconds)
        if not publish_result.is_published():
            raise TimeoutError(
                "Timeout publishing to MQTT "
                f"device_id={self.config.client_id!r}, "
                f"topic={self.topic!r}, timeout={self.timeout_seconds}s, "
                f"disconnect_rc={self._disconnect_rc}."
            )
        if publish_result.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(
                "MQTT publish failed "
                f"device_id={self.config.client_id!r}, "
                f"rc={publish_result.rc} ({mqtt_error_label(publish_result.rc)})."
            )

    def close(self) -> None:
        if self.client.is_connected():
            self.client.disconnect()
        if self._loop_started:
            self.client.loop_stop()
            self._loop_started = False
        self.connected = False

    def __enter__(self) -> "MqttPublisher":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()
