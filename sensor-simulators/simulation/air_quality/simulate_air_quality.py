from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import joblib
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulation.common.device_registry import (
    device_interval,
    load_devices,
    mqtt_config_from_device,
)
from simulation.common.mqtt_publisher import MqttConfig, MqttPublisher
from simulation.common.time_utils import utc_now_iso


DEFAULT_MODEL_PATH = ROOT / "models" / "air_quality" / "air_quality_simulator.pkl"
DEFAULT_ENV_PATH = ROOT / "AIR_QUALITY" / ".env"
DEFAULT_DEVICES_PATH = ROOT / "secrets" / "devices.json"
SENSOR_TYPE = "air-quality-sensor"


def load_air_quality_mqtt_config(env_path: Path) -> MqttConfig:
    load_dotenv(env_path)
    return MqttConfig(
        host=os.getenv("AIR_QUALITY_HOST", ""),
        port=int(os.getenv("AIR_QUALITY_PORT", "8883")),
        client_id=os.getenv("AIR_QUALITY_CLIENT_ID", ""),
        username=os.getenv("AIR_QUALITY_USERNAME", ""),
        password=os.getenv("AIR_QUALITY_PASSWORD", ""),
        topic=os.getenv("AIR_QUALITY_TOPIC", ""),
    )


def build_air_quality_payload(record: dict[str, object], device_id: str) -> dict[str, object]:
    return {
        "deviceId": device_id,
        "protocolSelected": "MQTT/TLS",
        "measurementType": "air-quality",
        "measurement": {
            "co": round(float(record["co"]), 3),
            "no2": round(float(record["no2"]), 3),
            "o3": round(float(record["o3"]), 3),
            "pm10": round(float(record["pm10"]), 3),
            "pm25": round(float(record["pm25"]), 3),
            "so2": round(float(record["so2"]), 3),
        },
        "timestamp": utc_now_iso(),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Simulates air quality with an ML model and publishes over MQTT/TLS."
    )
    parser.add_argument("--model-path", default=str(DEFAULT_MODEL_PATH))
    parser.add_argument("--devices-path", default=str(DEFAULT_DEVICES_PATH))
    parser.add_argument(
        "--source",
        choices=("devices", "env"),
        default="devices",
        help="Source of MQTT credentials. Uses secrets/devices.json by default.",
    )
    parser.add_argument(
        "--device-id",
        default=None,
        help="Simulates a single device from the inventory. If omitted, simulates all 20 air-quality-sensor devices.",
    )
    parser.add_argument("--env-path", default=str(DEFAULT_ENV_PATH))
    parser.add_argument(
        "--interval-seconds",
        type=float,
        default=None,
        help="Overrides the interval. If omitted, uses the interval from devices.json.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Number of cycles per sensor. 0 means run indefinitely.",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--random-state", type=int, default=42)
    parser.add_argument(
        "--startup-delay-seconds",
        type=float,
        default=0.0,
        help="Initial wait before connecting/publishing. Applied only once.",
    )
    parser.add_argument(
        "--mqtt-timeout-seconds",
        type=float,
        default=10.0,
        help="Timeout for MQTT connect/publish before failing with a clear error.",
    )
    parser.add_argument(
        "--mqtt-qos",
        type=int,
        choices=(0, 1),
        default=0,
        help="MQTT QoS. Use 0 for high-frequency simulated telemetry.",
    )
    parser.add_argument(
        "--continue-on-publish-error",
        action="store_true",
        help="Logs MQTT errors and continues with the other sensors.",
    )
    parser.add_argument(
        "--deterministic",
        action="store_true",
        help="Disables the model's stochastic residual noise.",
    )
    return parser.parse_args()


def build_device_contexts(args: argparse.Namespace, simulator):
    if args.source == "env":
        config = load_air_quality_mqtt_config(Path(args.env_path))
        interval_seconds = args.interval_seconds or 3.5
        return [
            {
                "config": config,
                "interval_seconds": interval_seconds,
                "stream": simulator.stream(
                    interval_seconds=interval_seconds,
                    random_state=args.random_state,
                    stochastic=not args.deterministic,
                ),
                "publisher": None
                if args.dry_run
                else MqttPublisher(
                    config,
                    timeout_seconds=args.mqtt_timeout_seconds,
                    qos=args.mqtt_qos,
                ),
            }
        ]

    devices = load_devices(args.devices_path, SENSOR_TYPE, args.device_id)
    contexts = []
    for index, device in enumerate(devices):
        config = mqtt_config_from_device(device)
        interval_seconds = args.interval_seconds or device_interval(device)
        contexts.append(
            {
                "config": config,
                "interval_seconds": interval_seconds,
                "stream": simulator.stream(
                    interval_seconds=interval_seconds,
                    random_state=args.random_state + index,
                    stochastic=not args.deterministic,
                ),
                "publisher": None
                if args.dry_run
                else MqttPublisher(
                    config,
                    timeout_seconds=args.mqtt_timeout_seconds,
                    qos=args.mqtt_qos,
                ),
            }
        )
    return contexts


def publish_or_handle(context, payload: dict[str, object], args: argparse.Namespace) -> None:
    if not context["publisher"]:
        return
    try:
        context["publisher"].publish(payload)
    except Exception as exc:
        if not args.continue_on_publish_error:
            raise
        print(
            f"[MQTT-ERROR] device_id={context['config'].client_id}: {exc}",
            file=sys.stderr,
            flush=True,
        )


def main() -> None:
    args = parse_args()
    if args.startup_delay_seconds > 0:
        time.sleep(args.startup_delay_seconds)

    simulator = joblib.load(args.model_path)
    contexts = build_device_contexts(args, simulator)

    try:
        cycle = 0
        sleep_seconds = min(context["interval_seconds"] for context in contexts)
        while args.limit == 0 or cycle < args.limit:
            for context in contexts:
                config = context["config"]
                record = next(context["stream"])
                payload = build_air_quality_payload(record, config.client_id)
                print(json.dumps(payload, ensure_ascii=False), flush=True)
                publish_or_handle(context, payload, args)
            cycle += 1
            if args.limit == 0 or cycle < args.limit:
                time.sleep(sleep_seconds)
    finally:
        for context in contexts:
            if context["publisher"]:
                context["publisher"].close()


if __name__ == "__main__":
    main()
