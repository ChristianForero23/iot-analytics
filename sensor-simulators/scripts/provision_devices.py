import argparse
import json
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
REPO_DIR = BASE_DIR.parent
ENV_FILE = REPO_DIR / ".env"
DEVICES_FILE = REPO_DIR / "secrets" / "devices.json"
AZ_COMMAND = shutil.which("az") or shutil.which("az.cmd")
DEFAULT_PORT = 8883
DEFAULT_API_VERSION = "2021-04-12"
MINIMUM_SAS_DURATION = 60 * 24 * 60 * 60
MAX_WORKERS = 5


def parse_connection_string(connection_string):
    values = {}
    for item in connection_string.split(";"):
        if "=" not in item:
            continue
        key, value = item.split("=", 1)
        values[key] = value
    return values


def run_az(command):
    if not AZ_COMMAND:
        raise RuntimeError(
            "Azure CLI not found on PATH. "
            "Install it: https://learn.microsoft.com/cli/azure/install-azure-cli"
        )
    result = subprocess.run(
        [AZ_COMMAND, *command],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed: {AZ_COMMAND} {' '.join(command)}\n"
            f"{result.stderr.strip()}"
        )
    return result.stdout


def require_az_login():
    run_az(["account", "show", "--output", "none"])


def load_env_file():
    if not ENV_FILE.exists():
        return

    with ENV_FILE.open(encoding="utf-8") as file:
        for raw_line in file:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def get_iothub_hostname(iot_hub_name):
    output = run_az(
        [
            "iot",
            "hub",
            "show",
            "--name",
            iot_hub_name,
            "--query",
            "properties.hostName",
            "--output",
            "tsv",
        ]
    )
    return output.strip()


def build_iothub_context():
    connection_string = os.getenv("IOTHUB_CONNECTION_STRING", "").strip()
    iot_hub_name = os.getenv("IOTHUB_NAME", "").strip()

    if connection_string:
        values = parse_connection_string(connection_string)
        host = values.get("HostName", "").strip()
        if not host:
            raise ValueError(
                "IOTHUB_CONNECTION_STRING must include HostName"
            )
        return {
            "mode": "connection_string",
            "host": host,
            "connection_string": connection_string,
            "command_args": ["--login", connection_string],
        }

    if not iot_hub_name:
        raise ValueError(
            "Set IOTHUB_CONNECTION_STRING or IOTHUB_NAME in the .env file "
            "at the repo root."
        )

    require_az_login()
    return {
        "mode": "default_connection",
        "host": get_iothub_hostname(iot_hub_name),
        "command_args": ["--hub-name", iot_hub_name],
    }


def ensure_device(iothub_context, device_id):
    if not AZ_COMMAND:
        raise RuntimeError(
            "Azure CLI not found on PATH. "
            "Install it: https://learn.microsoft.com/cli/azure/install-azure-cli"
        )
    exists = subprocess.run(
        [AZ_COMMAND, "iot", "hub", "device-identity", "show",
         *iothub_context["command_args"],
         "--device-id", device_id, "--output", "none"],
        capture_output=True, text=True, check=False,
    )
    if exists.returncode == 0:
        print(f"[EXISTS] {device_id}")
        return

    run_az(["iot", "hub", "device-identity", "create",
            *iothub_context["command_args"],
            "--device-id", device_id, "--output", "none"])
    print(f"[CREATED] {device_id}")


def get_sas_token(iothub_context, device_id, duration):
    # Always signs with the device key (az looks up the device key via
    # --device-id). Works the same with --login <connection_string> or
    # --hub-name <name>. A device token has NO skn and is the only one
    # valid for authenticating the device over MQTT.
    output = run_az(
        [
            "iot",
            "hub",
            "generate-sas-token",
            *iothub_context["command_args"],
            "--device-id",
            device_id,
            "--duration",
            str(duration),
            "--query",
            "sas",
            "--output",
            "tsv",
        ]
    )
    return output.strip()


def build_mqtt_settings(iothub_context, device_id, sas_duration):
    host = iothub_context["host"]
    return {
        "host": host,
        "port": DEFAULT_PORT,
        "client_id": device_id,
        "username": f"{host}/{device_id}/?api-version={DEFAULT_API_VERSION}",
        "password": get_sas_token(iothub_context, device_id, sas_duration),
        "topic": f"devices/{device_id}/messages/events/",
        "sas_duration": sas_duration,
    }


def load_config(sensors_str):
    if not sensors_str:
        raise ValueError(
            "Set --sensors or SENSORS in .env. "
            "Format: name:count:interval, comma-separated."
        )

    sensors = {}
    for entry in sensors_str.split(","):
        parts = entry.strip().split(":")
        if len(parts) != 3:
            raise ValueError(
                f"Invalid entry '{entry.strip()}'. "
                "Use name:count:interval"
            )
        name, count, interval = parts
        sensors[name.strip()] = {
            "count": int(count.strip()),
            "interval": float(interval.strip()),
        }

    return {"sensors": sensors}


def build_device_jobs(config):
    jobs = []
    order = 0

    for sensor_type, sensor_config in config["sensors"].items():
        count = int(sensor_config["count"])
        interval = float(sensor_config["interval"])

        for number in range(1, count + 1):
            jobs.append({
                "order": order,
                "device_id": f"{sensor_type}-{number}",
                "sensor_type": sensor_type,
                "interval": interval,
            })
            order += 1

    return jobs


def build_device_record(iothub_context, sas_duration, job):
    device_id = job["device_id"]
    ensure_device(iothub_context, device_id)

    return {
        "order": job["order"],
        "device": {
            "device_id": device_id,
            "sensor_type": job["sensor_type"],
            "interval": job["interval"],
            "mqtt": build_mqtt_settings(
                iothub_context,
                device_id,
                sas_duration,
            ),
        },
    }


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Provisions Azure IoT Hub devices and "
            "generates MQTT configuration with SAS tokens in devices/devices.json."
        )
    )
    parser.add_argument(
        "--sas-duration",
        type=int,
        default=int(os.getenv("DEVICES_SAS_DURATION", MINIMUM_SAS_DURATION)),
        help=(
            "SAS token duration in seconds "
            "(minimum 5184000 = 60 days)."
        ),
    )
    parser.add_argument(
        "--sensors",
        default=os.getenv(
            "SENSORS",
            "air-quality-sensor:20:3.5,"
            "noise-monitor:20:90,"
            "vibration-sensor:20:3.5",
        ),
        help=(
            "Sensors in name:count:interval format, "
            "comma-separated. "
            "E.g.: --sensors sensor-a:10:5.0,sensor-b:5:30"
        ),
    )
    return parser.parse_args()


def main():
    load_env_file()
    args = parse_args()
    sas_duration = max(args.sas_duration, MINIMUM_SAS_DURATION)

    iothub_context = build_iothub_context()
    config = load_config(args.sensors)
    jobs = build_device_jobs(config)
    results = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {
            executor.submit(
                build_device_record,
                iothub_context,
                sas_duration,
                job,
            ): job
            for job in jobs
        }

        for future in as_completed(futures):
            job = futures[future]
            try:
                results.append(future.result())
            except Exception as exc:
                raise RuntimeError(
                    f"Failed to process device {job['device_id']}."
                ) from exc

    devices = [
        result["device"]
        for result in sorted(results, key=lambda item: item["order"])
    ]

    DEVICES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with DEVICES_FILE.open("w", encoding="utf-8") as file:
        json.dump(devices, file, indent=2)

    print(f"[OK] Inventory saved to {DEVICES_FILE}")


if __name__ == "__main__":
    main()
