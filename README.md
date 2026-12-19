# IoT Environmental Monitoring on Azure + Databricks

A real-time **environmental monitoring platform** for a metro construction corridor (the fictional *Northwind Metro* in *Metropolis*). Sixty IoT sensors at 20 stations measure **air quality, noise and structural vibration**. They stream telemetry to Azure IoT Hub. A **Delta Live Tables** pipeline on Databricks turns it into regulatory indicators, and a Lakeview dashboard shows them.

The repo includes the infrastructure as code, the sensor simulators (ML models that produce realistic telemetry over MQTT) and the Databricks pipeline and dashboard, deployed with Asset Bundles.

> **Note:** this is an anonymized portfolio version of a real proof of concept. Client names, resource names, identifiers and credentials were replaced with fictitious values, and the original measurement datasets were removed.

---

## Highlights

- **Medallion architecture on Delta Live Tables:**
  - Bronze: Auto Loader with deduplication and watermark.
  - Silver: one table per sensor type, data-quality expectations and quarantine.
  - Gold: **15 tables** of indicators, time series and dashboard views.
- **Declarative, config-driven parsing.** JSONPath→column mappings, thresholds, aggregation windows and Air Quality Index (ICA) breakpoints live in files in a Unity Catalog Volume, not in code.
- **Regulatory calculations:**
  - Air Quality Index (0–500) with piecewise interpolation and pollutant-specific windows, including an O₃ 8h→1h fallback rule.
  - Noise: worst point per station, daily stats and hourly profiles.
  - Vibration: XYZ resultant, dominant axis and margin to the limit.
- **ML-based sensor simulators.** Models trained on historical measurements produce telemetry for 60 devices, published over MQTT/TLS to IoT Hub with SAS tokens.
- **Infrastructure as code.** Bicep modules cover IoT Hub, Databricks (Premium, with Unity Catalog) and its Access Connector, ADLS Gen2, Key Vault, Log Analytics and Application Insights.
- **Databricks Asset Bundles** deploy the catalog, schemas, volume, pipeline, SQL warehouse, dashboard and a time-boxed orchestrator job. The job runs the pipeline in triggered mode every few minutes for a fixed window, then stops it.

---

## Architecture

```mermaid
flowchart LR
    subgraph Edge["Sensor simulators (Python)"]
        M[ML models<br/>air · noise · vibration]
        P[MQTT/TLS publishers<br/>60 devices]
    end

    subgraph Azure
        IOT[Azure IoT Hub]
        L[(ADLS Gen2<br/>landing)]
    end

    subgraph DBX["Databricks · Unity Catalog"]
        B[Bronze<br/>Auto Loader + dedup]
        S[Silver<br/>per-sensor tables<br/>expectations / quarantine]
        G[Gold<br/>15 indicator & time-series tables]
        CFG[(Volume<br/>mappings · thresholds · windows · ICA)]
        D[Lakeview dashboard<br/>Overview · Air · Noise · Vibration]
        J[Orchestrator job<br/>time-boxed triggered runs]
    end

    M --> P --> IOT --> L --> B --> S --> G --> D
    CFG --> S
    CFG --> G
    J -. starts/stops .-> B
```

---

## Components

| Folder | What it does | Main tech |
|---|---|---|
| [`iac-bicep`](./iac-bicep) | Provisions IoT Hub, Databricks workspace and Access Connector, ADLS Gen2, Key Vault and monitoring, with CAF naming (`{abbr}-{company}-{project}-{type}-{env}-{nn}`) | Bicep, Azure CLI |
| [`sensor-simulators`](./sensor-simulators) | Registers devices in IoT Hub, generates SAS-based MQTT configs and runs ML-driven simulators for each sensor type | Python, scikit-learn, MQTT, Azure IoT |
| [`databricks-dlt-monitoring`](./databricks-dlt-monitoring) | DLT pipeline (bronze/silver/gold), configuration files, Lakeview dashboard, orchestrator job and evaluation demo | Databricks, PySpark, DLT, Asset Bundles |

### Gold layer at a glance

| Domain | Tables |
|---|---|
| Air quality | `gold_air_quality_indicators`, `gold_air_quality_ica_timeseries` |
| Noise | `gold_noise_indicators`, `…_by_point`, `…_daily_stats_by_point`, `…_hourly_profile_by_point`, `…_timeseries_by_point` |
| Vibration | `gold_vibration_indicators`, `…_indicators_detail`, `…_timeseries_by_axis` |
| Dashboard | `gold_dashboard_timeseries`, `…_threshold_events`, `…_latest_sensor_status`, `…_unified_view`, `…_station_summary` |

---

## Tech stack

**Azure:** IoT Hub, Databricks (Unity Catalog, Delta Live Tables / Lakeflow, SQL Warehouse, Lakeview), ADLS Gen2, Access Connector, Key Vault, Log Analytics and Application Insights.

**Languages and tools:** Python, PySpark, Bicep, Bash, Databricks Asset Bundles, MQTT and scikit-learn.

---

## Getting started

```bash
# 1. Infrastructure
cd iac-bicep
az deployment sub create -l eastus -f src/main.bicep -p params/poc.bicepparam

# 2. Devices + simulators
cd ../sensor-simulators
python scripts/provision_devices.py          # registers devices, writes devices/devices.json
python simulation/run_all.py --dry-run --limit 1
python simulation/run_all.py                 # real publishing

# 3. Pipeline + dashboard
cd ../databricks-dlt-monitoring
cp deploy/deploy.env.example deploy/deploy.env   # fill in workspace / catalog values
bash deploy/deploy.sh                             # wraps `databricks bundle deploy`
```

Each folder's README has the details: prerequisites, the Unity Catalog storage setup and the dashboard import.

---

## Lessons learned

These are real bugs found and fixed during the project. The full list is in [`databricks-dlt-monitoring/README.md`](./databricks-dlt-monitoring/README.md).

- **Don't `.collect()` a DLT table inside another `@dlt.table` in the same run.** It can return empty or stale data. Read small configuration (thresholds, windows, ICA breakpoints) directly from the Volume.
- **`orderBy` inside a DLT table doesn't guarantee physical order.** Sort at query time, with `ORDER BY status_rank DESC`.
- **Expectations and watermark-based deduplication are a must.** Without them, null stations and duplicate readings slip through.
- **DLT runs one update at a time.** Combine `continuous` mode with per-table trigger intervals, or use an external orchestrator for time-boxed triggered runs.

---

## Repository layout

```
iot-analytics/
├── iac-bicep/                    # Bicep: main.bicep + modules (iothub, databricks, storage, keyvault, monitor)
├── sensor-simulators/            # device provisioning, ML models, MQTT simulators
└── databricks-dlt-monitoring/    # databricks.yml, resources/, src/ (DLT + orchestrator), dashboard/, volume_config_files/
```
