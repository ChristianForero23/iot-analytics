# IoT device provisioning

This folder contains the script that creates/verifies the devices in Azure IoT Hub and generates `devices.json` with the MQTT configuration based on SAS tokens.

The generated file does not include connection strings, but it does contain active SAS tokens. Treat it as sensitive information.

## Prerequisites

1. Have Python installed:

```powershell
python --version
```

2. Have Azure CLI installed and authenticated:

```powershell
az --version
az login
```

3. Have the IoT extension for Azure CLI installed:

```powershell
az extension add --name azure-iot
```

If it is already installed, you can update it with:

```powershell
az extension update --name azure-iot
```

No external Python packages are required for this script.

## Configuration

1. Go to the root of the simulator repo:

```powershell
cd C:\ProjectsACME\MetroDeMetropolis\IoTSimulatorNorthwindMetro
```

2. Create the `.env` file from the example:

```powershell
copy .env.example .env
```

3. Edit `.env` and set one of these two options.

Option A: use the IoT Hub connection string:

```env
IOTHUB_CONNECTION_STRING="HostName=<hub>.azure-devices.net;SharedAccessKeyName=<policy>;SharedAccessKey=<key>"
DEVICES_SAS_DURATION=5184000
```

Option B: use the default Azure CLI connection:

```env
IOTHUB_NAME=<iot-hub-name>
IOTHUB_CONNECTION_STRING=""
DEVICES_SAS_DURATION=5184000
```

If `IOTHUB_CONNECTION_STRING` is set, the script uses it with `az ... --login`.
If it is empty, it uses `IOTHUB_NAME` and requires `az login`.

`DEVICES_SAS_DURATION` is in seconds. The script enforces a minimum of 60 days (`5184000`).

## Sensor configuration

Sensor types and counts are defined in `devices/config.yaml`:

```yaml
sensors:
  air-quality-sensor:
    count: 20
    interval: 3.5

  noise-monitor:
    count: 20
    interval: 90

  vibration-sensor:
    count: 20
    interval: 3.5
```

With the current configuration, 60 devices are provisioned.

## Run

From the repo root:

```powershell
python devices\provision_devices.py
```

You can also override the SAS token duration at run time:

```powershell
python devices\provision_devices.py --sas-duration 5184000
```

## Output

The script generates:

```text
devices/devices.json
```

Each record includes:

- `device_id`
- `sensor_type`
- `interval`
- `mqtt.host`
- `mqtt.port`
- `mqtt.client_id`
- `mqtt.username`
- `mqtt.password` with the SAS token
- `mqtt.topic`
- `mqtt.sas_duration`

Example structure:

```json
{
  "device_id": "air-quality-sensor-1",
  "sensor_type": "air-quality-sensor",
  "interval": 3.5,
  "mqtt": {
    "host": "<iot-hub>.azure-devices.net",
    "port": 8883,
    "client_id": "air-quality-sensor-1",
    "username": "<iot-hub>.azure-devices.net/air-quality-sensor-1/?api-version=2021-04-12",
    "password": "SharedAccessSignature ...",
    "topic": "devices/air-quality-sensor-1/messages/events/",
    "sas_duration": 5184000
  }
}
```

## Security

`devices/devices.json` contains active SAS tokens. It must not be pushed to the repository or shared over insecure channels.

The repo's `.gitignore` excludes:

```gitignore
.env
devices/devices.json
devices/*.json
```

If a generated file leaks, regenerate the tokens or rotate the device keys in IoT Hub.

## Local checks

To check the script's syntax without provisioning devices:

```powershell
python -m py_compile devices\provision_devices.py
```

To see the help without creating devices:

```powershell
python devices\provision_devices.py --help
```
