from __future__ import annotations

import json
from pathlib import Path

from simulation.common.mqtt_publisher import MqttConfig


def load_devices(
    devices_path: str | Path,
    sensor_type: str,
    device_id: str | None = None,
) -> list[dict[str, object]]:
    path = Path(devices_path)
    if not path.exists():
        raise FileNotFoundError(f"Device inventory does not exist: {path}")

    with path.open(encoding="utf-8") as file:
        devices = json.load(file)

    selected = [
        device
        for device in devices
        if device.get("sensor_type") == sensor_type
        and (device_id is None or device.get("device_id") == device_id)
    ]
    if not selected:
        detail = f"sensor_type={sensor_type}"
        if device_id:
            detail += f", device_id={device_id}"
        raise ValueError(f"No devices found for {detail}.")

    return selected


def mqtt_config_from_device(device: dict[str, object]) -> MqttConfig:
    mqtt = device.get("mqtt")
    if not isinstance(mqtt, dict):
        raise ValueError(f"Device {device.get('device_id')} has no mqtt block.")

    return MqttConfig(
        host=str(mqtt.get("host", "")),
        port=int(mqtt.get("port", 8883)),
        client_id=str(mqtt.get("client_id", device.get("device_id", ""))),
        username=str(mqtt.get("username", "")),
        password=str(mqtt.get("password", "")),
        topic=str(mqtt.get("topic", "")),
    )


def device_interval(device: dict[str, object], fallback: float = 3.5) -> float:
    value = device.get("interval", fallback)
    return float(value)

