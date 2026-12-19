# Project Summary — Northwind Metro DLT Pipeline (Environmental Monitoring)

This document summarizes everything built so far, so that another AI (or person) can
continue the work without losing context.

## 1. Project goal

Data pipeline on Databricks (Delta Live Tables / Lakeflow Declarative Pipelines) to
monitor, in real time, IoT sensors installed at 20 stations along a south-north
route in Metropolis, measuring:
- **Air quality** (PM10, PM2.5, CO, NO2, O3, SO2)
- **Noise** (LAeq and variants, for up to 5 microphone points per station)
- **Structural vibration** (3 axes X/Y/Z per sensor)

The output feeds a **Databricks (Lakeview) dashboard** for visualization.

## 2. Technical environment

- **Cloud**: Azure
- **Storage Account**: `adlsnorthwindmetropoc` (ADLS Gen2, with Hierarchical Namespace enabled)
- **Containers**: `landing` (raw JSON source), `bronze`, `silver`, `gold` (not currently used for physical location — tables use UC-managed storage)
- **Unity Catalog catalog**: `adbr_northwind_metro_poc_27`
- **Schema**: `iot_northwind_metro_poc`
- **Configuration Volume**: `/Volumes/adbr_northwind_metro_poc_27/default/config_files`
- **Databricks workspace**: `https://adb-0000000000000000.0.azuredatabricks.net`
- **Storage authentication**: native Unity Catalog (Storage Credential + Azure Access Connector + External Locations for `landing`, `bronze`, `silver`, `gold`) — the final version does NOT use an Access Key or Secret Scope (that approach was abandoned once UC permissions were obtained).

## 3. Project origin: 3 sources that were combined

1. **Local pandas project** (original zip `proceso.zip`): Landing→Conformance→Silver→Gold architecture running locally with the Python SDK against ADLS, with declarative per-sensor mappings (`field_mappings/*.json`), a sensor catalog (`SENSOR_STATIONS.md`), thresholds (`thresholds.csv`) and windows (`windows.csv`). It served as inspiration for migrating the logic to DLT.
2. **Migration to DLT** (this project, built in this conversation): Bronze → Silver (per sensor type) → Gold, following the dynamic mapping pattern of the original project.
3. **Teammate's project** (`dashboards.zip`): a parallel project with a Databricks Asset Bundle, regular notebooks (not DLT), its own `northwind_metro_dev` catalog, with a richer Gold layer (real ICA, noise per point, vibration with dominant axis, exceedance log) and a ready-made **Lakeview dashboard** (`metro_monitoring.lvdash.json`). Its Gold logic was migrated to our DLT pipeline, and its dashboard was adapted to point to our tables.

## 4. Configuration files (in the Volume)

| File | Content |
|---|---|
| `air_quality.json`, `noise.json`, `vibration.json` | JSONPath→column mappings per sensor type, with validations |
| `sensor_stations.csv` | 60 rows (20 stations × 3 sensors): device_id, sensor_type, point, station, zone, location_reference, latitude, longitude |
| `thresholds.csv` | Moderate/alert thresholds per domain/metric (Res. 2254-2017, Res. 0627-2006) |
| `windows.csv` | Aggregation window and type (mean/max/energetic) per domain/metric |
| `ica_breakpoints.csv` | ICA 0-500 breakpoints (Res 2254 Table 6) per pollutant/window, with linear interpolation |

## 5. Full table structure (current state)

### Bronze
- `bronze_raw_iot_data`: reads `landing` with Autoloader, deduplicated by `device_id+timestamp+measurementType` (with a 10 min watermark)

### Silver
- `silver_air_quality_readings`, `silver_noise_readings` (with an `@dlt.expect_or_drop` for non-null station), `silver_vibration_axis_readings` (one row per axis)
- `silver_vibration_batches`: combines X/Y/Z into one row (pivot), columns `X_vmax`, `Y_vmax`, `Z_vmax`, etc. (uppercase axis prefix)
- `silver_data_quality_events`: quarantine for unknown `measurementType`
- `silver_sensor_catalog`, `silver_sensor_thresholds`, `silver_sensor_windows`, `silver_ica_breakpoints`: read directly from the Volume CSVs

### Gold (15 tables, all with `spark_conf={"pipelines.trigger.interval": "1 minute"}` for use in Continuous mode — the pipeline can currently run in Triggered or Continuous mode as needed)
- `gold_air_quality_indicators`: latest state per station + `air_dominant_pollutant` + `pm25_limit`/`pm10_limit`
- `gold_air_quality_ica_timeseries`: ICA 0-500 series with piecewise interpolation, special O3 rule (fallback 8h→1h if it exceeds 394 µg/m³)
- `gold_noise_indicators`: picks the **worst point** per station (not just the most recent), includes `noise_worst_point`, `zone`
- `gold_noise_indicators_by_point`: traffic light per individual point
- `gold_noise_daily_stats_by_point`: daily max/min/avg/percentiles
- `gold_noise_hourly_profile_by_point`: average per hour of the day
- `gold_noise_timeseries_by_point`: rolling laeq/max/min series with `aggregation`, `window`, `moderado`, `alerta`, `exceed`
- `gold_vibration_indicators`: XYZ resultant + `dominant_axis` + `vibration_limit` + `vibration_margin_mm_s` + `frequency`
- `gold_vibration_indicators_detail`: same but with the X/Y/Z breakdown
- `gold_vibration_timeseries_by_axis`: rolling series per axis (X/Y/Z/resultant)
- `gold_dashboard_timeseries`: general rolling series (air+noise+vibration) with `window`, `aggregation`, `moderado`, `alerta`, `exceed`
- `gold_dashboard_threshold_events`: exceedance log (unions the 3 series with `exceed=true`)
- `gold_dashboard_latest_sensor_status`: latest data point per individual sensor, classified (`sensor_domain`, `sensor_status`)
- `gold_dashboard_unified_view`: one row per station, with raw air values, dominant pollutant, limits, dominant vibration axis, `status_rank`, `last_event_time`
- `gold_dashboard_station_summary`: summary with `status_rank` (⚠️ you must use `ORDER BY status_rank DESC` when querying — the order is NOT physically preserved in the table)

## 6. Real bugs found and fixed (with evidence, not just code review)

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 1 | `gold_air_quality_indicators` classified everything as "bueno" (good) | `.collect()` on a DLT table computed in the same run inconsistently returned empty/incorrect results | Use `crossJoin` instead of a Python dictionary for thresholds |
| 2 | `gold_dashboard_station_summary` was not sorted | `.orderBy()` inside a DLT table does not guarantee physical order on write | Document that sorting must be done at query time |
| 3 | Noise rows with `station=NULL` slipping through | No validation of the required field | `@dlt.expect_or_drop` |
| 4 | Duplicate rows | No deduplication in Bronze | `dropDuplicates` + `withWatermark` |
| 5 | ICA used the "1h" window instead of "24h" for PM2.5 | Same `.collect()` problem, now on `windows.csv` | `load_windows_dict()`, which reads the CSV directly from the Volume, not via `dlt.read()` |
| 6 | `vibration_timeseries_by_axis` with NULL thresholds | Same pattern on `thresholds.csv` | `load_vibration_thresholds()` / `load_thresholds_dict()` — direct CSV read |
| 7 | `UNRESOLVED_COLUMN: metric` | Column added with `withColumn` but left out of the final `.select()` | Add the missing column to the list |
| 8 | Dashboard: `u.vmax` does not resolve | The teammate's query expected a fallback column that does not exist in our `unified_view` | Remove the `COALESCE` with `vmax`, use only `vibration_vmax_resultant` |
| 9 | Dashboard: `aggregation` does not resolve | Column never migrated to `gold_noise_timeseries_by_point` / `gold_dashboard_timeseries` | Add the `aggregation` column |
| 10 | Dashboard: `window` does not resolve (vibration) | Column was named `window_label` instead of `window` | Rename to `window` |

**General lesson learned**: never use `.collect()` on a DLT-computed table inside another `@dlt.table` function in the same run — read small configuration (thresholds, windows, ICA) **directly from the CSV/Volume**, not via `dlt.read()`.

## 7. Dashboard (Lakeview)

- Teammate's original file: `metro_monitoring.lvdash.json` (25 datasets, referencing `northwind_metro_dev.gold.*` / `.silver.*` / `.config.*`)
- Adapted file: `metro_monitoring_adapted.lvdash.json` — all references rewritten to `adbr_northwind_metro_poc_27.iot_northwind_metro_poc.gold_*` / `silver_*`
- Imported via the Databricks UI: **Dashboards → ⋮ → "Import dashboard from file"**, with a SQL Warehouse assigned
- Verified working (after fixing bugs 8-10) on its 4 pages: Overview, Air Quality, Noise, Vibration

## 8. Automation / Deploy (Databricks Asset Bundles) — IN PROGRESS

Bundle structure defined (not confirmed whether it has been deployed yet):
```
northwind-metro-monitoring/
├── databricks.yml
├── src/
│   ├── my_transformation.py
│   └── orchestrator_iot_2h.py   <- still to be created
├── dashboards/
│   └── metro_monitoring_adapted.lvdash.json
└── resources/
    ├── metro_pipeline.yml
    ├── metro_dashboard.yml
    └── (orchestrator job, pending)
```

**Important findings about concurrency/execution**:
- A DLT pipeline can only run **one update at a time** (guaranteed by Databricks)
- With `continuous: true`, the pipeline stays on 24/7; `spark_conf={"pipelines.trigger.interval": "1 minute"}` was used on the 15 Gold tables so they are not recomputed on every Bronze micro-batch
- **Decision pending implementation**: the user needs the pipeline to run in **Triggered mode, every 3 minutes, for exactly 2 hours, and then stop on its own** — for this, an orchestrator notebook (`orchestrator_iot_2h.py`) was designed (not yet tested) with a loop that fires `start_update` every 3 min and limits itself to 2 hours, run by a Job **with no schedule** (triggered manually).
- Out of the bundle's scope: Access Connector (Azure), Storage Credential, Secret Scope — these are one-time infrastructure, not versioned in the bundle. Supported by bundles (not used yet): `external_locations`, `catalogs`, `schemas` (they require `engine: direct` in `databricks.yml`).

## 9. Current state / next pending step

Right before this summary, the plan was to:
1. Create the `src/orchestrator_iot_2h.py` file (code already designed, not yet written to the workspace)
2. Add the corresponding Job resource in `resources/` (no schedule, manual trigger)
3. Change `resources/metro_pipeline.yml` to `continuous: false`
4. `databricks bundle deploy` has not yet been run with this configuration

## 10. Additional context notes

- The author works at ACME as a Generative AI Engineer, and this is a POC project (Northwind Metro, environmental IoT sensors)
- There is a **first workspace** (`adbr-northwind-metro-poc-dev-27`, without Unity Catalog, running on `hive_metastore`) that was abandoned in favor of this second workspace (`adb-0000000000000000.0`), which does have UC — there may be orphaned data there
- The volume of test data in `landing` is low (a window of a few minutes of synthetic data), so several checks showed "sin_datos" (no data) for stations without active sensors — this is expected, not a bug
