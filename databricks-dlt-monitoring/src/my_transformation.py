import dlt
import json
from pyspark.sql import functions as F
from pyspark.sql.window import Window
from pyspark.sql.types import StructType, StructField, StringType, DoubleType, MapType

# ============================================================
# CONFIGURATION
# ============================================================
# source_path and CONFIG_VOLUME are injected by the DLT pipeline via `configuration` in
# resources/pipeline.yml (see databricks.yml) — this way the bundle is reusable across
# catalogs/storage accounts without touching this file.
source_path = spark.conf.get("bundle.landingPath")
CONFIG_VOLUME = spark.conf.get("bundle.configVolume")

# ============================================================
# HELPERS
# ============================================================
def load_mapping(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def json_path_to_column(json_path: str) -> str:
    parts = json_path.split(".")[1:]
    return "Body." + ".".join(parts)

def field_exists(schema, dotted_path: str) -> bool:
    """Checks whether a nested path (e.g. 'Body.measurement.laeq') exists in the schema
    inferred by Auto Loader. In a new environment, if no message of a given measurement
    type (e.g. noise-level) has arrived yet, that field is not in the schema even though
    the code expects it — without this check, the .select() fails with FIELD_NOT_FOUND and
    that failure blocks resolution of the WHOLE pipeline (including bronze), not just that table."""
    current = schema
    for i, part in enumerate(dotted_path.split(".")):
        if not isinstance(current, StructType):
            return False
        field = next((f for f in current.fields if f.name == part), None)
        if field is None:
            return False
        current = field.dataType
    return True

def select_expr_or_null(base_schema, source_path: str, target_type: str, name: str):
    column_path = json_path_to_column(source_path)
    spark_target_type = spark_type(target_type)
    if field_exists(base_schema, column_path):
        return F.col(column_path).cast(spark_target_type).alias(name)
    return F.lit(None).cast(spark_target_type).alias(name)

def spark_type(target_type: str):
    return {"string": "string", "double": "double", "timestamp": "timestamp"}.get(target_type, "string")

def parse_window_to_seconds(window_str: str) -> int:
    if window_str.endswith("min"):
        return int(window_str.replace("min", "")) * 60
    if window_str.endswith("h"):
        return int(window_str.replace("h", "")) * 3600
    raise ValueError(f"Unsupported window format: {window_str}")

def load_windows_dict():
    rows = (
        spark.read.option("header", "true").option("inferSchema", "true")
        .csv(f"{CONFIG_VOLUME}/windows.csv")
        .filter("is_active = true")
        .collect()
    )
    return {(r["domain"], r["metric"]): (r["window"], r["aggregation"]) for r in rows}

def load_vibration_thresholds():
    rows = (
        spark.read.option("header", "true").option("inferSchema", "true")
        .csv(f"{CONFIG_VOLUME}/thresholds.csv")
        .filter("is_active = true AND domain = 'vibration'")
        .collect()
    )
    return {(r["domain"], r["metric"], r["level"]): float(r["value"]) for r in rows}

def load_thresholds_dict():
    """Reads the full thresholds.csv (all domains), directly from the Volume."""
    rows = (
        spark.read.option("header", "true").option("inferSchema", "true")
        .csv(f"{CONFIG_VOLUME}/thresholds.csv")
        .filter("is_active = true")
        .collect()
    )
    return {(r["domain"], r["metric"], r["level"]): float(r["value"]) for r in rows}

GAS_FACTOR = {"pm10": 1.0, "pm25": 1.0, "co": 1145.603272, "no2": 1881.615542, "o3": 1963.116564, "so2": 2620.286299}
AIR_POLLUTANTS = ["pm10", "pm25", "co", "no2", "o3", "so2"]

POLLUTANT_LABELS = {
    "pm10": "PM10", "pm25": "PM2.5", "co": "CO",
    "no2": "NO2", "o3": "O3", "so2": "SO2",
}
O3_8H_FALLBACK_THRESHOLD = 394.0

def load_ica_breakpoints():
    rows = (
        spark.read.option("header", "true").option("inferSchema", "true")
        .csv(f"{CONFIG_VOLUME}/ica_breakpoints.csv")
        .filter("is_active = true")
        .collect()
    )
    bands_by_key = {}
    for r in rows:
        key = (r["metric"], r["window"])
        bands_by_key.setdefault(key, []).append({
            "band_order": int(r["band_order"]),
            "pc_low": float(r["pc_low"]),
            "pc_high": float(r["pc_high"]),
            "ica_low": float(r["ica_low"]),
            "ica_high": float(r["ica_high"]),
        })
    for bands in bands_by_key.values():
        bands.sort(key=lambda b: b["band_order"])
    return bands_by_key

def ica_from_concentration(conc_col, bands):
    if not bands:
        return F.lit(None).cast("double")
    expr = F.lit(None).cast("double")
    for band in bands:
        span_pc = band["pc_high"] - band["pc_low"]
        if span_pc == 0:
            ica_interp = F.lit(band["ica_low"])
        else:
            ica_interp = (
                (F.lit(band["ica_high"]) - F.lit(band["ica_low"])) / F.lit(span_pc)
            ) * (conc_col - F.lit(band["pc_low"])) + F.lit(band["ica_low"])
        expr = F.when(
            conc_col.isNotNull() & (conc_col >= F.lit(band["pc_low"])) & (conc_col <= F.lit(band["pc_high"])),
            ica_interp,
        ).otherwise(expr)
    max_band = max(bands, key=lambda b: b["pc_high"])
    return F.when(conc_col > F.lit(max_band["pc_high"]), F.lit(500.0)).otherwise(expr)

def ica_category_from_value(ica_col):
    return (
        F.when(ica_col.isNull(), F.lit("sin_datos"))
         .when(ica_col <= 50, F.lit("Buena"))
         .when(ica_col <= 100, F.lit("Aceptable"))
         .when(ica_col <= 150, F.lit("Danina grupos sensibles"))
         .when(ica_col <= 200, F.lit("Danina"))
         .when(ica_col <= 300, F.lit("Muy danina"))
         .otherwise(F.lit("Peligrosa"))
    )

ICA_TS_COLUMNS = ["station", "metric", "metric_label", "event_time", "window", "concentration", "rolling_concentration", "ica_value", "ica_category"]

def extract_threshold_events(ts_df, point_col=None, axis_col=None):
    point_expr = F.col(point_col) if point_col and point_col in ts_df.columns else F.lit(None).cast("string")
    axis_expr = F.col(axis_col) if axis_col and axis_col in ts_df.columns else F.lit(None).cast("string")
    return (
        ts_df.filter(F.col("exceed") == True)  # noqa: E712
        .select(
            F.col("domain"), F.col("station"), point_expr.alias("point"), axis_expr.alias("axis"),
            F.col("metric"), F.col("event_time"), F.col("rolling_value"),
            F.col("moderado"), F.col("alerta"), F.col("exceed"),
        )
    )

def dominant_axis_expr(x_col, y_col, z_col):
    axis_structs = F.array(
        F.struct(x_col.alias("v"), F.lit("X").alias("a")),
        F.struct(y_col.alias("v"), F.lit("Y").alias("a")),
        F.struct(z_col.alias("v"), F.lit("Z").alias("a")),
    )
    present = F.filter(axis_structs, lambda x: x["v"].isNotNull())
    return F.when(F.size(present) > 0, F.element_at(F.sort_array(present, asc=False), 1)["a"])

# ============================================================
# BRONZE — with deduplication
# ============================================================
# Explicit (not inferred) schema of the raw JSON arriving from IoT Hub. With inferSchema
# (even with schemaHints), Auto Loader needs to see at least one file in landing to be
# able to start (CF_EMPTY_DIR_FOR_SCHEMA_INFERENCE if landing is empty). With a fixed schema
# passed in by hand, the pipeline starts without depending on any file being there yet —
# or on which message types have arrived.
# IMPORTANT: if a new field is added to any of the 3 mapping .json files (air_quality/
# vibration/noise), it must be added here too — it is not derived automatically from those
# files.
RAW_IOT_SCHEMA = StructType([
    StructField("EnqueuedTimeUtc", StringType(), True),
    StructField("Properties", MapType(StringType(), StringType()), True),
    StructField("SystemProperties", StructType([
        StructField("connectionDeviceId", StringType(), True),
        StructField("connectionAuthMethod", StringType(), True),
        StructField("connectionDeviceGenerationId", StringType(), True),
        StructField("contentType", StringType(), True),
        StructField("contentEncoding", StringType(), True),
        StructField("enqueuedTime", StringType(), True),
    ]), True),
    StructField("Body", StructType([
        StructField("deviceId", StringType(), True),
        StructField("protocolSelected", StringType(), True),
        StructField("measurementType", StringType(), True),
        StructField("timestamp", StringType(), True),
        StructField("location", StructType([
            StructField("station", StringType(), True),
            StructField("point", StringType(), True),
        ]), True),
        StructField("measurement", StructType([
            # air
            StructField("co", DoubleType(), True),
            StructField("no2", DoubleType(), True),
            StructField("o3", DoubleType(), True),
            StructField("pm10", DoubleType(), True),
            StructField("pm25", DoubleType(), True),
            StructField("so2", DoubleType(), True),
            # vibration
            StructField("axis", StringType(), True),
            StructField("vmax", DoubleType(), True),
            StructField("peakToPeak", DoubleType(), True),
            StructField("frequency", DoubleType(), True),
            StructField("rms", DoubleType(), True),
            StructField("vectorPeak", DoubleType(), True),
            # noise
            StructField("laeq", DoubleType(), True),
            StructField("max", DoubleType(), True),
            StructField("min", DoubleType(), True),
            StructField("laeqi", DoubleType(), True),
            StructField("lzeq", DoubleType(), True),
            StructField("l5", DoubleType(), True),
            StructField("l50", DoubleType(), True),
            StructField("l95", DoubleType(), True),
        ]), True),
    ]), True),
])

@dlt.table(
    name="bronze.bronze_raw_iot_data",
    comment="Raw IoT data from landing, deduplicated by device_id+timestamp+measurementType"
)
def bronze_raw_iot_data():
    raw = (
        spark.readStream
        .format("cloudFiles")
        .option("cloudFiles.format", "json")
        .schema(RAW_IOT_SCHEMA)
        .load(source_path)
        .withColumn("_ingestion_timestamp", F.current_timestamp())
        .withColumn("_source_file", F.col("_metadata.file_path"))
        .withColumn("_dedup_device_id", F.col("Body.deviceId"))
        .withColumn("_dedup_event_time", F.col("Body.timestamp").cast("timestamp"))
        .withColumn("_dedup_measurement_type", F.col("Body.measurementType"))
    )
    return (
        raw
        .withWatermark("_dedup_event_time", "10 minutes")
        .dropDuplicates(["_dedup_device_id", "_dedup_event_time", "_dedup_measurement_type"])
        .drop("_dedup_device_id", "_dedup_event_time", "_dedup_measurement_type")
    )

# ============================================================
# SILVER — quarantine: unknown measurementType
# ============================================================
EXPECTED_MEASUREMENT_TYPES = ["air-quality", "noise-level", "structural-vibration"]

@dlt.table(
    name="silver.silver_data_quality_events",
    comment="Bronze records with an unknown or unmapped measurementType"
)
def silver_data_quality_events():
    return (
        dlt.read_stream("bronze.bronze_raw_iot_data")
        .filter(
            ~F.col("Body.measurementType").isin(EXPECTED_MEASUREMENT_TYPES)
            | F.col("Body.measurementType").isNull()
        )
        .select(
            F.col("Body.deviceId").alias("device_id"),
            F.col("Body.measurementType").alias("measurement_type"),
            F.col("_source_file"),
            F.col("_ingestion_timestamp"),
            F.lit("unknown_measurement_type").alias("error_type"),
        )
    )

# ============================================================
# SILVER — vibration per axis
# ============================================================
vibration_mapping = load_mapping(f"{CONFIG_VOLUME}/vibration.json")
vibration_fields = {**vibration_mapping.get("common_fields", {}), **vibration_mapping.get("fields", {})}

@dlt.table(
    name="silver.silver_vibration_axis_readings",
    comment="Vibration readings per axis, one row per axis/measurement"
)
def silver_vibration_axis_readings():
    base = dlt.read_stream("bronze.bronze_raw_iot_data").filter(
        F.col("Body.measurementType") == "structural-vibration"
    )
    select_exprs = [
        select_expr_or_null(base.schema, spec["source_path"], spec["target_type"], name)
        for name, spec in vibration_fields.items()
    ]
    select_exprs += [
        F.col("EnqueuedTimeUtc").alias("enqueued_time_utc"),
        F.col("_ingestion_timestamp"),
        F.col("_source_file"),
    ]
    return base.select(*select_exprs)

# ============================================================
# SILVER — combined vibration
# ============================================================
@dlt.table(
    name="silver.silver_vibration_batches",
    comment="X/Y/Z axes combined into a single row per sensor and event timestamp"
)
def silver_vibration_batches():
    df = dlt.read("silver.silver_vibration_axis_readings")
    return (
        df.groupBy("device_id", "station", "point", "event_time")
        .pivot("axis", ["X", "Y", "Z"])
        .agg(
            F.first("vmax").alias("vmax"),
            F.first("peak_to_peak").alias("peak_to_peak"),
            F.first("frequency").alias("frequency"),
            F.first("rms").alias("rms"),
            F.first("vector_peak").alias("vector_peak"),
        )
    )

# ============================================================
# SILVER — air-quality per reading
# ============================================================
air_mapping = load_mapping(f"{CONFIG_VOLUME}/air_quality.json")
air_fields = {**air_mapping.get("common_fields", {}), **air_mapping.get("fields", {})}

@dlt.table(
    name="silver.silver_air_quality_readings",
    comment="Air quality readings, one row per measurement"
)
def silver_air_quality_readings():
    base = dlt.read_stream("bronze.bronze_raw_iot_data").filter(
        F.col("Body.measurementType") == "air-quality"
    )
    select_exprs = [
        select_expr_or_null(base.schema, spec["source_path"], spec["target_type"], name)
        for name, spec in air_fields.items()
    ]
    select_exprs += [
        F.col("EnqueuedTimeUtc").alias("enqueued_time_utc"),
        F.col("_ingestion_timestamp"),
        F.col("_source_file"),
    ]
    return base.select(*select_exprs)

# ============================================================
# SILVER — noise per reading, with a non-null station expectation
# ============================================================
noise_mapping = load_mapping(f"{CONFIG_VOLUME}/noise.json")
noise_fields = {**noise_mapping.get("common_fields", {}), **noise_mapping.get("fields", {})}

@dlt.table(
    name="silver.silver_noise_readings",
    comment="Noise readings, one row per measurement"
)
@dlt.expect_or_drop("valid_station", "station IS NOT NULL")
def silver_noise_readings():
    base = dlt.read_stream("bronze.bronze_raw_iot_data").filter(
        F.col("Body.measurementType") == "noise-level"
    )
    select_exprs = [
        select_expr_or_null(base.schema, spec["source_path"], spec["target_type"], name)
        for name, spec in noise_fields.items()
    ]
    select_exprs += [
        F.col("EnqueuedTimeUtc").alias("enqueued_time_utc"),
        F.col("_ingestion_timestamp"),
        F.col("_source_file"),
    ]
    return base.select(*select_exprs)

# ============================================================
# SILVER — reference tables
# ============================================================
@dlt.table(name="silver.silver_sensor_catalog", comment="Sensor catalog (location, station, coordinates)")
def silver_sensor_catalog():
    return (
        spark.read.option("header", "true").option("inferSchema", "true")
        .csv(f"{CONFIG_VOLUME}/sensor_stations.csv")
    )

@dlt.table(name="silver.silver_sensor_thresholds", comment="Regulatory thresholds per domain/metric/level")
def silver_sensor_thresholds():
    return (
        spark.read.option("header", "true").option("inferSchema", "true")
        .csv(f"{CONFIG_VOLUME}/thresholds.csv")
        .withColumn("is_active", F.col("is_active").cast("boolean"))
    )

@dlt.table(name="silver.silver_sensor_windows", comment="Aggregation windows per domain/metric")
def silver_sensor_windows():
    return (
        spark.read.option("header", "true").option("inferSchema", "true")
        .csv(f"{CONFIG_VOLUME}/windows.csv")
        .withColumn("is_active", F.col("is_active").cast("boolean"))
    )

@dlt.table(name="silver.silver_ica_breakpoints", comment="ICA breakpoints (Res 2254 Table 6) per pollutant and window")
def silver_ica_breakpoints():
    return (
        spark.read.option("header", "true").option("inferSchema", "true")
        .csv(f"{CONFIG_VOLUME}/ica_breakpoints.csv")
        .withColumn("is_active", F.col("is_active").cast("boolean"))
    )

# ============================================================
# GOLD — air quality (EXTENDED: + air_dominant_pollutant, pm25_limit, pm10_limit)
# ============================================================
@dlt.table(name="gold.gold_air_quality_indicators", comment="Latest air quality state per station, with dominant pollutant and limits", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_air_quality_indicators():
    air = dlt.read("silver.silver_air_quality_readings")
    catalog = dlt.read("silver.silver_sensor_catalog")
    thresholds_df = dlt.read("silver.silver_sensor_thresholds")
    thr_scalars = load_thresholds_dict()  # only used to build the dominant pollutant ratio; read directly from the Volume

    thr_wide = (
        thresholds_df.filter("is_active = true AND domain = 'air'")
        .groupBy("metric")
        .pivot("level", ["moderado", "alerta"])
        .agg(F.first("value"))
    )

    enriched = air.join(catalog.select("device_id", "station", "zone"), on="device_id", how="left")
    w = Window.partitionBy("station").orderBy(F.col("event_time").desc())
    latest = enriched.withColumn("_rn", F.row_number().over(w)).filter("_rn = 1").drop("_rn")

    for p in AIR_POLLUTANTS:
        factor = GAS_FACTOR.get(p, 1.0)
        thr_row = thr_wide.filter(f"metric = '{p}'").select(
            F.coalesce(F.col("moderado"), F.lit(float("inf"))).alias(f"_thr_{p}_moderado"),
            F.coalesce(F.col("alerta"), F.lit(float("inf"))).alias(f"_thr_{p}_alerta"),
        )
        latest = latest.crossJoin(thr_row)
        ugm3_col = F.col(p) * F.lit(factor)
        latest = latest.withColumn(
            f"{p}_status",
            F.when(ugm3_col > F.col(f"_thr_{p}_alerta"), "alerta")
             .when(ugm3_col > F.col(f"_thr_{p}_moderado"), "moderado")
             .otherwise("bueno")
        ).drop(f"_thr_{p}_moderado", f"_thr_{p}_alerta")

    status_cols = [f"{p}_status" for p in AIR_POLLUTANTS]
    latest = latest.withColumn(
        "air_quality_status",
        F.when(F.array_contains(F.array(*[F.col(c) for c in status_cols]), "alerta"), "alerta")
         .when(F.array_contains(F.array(*[F.col(c) for c in status_cols]), "moderado"), "moderado")
         .otherwise("bueno")
    )

    # --- Dominant pollutant: the one with the highest value/alert_threshold ratio ---
    ratio_structs = []
    for p in AIR_POLLUTANTS:
        factor = GAS_FACTOR.get(p, 1.0)
        alerta_val = thr_scalars.get(("air", p, "alerta"))
        if alerta_val:
            ratio_expr = F.when(F.col(p).isNotNull(), (F.col(p) * F.lit(factor)) / F.lit(alerta_val))
        else:
            ratio_expr = F.lit(None).cast("double")
        ratio_structs.append(F.struct(ratio_expr.alias("r"), F.lit(POLLUTANT_LABELS[p]).alias("p")))
    ratios_arr = F.filter(F.array(*ratio_structs), lambda x: x["r"].isNotNull())
    dominant_expr = F.when(F.size(ratios_arr) > 0, F.element_at(F.sort_array(ratios_arr, asc=False), 1)["p"])

    return (
        latest
        .withColumn("air_dominant_pollutant", dominant_expr)
        .withColumn("pm25_limit", F.lit(thr_scalars.get(("air", "pm25", "alerta"))))
        .withColumn("pm10_limit", F.lit(thr_scalars.get(("air", "pm10", "alerta"))))
    )

# ============================================================
# GOLD — ICA series per pollutant
# ============================================================
@dlt.table(name="gold.gold_air_quality_ica_timeseries", comment="ICA 0-500 series per pollutant and regulatory window (Res 2254)", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_air_quality_ica_timeseries():
    breakpoints = load_ica_breakpoints()
    window_rows = load_windows_dict()

    air = dlt.read("silver.silver_air_quality_readings")
    catalog = dlt.read("silver.silver_sensor_catalog").select("device_id", "station")
    air = air.join(catalog, on="device_id", how="left").withColumn("event_long", F.col("event_time").cast("long"))

    def rolling(seconds, aggregation, conc_col_name):
        w = Window.partitionBy("device_id").orderBy("event_long").rangeBetween(-seconds, 0)
        return F.max(conc_col_name).over(w) if aggregation == "max" else F.avg(conc_col_name).over(w)

    frames = []
    for metric in AIR_POLLUTANTS:
        if metric == "o3":
            continue
        window_label, aggregation = window_rows.get(("air", metric), ("1h", "mean"))
        seconds = parse_window_to_seconds(window_label)
        factor = GAS_FACTOR.get(metric, 1.0)
        part = (
            air.withColumn("concentration", F.col(metric) * F.lit(factor))
            .filter(F.col("concentration").isNotNull())
        )
        bands = breakpoints.get((metric, window_label), [])
        metric_df = (
            part.withColumn("rolling_concentration", rolling(seconds, aggregation, "concentration"))
            .withColumn("ica_value", ica_from_concentration(F.col("rolling_concentration"), bands))
            .withColumn("ica_category", ica_category_from_value(F.col("ica_value")))
            .withColumn("metric", F.lit(metric))
            .withColumn("metric_label", F.lit(POLLUTANT_LABELS[metric]))
            .withColumn("window", F.lit(window_label))
            .select(*ICA_TS_COLUMNS)
        )
        frames.append(metric_df)

    window_8h, agg_8h = window_rows.get(("air", "o3"), ("8h", "mean"))
    seconds_8h = parse_window_to_seconds(window_8h)
    seconds_1h = parse_window_to_seconds("1h")
    factor_o3 = GAS_FACTOR.get("o3", 1.0)
    part_o3 = air.withColumn("concentration", F.col("o3") * F.lit(factor_o3)).filter(F.col("concentration").isNotNull())

    rolling_8h = rolling(seconds_8h, agg_8h, "concentration")
    rolling_1h = rolling(seconds_1h, "mean", "concentration")
    use_1h = rolling_8h > F.lit(O3_8H_FALLBACK_THRESHOLD)

    bands_8h = breakpoints.get(("o3", "8h"), [])
    bands_1h = breakpoints.get(("o3", "1h"), [])

    o3_df = (
        part_o3
        .withColumn("rolling_8h", rolling_8h)
        .withColumn("rolling_1h", rolling_1h)
        .withColumn("rolling_concentration", F.when(use_1h, F.col("rolling_1h")).otherwise(F.col("rolling_8h")))
        .withColumn("window", F.when(use_1h, F.lit("1h")).otherwise(F.lit("8h")))
        .withColumn("ica_value", F.when(use_1h, ica_from_concentration(F.col("rolling_1h"), bands_1h))
                                   .otherwise(ica_from_concentration(F.col("rolling_8h"), bands_8h)))
        .withColumn("ica_category", ica_category_from_value(F.col("ica_value")))
        .withColumn("metric", F.lit("o3"))
        .withColumn("metric_label", F.lit(POLLUTANT_LABELS["o3"]))
        .select(*ICA_TS_COLUMNS)
    )
    frames.append(o3_df)

    out = frames[0]
    for f in frames[1:]:
        out = out.unionByName(f)
    return out

# ============================================================
# GOLD — noise (EXTENDED: worst point per station, + zone)
# ============================================================
@dlt.table(name="gold.gold_noise_indicators", comment="Noise state per station, taking the POINT WITH THE WORST CLASSIFICATION (not just the most recent)", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_noise_indicators():
    noise = dlt.read("silver.silver_noise_readings")
    catalog = dlt.read("silver.silver_sensor_catalog").select("device_id", "zone")
    thresholds_df = dlt.read("silver.silver_sensor_thresholds")

    thr_row = (
        thresholds_df.filter("is_active = true AND domain = 'noise' AND metric = 'laeq'")
        .groupBy("metric")
        .pivot("level", ["moderado", "alerta"])
        .agg(F.first("value"))
        .select(
            F.coalesce(F.col("moderado"), F.lit(65.0)).alias("_thr_moderado"),
            F.coalesce(F.col("alerta"), F.lit(75.0)).alias("_thr_alerta"),
        )
    )

    with_zone = noise.join(catalog, on="device_id", how="left").crossJoin(thr_row)
    with_status = (
        with_zone
        .withColumn(
            "noise_status",
            F.when(F.col("laeq").isNull(), "sin_datos")
             .when(F.col("laeq") > F.col("_thr_alerta"), "alerta")
             .when(F.col("laeq") > F.col("_thr_moderado"), "moderado")
             .otherwise("bueno")
        )
        .withColumn(
            "_status_rank",
            F.when(F.col("noise_status") == "alerta", 3)
             .when(F.col("noise_status") == "moderado", 2)
             .when(F.col("noise_status") == "bueno", 1)
             .otherwise(0)
        )
    )

    # Keep the POINT with the worst classification per station (tie-break: highest laeq, then most recent)
    w = Window.partitionBy("station").orderBy(
        F.col("_status_rank").desc(),
        F.col("laeq").desc_nulls_last(),
        F.col("event_time").desc_nulls_last(),
    )
    worst = with_status.withColumn("_rn", F.row_number().over(w)).filter("_rn = 1").drop("_rn", "_status_rank")

    return (
        worst
        .withColumn("noise_limit_db", F.col("_thr_moderado"))
        .withColumn("noise_margin_db", F.col("laeq") - F.col("_thr_moderado"))
        .withColumnRenamed("point", "noise_worst_point")
        .drop("_thr_moderado", "_thr_alerta")
    )

# ============================================================
# GOLD — noise per microphone point (P1-P5), with zone
# ============================================================
@dlt.table(name="gold.gold_noise_indicators_by_point", comment="Noise traffic light per station and microphone point (P1-P5)", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_noise_indicators_by_point():
    noise = dlt.read("silver.silver_noise_readings")
    catalog = dlt.read("silver.silver_sensor_catalog").select("device_id", "zone")
    thresholds_df = dlt.read("silver.silver_sensor_thresholds")

    thr_row = (
        thresholds_df.filter("is_active = true AND domain = 'noise' AND metric = 'laeq'")
        .groupBy("metric")
        .pivot("level", ["moderado", "alerta"])
        .agg(F.first("value"))
        .select(
            F.coalesce(F.col("moderado"), F.lit(65.0)).alias("_thr_moderado"),
            F.coalesce(F.col("alerta"), F.lit(75.0)).alias("_thr_alerta"),
        )
    )

    with_zone = noise.join(catalog, on="device_id", how="left")
    w = Window.partitionBy("station", "point").orderBy(F.col("event_time").desc())
    latest = with_zone.withColumn("_rn", F.row_number().over(w)).filter("_rn = 1").drop("_rn")
    latest = latest.crossJoin(thr_row)

    return (
        latest
        .withColumn("noise_limit_db", F.col("_thr_moderado"))
        .withColumn("noise_margin_db", F.col("laeq") - F.col("_thr_moderado"))
        .withColumn(
            "noise_status",
            F.when(F.col("laeq") > F.col("_thr_alerta"), "alerta")
             .when(F.col("laeq") > F.col("_thr_moderado"), "moderado")
             .otherwise("bueno")
        )
        .drop("_thr_moderado", "_thr_alerta")
    )

# ============================================================
# GOLD — daily noise statistics per point
# ============================================================
@dlt.table(name="gold.gold_noise_daily_stats_by_point", comment="Daily noise statistics and percentiles per station/point", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_noise_daily_stats_by_point():
    noise = dlt.read("silver.silver_noise_readings").filter(
        F.col("laeq").isNotNull() & F.col("event_time").isNotNull()
    ).withColumn("event_date", F.to_date("event_time"))

    daily = noise.groupBy("station", "point", "event_date").agg(
        F.max("laeq").alias("laeq_max"),
        F.min("laeq").alias("laeq_min"),
        F.avg("laeq").alias("laeq_avg"),
        F.expr("percentile_approx(laeq, 0.5)").alias("p50"),
        F.expr("percentile_approx(laeq, 0.9)").alias("p90"),
        F.expr("percentile_approx(laeq, 0.95)").alias("p95"),
    )

    hour_rank = Window.partitionBy("station", "point", "event_date").orderBy(
        F.col("laeq").desc_nulls_last(), F.col("event_time").desc_nulls_last()
    )
    hour_of_max = (
        noise.withColumn("_rn", F.row_number().over(hour_rank))
        .filter(F.col("_rn") == 1)
        .select("station", "point", "event_date", F.hour("event_time").alias("hour_of_max"))
    )

    return daily.join(hour_of_max, on=["station", "point", "event_date"], how="left")

# ============================================================
# GOLD — hourly noise profile per point
# ============================================================
@dlt.table(name="gold.gold_noise_hourly_profile_by_point", comment="Average noise by hour of day, per station/point", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_noise_hourly_profile_by_point():
    noise = dlt.read("silver.silver_noise_readings").filter(
        F.col("laeq").isNotNull() & F.col("event_time").isNotNull()
    ).withColumn("hour_of_day", F.hour("event_time"))

    return noise.groupBy("station", "point", "hour_of_day").agg(
        F.avg("laeq").alias("avg_laeq"),
        F.count("*").alias("sample_count"),
    )

# ============================================================
# GOLD — noise series per point, with threshold and exceedance (laeq/max/min)
# ============================================================
@dlt.table(name="gold.gold_noise_timeseries_by_point", comment="LAeq/max/min series per point, with threshold and exceedance flag", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_noise_timeseries_by_point():
    window_rows = load_windows_dict()
    thr = load_thresholds_dict()
    noise = dlt.read("silver.silver_noise_readings").withColumn("event_long", F.col("event_time").cast("long"))

    noise_window, _ = window_rows.get(("noise", "laeq"), ("1h", "energetic"))
    seconds = parse_window_to_seconds(noise_window)

    specs = [("laeq", "energetic"), ("max", "max"), ("min", "min")]
    frames = []
    for metric, aggregation in specs:
        moderado = thr.get(("noise", metric, "moderado")) or thr.get(("noise", "laeq", "moderado"))
        alerta = thr.get(("noise", metric, "alerta")) or thr.get(("noise", "laeq", "alerta"))

        # partitionBy("device_id", "point"): a noise device reports several points
        # (M14P1..M14P5) with the same device_id — partitioning only by device_id mixed
        # the device's 5 readings into a single energetic window, "contaminating" each
        # point's rolling_value with the level of the other points of the same sensor.
        w = Window.partitionBy("device_id", "point").orderBy("event_long").rangeBetween(-seconds, 0)
        if aggregation == "energetic":
            rolling = F.lit(10.0) * F.log10(F.avg(F.pow(F.lit(10.0), F.col(metric) / F.lit(10.0))).over(w))
        elif aggregation == "max":
            rolling = F.max(metric).over(w)
        else:
            rolling = F.min(metric).over(w)

        metric_df = (
            noise
            .withColumn("rolling_value", rolling)
            .withColumn("domain", F.lit("noise"))
            .withColumn("metric", F.lit(metric))
            .withColumn("window", F.lit(noise_window))
            .withColumn("aggregation", F.lit(aggregation))
            .withColumn("moderado", F.lit(moderado))
            .withColumn("alerta", F.lit(alerta))
            .withColumn("exceed", F.when(F.lit(alerta).isNull(), F.lit(False)).otherwise(F.col("rolling_value") > F.lit(alerta)))
            .select("domain", "metric", "station", "point", "device_id", "event_time",
                    F.col(metric).cast("double").alias("value"), "rolling_value", "window", "aggregation", "moderado", "alerta", "exceed")
        )
        frames.append(metric_df)

    out = frames[0]
    for f in frames[1:]:
        out = out.unionByName(f)
    return out

# ============================================================
# GOLD — vibration (EXTENDED: + dominant_axis, vibration_limit, vibration_margin_mm_s, frequency)
# ============================================================
@dlt.table(name="gold.gold_vibration_indicators", comment="Latest vibration state per station: XYZ resultant, dominant axis, limit/margin and frequency", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_vibration_indicators():
    batches = dlt.read("silver.silver_vibration_batches")
    thresholds_df = dlt.read("silver.silver_sensor_thresholds")

    thr_row = (
        thresholds_df.filter("is_active = true AND domain = 'vibration' AND metric = 'vmax_resultant'")
        .groupBy("metric")
        .pivot("level", ["moderado", "alerta"])
        .agg(F.first("value"))
        .select(
            F.coalesce(F.col("moderado"), F.lit(4.0)).alias("_thr_moderado"),
            F.coalesce(F.col("alerta"), F.lit(8.0)).alias("_thr_alerta"),
        )
    )

    with_resultant = batches.withColumn(
        "vmax_resultant",
        F.sqrt(
            F.pow(F.coalesce(F.col("X_vmax"), F.lit(0.0)), 2) +
            F.pow(F.coalesce(F.col("Y_vmax"), F.lit(0.0)), 2) +
            F.pow(F.coalesce(F.col("Z_vmax"), F.lit(0.0)), 2)
        )
    ).withColumn(
        "dominant_axis",
        dominant_axis_expr(F.col("X_vmax"), F.col("Y_vmax"), F.col("Z_vmax"))
    )

    w = Window.partitionBy("station").orderBy(F.col("event_time").desc())
    latest = with_resultant.withColumn("_rn", F.row_number().over(w)).filter("_rn = 1").drop("_rn")
    latest = latest.crossJoin(thr_row)

    with_status = (
        latest
        .withColumn("vibration_limit", F.col("_thr_alerta"))
        .withColumn(
            "vibration_status",
            F.when(F.col("vmax_resultant") > F.col("_thr_alerta"), "alerta")
             .when(F.col("vmax_resultant") > F.col("_thr_moderado"), "moderado")
             .otherwise("bueno")
        )
        .withColumn("vibration_margin_mm_s", F.col("vmax_resultant") - F.col("vibration_limit"))
        .drop("_thr_moderado", "_thr_alerta")
    )

    # Frequency of the last axis reported by the station (any of the 3)
    w_axis = Window.partitionBy("station").orderBy(F.col("event_time").desc())
    axis_latest = (
        dlt.read("silver.silver_vibration_axis_readings")
        .withColumn("_rn2", F.row_number().over(w_axis))
        .filter("_rn2 = 1")
        .select("station", "frequency")
    )

    return with_status.join(axis_latest, on="station", how="left")

# ============================================================
# GOLD — vibration detail, with dominant axis
# ============================================================
@dlt.table(name="gold.gold_vibration_indicators_detail", comment="Vibration detail per station with dominant axis (X/Y/Z)", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_vibration_indicators_detail():
    batches = dlt.read("silver.silver_vibration_batches")
    thresholds_df = dlt.read("silver.silver_sensor_thresholds")

    thr_row = (
        thresholds_df.filter("is_active = true AND domain = 'vibration' AND metric = 'vmax_resultant'")
        .groupBy("metric")
        .pivot("level", ["moderado", "alerta"])
        .agg(F.first("value"))
        .select(
            F.coalesce(F.col("moderado"), F.lit(4.0)).alias("_thr_moderado"),
            F.coalesce(F.col("alerta"), F.lit(8.0)).alias("_thr_alerta"),
        )
    )

    with_resultant = batches.withColumn(
        "vmax_resultant",
        F.sqrt(
            F.pow(F.coalesce(F.col("X_vmax"), F.lit(0.0)), 2) +
            F.pow(F.coalesce(F.col("Y_vmax"), F.lit(0.0)), 2) +
            F.pow(F.coalesce(F.col("Z_vmax"), F.lit(0.0)), 2)
        )
    )

    with_dominant = with_resultant.withColumn(
        "dominant_axis",
        dominant_axis_expr(F.col("X_vmax"), F.col("Y_vmax"), F.col("Z_vmax"))
    )

    w = Window.partitionBy("station").orderBy(F.col("event_time").desc())
    latest = with_dominant.withColumn("_rn", F.row_number().over(w)).filter("_rn = 1").drop("_rn")
    latest = latest.crossJoin(thr_row)

    return (
        latest
        .withColumn("vibration_limit", F.col("_thr_alerta"))
        .withColumn(
            "vibration_status",
            F.when(F.col("vmax_resultant") > F.col("_thr_alerta"), "alerta")
             .when(F.col("vmax_resultant") > F.col("_thr_moderado"), "moderado")
             .otherwise("bueno")
        )
        .withColumn("vibration_margin_mm_s", F.col("vmax_resultant") - F.col("vibration_limit"))
        .drop("_thr_moderado", "_thr_alerta")
    )

# ============================================================
# GOLD — vibration time series per axis (X, Y, Z, resultant)
# ============================================================
@dlt.table(name="gold.gold_vibration_timeseries_by_axis", comment="vmax series per X/Y/Z/resultant axis, with thresholds and exceedance flag", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_vibration_timeseries_by_axis():
    window_rows = load_windows_dict()
    thr = load_vibration_thresholds()

    batches = dlt.read("silver.silver_vibration_batches").withColumn(
        "vmax_resultant",
        F.sqrt(
            F.pow(F.coalesce(F.col("X_vmax"), F.lit(0.0)), 2) +
            F.pow(F.coalesce(F.col("Y_vmax"), F.lit(0.0)), 2) +
            F.pow(F.coalesce(F.col("Z_vmax"), F.lit(0.0)), 2)
        )
    ).withColumn("event_long", F.col("event_time").cast("long"))

    axis_specs = [("X", "X_vmax", "vmax"), ("Y", "Y_vmax", "vmax"), ("Z", "Z_vmax", "vmax"), ("resultant", "vmax_resultant", "vmax_resultant")]

    frames = []
    for axis_name, source_col, metric in axis_specs:
        window_label, aggregation = window_rows.get(("vibration", metric), ("5min", "max"))
        seconds = parse_window_to_seconds(window_label)
        moderado = thr.get(("vibration", metric, "moderado"))
        alerta = thr.get(("vibration", metric, "alerta"))

        part = batches.select(
            "station", "point", "device_id", "event_time", "event_long",
            F.col(source_col).cast("double").alias("value")
        ).filter(F.col("value").isNotNull())

        w = Window.partitionBy("device_id").orderBy("event_long").rangeBetween(-seconds, 0)
        rolling = F.max("value").over(w) if aggregation == "max" else F.avg("value").over(w)

        moderado_lit = F.lit(moderado) if moderado is not None else F.lit(None).cast("double")
        alerta_lit = F.lit(alerta) if alerta is not None else F.lit(None).cast("double")

        metric_df = (
            part.withColumn("rolling_value", rolling)
            .withColumn("domain", F.lit("vibration"))
            .withColumn("metric", F.lit(metric))
            .withColumn("axis", F.lit(axis_name))
            .withColumn("window", F.lit(window_label))
            .withColumn("aggregation", F.lit(aggregation))
            .withColumn("moderado", moderado_lit)
            .withColumn("alerta", alerta_lit)
            .withColumn("exceed", F.when(alerta_lit.isNull(), F.lit(False)).otherwise(F.col("rolling_value") > alerta_lit))
            .select("domain", "metric", "station", "point", "axis", "device_id", "event_time", "value", "rolling_value", "window", "aggregation", "moderado", "alerta", "exceed")
        )
        frames.append(metric_df)

    out = frames[0]
    for f in frames[1:]:
        out = out.unionByName(f)
    return out

# ============================================================
# GOLD — general time series (air+noise+vibration), with threshold and exceedance
# ============================================================
@dlt.table(
    name="gold.gold_dashboard_timeseries",
    comment="Rolling time-window average for noise (energetic), air (mean) and vibration (maximum), with thresholds and exceedance flag",
    spark_conf={"pipelines.trigger.interval": "1 minute"}
)
def gold_dashboard_timeseries():
    window_rows = load_windows_dict()
    thr = load_thresholds_dict()

    results = []

    noise_window, noise_agg = window_rows.get(("noise", "laeq"), ("1h", "energetic"))
    seconds = parse_window_to_seconds(noise_window)
    noise = dlt.read("silver.silver_noise_readings").withColumn("_ts", F.col("event_time").cast("long"))
    w_noise = Window.partitionBy("station").orderBy("_ts").rangeBetween(-seconds, 0)
    noise_moderado = thr.get(("noise", "laeq", "moderado"))
    noise_alerta = thr.get(("noise", "laeq", "alerta"))
    noise_ts = (
        noise
        .withColumn("_energy", F.pow(F.lit(10.0), F.col("laeq") / F.lit(10.0)))
        .withColumn("_mean_energy", F.avg("_energy").over(w_noise))
        .withColumn("rolling_value", F.lit(10.0) * F.log10(F.col("_mean_energy")))
        .withColumn("moderado", F.lit(noise_moderado))
        .withColumn("alerta", F.lit(noise_alerta))
        .withColumn("exceed", F.when(F.lit(noise_alerta).isNull(), F.lit(False)).otherwise(F.col("rolling_value") > F.lit(noise_alerta)))
        .select(
            F.lit("noise").alias("domain"),
            F.lit("laeq").alias("metric"),
            "station", "event_time",
            F.lit(noise_window).alias("window"),
            F.lit(noise_agg).alias("aggregation"),
            F.col("rolling_value").alias("value"),
            "rolling_value", "moderado", "alerta", "exceed",
        )
    )
    results.append(noise_ts)

    vib_window, vib_agg = window_rows.get(("vibration", "vmax_resultant"), ("5min", "max"))
    seconds = parse_window_to_seconds(vib_window)
    vib_full = dlt.read("silver.silver_vibration_batches").withColumn("_ts", F.col("event_time").cast("long"))
    vib_full = vib_full.withColumn(
        "vmax_resultant",
        F.sqrt(
            F.pow(F.coalesce(F.col("X_vmax"), F.lit(0.0)), 2) +
            F.pow(F.coalesce(F.col("Y_vmax"), F.lit(0.0)), 2) +
            F.pow(F.coalesce(F.col("Z_vmax"), F.lit(0.0)), 2)
        )
    )
    w_vib = Window.partitionBy("station").orderBy("_ts").rangeBetween(-seconds, 0)
    vib_moderado = thr.get(("vibration", "vmax_resultant", "moderado"))
    vib_alerta = thr.get(("vibration", "vmax_resultant", "alerta"))
    vib_ts = (
        vib_full
        .withColumn("rolling_value", F.max("vmax_resultant").over(w_vib))
        .withColumn("moderado", F.lit(vib_moderado))
        .withColumn("alerta", F.lit(vib_alerta))
        .withColumn("exceed", F.when(F.lit(vib_alerta).isNull(), F.lit(False)).otherwise(F.col("rolling_value") > F.lit(vib_alerta)))
        .select(
            F.lit("vibration").alias("domain"),
            F.lit("vmax_resultant").alias("metric"),
            "station", "event_time",
            F.lit(vib_window).alias("window"),
            F.lit(vib_agg).alias("aggregation"),
            F.col("rolling_value").alias("value"),
            "rolling_value", "moderado", "alerta", "exceed",
        )
    )
    results.append(vib_ts)

    air = dlt.read("silver.silver_air_quality_readings")
    catalog = dlt.read("silver.silver_sensor_catalog").select("device_id", "station")
    air = air.join(catalog, on="device_id", how="left").withColumn("_ts", F.col("event_time").cast("long"))

    for p in AIR_POLLUTANTS:
        p_window, p_agg = window_rows.get(("air", p), ("1h", "mean"))
        seconds = parse_window_to_seconds(p_window)
        factor = GAS_FACTOR.get(p, 1.0)
        w_p = Window.partitionBy("station").orderBy("_ts").rangeBetween(-seconds, 0)
        p_moderado = thr.get(("air", p, "moderado"))
        p_alerta = thr.get(("air", p, "alerta"))
        p_ts = (
            air
            .withColumn("_conc", F.col(p) * F.lit(factor))
            .withColumn("rolling_value", F.avg("_conc").over(w_p))
            .withColumn("moderado", F.lit(p_moderado))
            .withColumn("alerta", F.lit(p_alerta))
            .withColumn("exceed", F.when(F.lit(p_alerta).isNull(), F.lit(False)).otherwise(F.col("rolling_value") > F.lit(p_alerta)))
            .select(
                F.lit("air").alias("domain"),
                F.lit(p).alias("metric"),
                "station", "event_time",
                F.lit(p_window).alias("window"),
                F.lit(p_agg).alias("aggregation"),
                F.col("rolling_value").alias("value"),
                "rolling_value", "moderado", "alerta", "exceed",
            )
        )
        results.append(p_ts)

    out = results[0]
    for r in results[1:]:
        out = out.unionByName(r)
    return out

# ============================================================
# GOLD — threshold exceedance event log
# ============================================================
@dlt.table(name="gold.gold_dashboard_threshold_events", comment="Log of events where the alert threshold was exceeded (air, noise, vibration)", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_dashboard_threshold_events():
    general = dlt.read("gold.gold_dashboard_timeseries")
    noise_by_point = dlt.read("gold.gold_noise_timeseries_by_point")
    vib_by_axis = dlt.read("gold.gold_vibration_timeseries_by_axis")

    frames = [
        extract_threshold_events(general),
        extract_threshold_events(noise_by_point, point_col="point"),
        extract_threshold_events(vib_by_axis, point_col="point", axis_col="axis"),
    ]
    out = frames[0]
    for f in frames[1:]:
        out = out.unionByName(f)
    return out

# ============================================================
# GOLD — latest classified state per individual sensor (EXTENDED: sensor_domain, sensor_status)
# ============================================================
@dlt.table(
    name="gold.gold_dashboard_latest_sensor_status",
    comment="Latest data point of each individual sensor, classified bueno/moderado/alerta/sin_datos (good/moderate/alert/no data)",
    spark_conf={"pipelines.trigger.interval": "1 minute"}
)
def gold_dashboard_latest_sensor_status():
    thr = load_thresholds_dict()

    catalog_for_air = dlt.read("silver.silver_sensor_catalog").select(
        "device_id", "station", "point", "zone", "location_reference", "latitude", "longitude"
    )
    catalog_meta = dlt.read("silver.silver_sensor_catalog").select(
        "device_id", "zone", "location_reference", "latitude", "longitude"
    )

    def latest_by_device(df, extra_partition_cols=None):
        # extra_partition_cols: for noise/vibration a single device_id reports several
        # points/axes (M14P1..M14P5, X/Y/Z) — partitioning only by device_id kept
        # ONLY ONE point/axis per device and discarded the rest. With "point"/"axis" in the
        # partition, each point/axis keeps its own latest reading.
        partition_cols = ["device_id"] + (extra_partition_cols or [])
        w = Window.partitionBy(*partition_cols).orderBy(F.col("event_time").desc())
        return df.withColumn("_rn", F.row_number().over(w)).filter("_rn = 1").drop("_rn")

    # --- AIR (has no station/point of its own: enriched from the catalog) ---
    air = latest_by_device(dlt.read("silver.silver_air_quality_readings")).join(catalog_for_air, on="device_id", how="left")
    level_exprs = []
    for p in AIR_POLLUTANTS:
        factor = GAS_FACTOR.get(p, 1.0)
        alerta_val = thr.get(("air", p, "alerta"), float("inf"))
        moderado_val = thr.get(("air", p, "moderado"), float("inf"))
        ugm3 = F.col(p) * F.lit(factor)
        lvl = (
            F.when(F.col(p).isNull(), F.lit(0))
             .when(ugm3 > F.lit(alerta_val), F.lit(3))
             .when(ugm3 > F.lit(moderado_val), F.lit(2))
             .otherwise(F.lit(1))
        )
        level_exprs.append(lvl)
    worst_level = F.greatest(*level_exprs)
    air_status = (
        F.when(worst_level == 3, "alerta")
         .when(worst_level == 2, "moderado")
         .when(worst_level == 1, "bueno")
         .otherwise("sin_datos")
    )
    air_sensor = air.withColumn("sensor_domain", F.lit("air_quality")).withColumn("sensor_status", air_status)

    # --- NOISE (already has its own station/point: only enriched with zone/lat/long) ---
    noise_alerta = thr.get(("noise", "laeq", "alerta"), float("inf"))
    noise_moderado = thr.get(("noise", "laeq", "moderado"), float("inf"))
    noise = latest_by_device(dlt.read("silver.silver_noise_readings"), ["point"]).join(catalog_meta, on="device_id", how="left")
    noise_sensor = (
        noise.withColumn("sensor_domain", F.lit("noise"))
        .withColumn(
            "sensor_status",
            F.when(F.col("laeq").isNull(), "sin_datos")
             .when(F.col("laeq") > F.lit(noise_alerta), "alerta")
             .when(F.col("laeq") > F.lit(noise_moderado), "moderado")
             .otherwise("bueno")
        )
    )

    # --- VIBRATION (per individual axis, already has its own station/point) ---
    vib_alerta = thr.get(("vibration", "vmax", "alerta"), float("inf"))
    vib_moderado = thr.get(("vibration", "vmax", "moderado"), float("inf"))
    vibration = latest_by_device(dlt.read("silver.silver_vibration_axis_readings"), ["axis"]).join(catalog_meta, on="device_id", how="left")
    vibration_sensor = (
        vibration.withColumn("sensor_domain", F.lit("vibration"))
        .withColumn(
            "sensor_status",
            F.when(F.col("vmax").isNull(), "sin_datos")
             .when(F.col("vmax") > F.lit(vib_alerta), "alerta")
             .when(F.col("vmax") > F.lit(vib_moderado), "moderado")
             .otherwise("bueno")
        )
    )

    all_metric_columns = ["pm10", "pm25", "co", "no2", "o3", "so2", "laeq", "max", "min", "axis", "vmax", "frequency", "rms"]
    base_cols = ["device_id", "sensor_domain", "event_time", "station", "point",
                 "zone", "location_reference", "latitude", "longitude", "sensor_status"]

    def select_sensor(df):
        cols = base_cols + [c for c in all_metric_columns if c in df.columns]
        selected = df.select(*cols)
        for m in all_metric_columns:
            if m not in df.columns:
                selected = selected.withColumn(m, F.lit(None).cast("double"))
        return selected

    return (
        select_sensor(air_sensor)
        .unionByName(select_sensor(noise_sensor))
        .unionByName(select_sensor(vibration_sensor))
    )

# ============================================================
# GOLD — unified dashboard view (EXTENDED: + raw air values, dominant pollutant,
# limits, dominant vibration axis, status_rank, last_event_time)
# ============================================================
@dlt.table(name="gold.gold_dashboard_unified_view", comment="Unified view per station: air + noise + vibration, with severity ranking and last update", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_dashboard_unified_view():
    catalog = dlt.read("silver.silver_sensor_catalog")
    air = dlt.read("gold.gold_air_quality_indicators")
    noise = dlt.read("gold.gold_noise_indicators")
    vibration = dlt.read("gold.gold_vibration_indicators")

    stations = catalog.select("station", "zone", "location_reference", "latitude", "longitude").dropDuplicates(["station"])

    dashboard = (
        stations
        .join(air.select(
            "station", F.col("event_time").alias("air_last_event_time"),
            "pm10", "pm25", "co", "no2", "o3", "so2",
            "air_quality_status", "air_dominant_pollutant", "pm25_limit", "pm10_limit",
        ), on="station", how="left")
        .join(noise.select(
            "station", F.col("event_time").alias("noise_last_event_time"),
            "laeq", "max", "min", "noise_status", "noise_limit_db", "noise_margin_db",
        ), on="station", how="left")
        .join(vibration.select(
            "station", F.col("event_time").alias("vibration_last_event_time"),
            F.col("vmax_resultant").alias("vibration_vmax_resultant"),
            F.col("dominant_axis").alias("vibration_dominant_axis"),
            "vibration_limit", "vibration_status",
        ), on="station", how="left")
    )

    for c in ["air_quality_status", "noise_status", "vibration_status"]:
        dashboard = dashboard.withColumn(c, F.coalesce(F.col(c), F.lit("sin_datos")))

    rank_expr = F.greatest(
        F.when(F.col("air_quality_status") == "alerta", 3).when(F.col("air_quality_status") == "moderado", 2).when(F.col("air_quality_status") == "bueno", 1).otherwise(0),
        F.when(F.col("noise_status") == "alerta", 3).when(F.col("noise_status") == "moderado", 2).when(F.col("noise_status") == "bueno", 1).otherwise(0),
        F.when(F.col("vibration_status") == "alerta", 3).when(F.col("vibration_status") == "moderado", 2).when(F.col("vibration_status") == "bueno", 1).otherwise(0),
    )

    return (
        dashboard
        .withColumn(
            "overall_status",
            F.when(rank_expr == 3, "alerta").when(rank_expr == 2, "moderado").when(rank_expr == 1, "bueno").otherwise("sin_datos")
        )
        .withColumn("status_rank", rank_expr)
        .withColumn(
            "last_event_time",
            F.greatest(
                F.coalesce(F.col("air_last_event_time"), F.lit(None).cast("timestamp")),
                F.coalesce(F.col("noise_last_event_time"), F.lit(None).cast("timestamp")),
                F.coalesce(F.col("vibration_last_event_time"), F.lit(None).cast("timestamp")),
            )
        )
    )

# ============================================================
# GOLD — summary per station (simplified: reuses status_rank/last_event_time from unified_view)
# ============================================================
@dlt.table(name="gold.gold_dashboard_station_summary", comment="Summary per station with status_rank and last_event_time. IMPORTANT: when querying, add ORDER BY status_rank DESC", spark_conf={"pipelines.trigger.interval": "1 minute"})
def gold_dashboard_station_summary():
    dashboard = dlt.read("gold.gold_dashboard_unified_view")
    return dashboard.select(
        "station", "zone", "overall_status", "status_rank", "last_event_time",
        "air_quality_status", "noise_status", "vibration_status",
    )
