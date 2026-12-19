# Databricks + Azure Configuration — Northwind Metro POC IoT Pipeline

Reference document with all the configuration done to enable the medallion dataloader/pipeline (Bronze → Silver → Gold) with Unity Catalog and dedicated storage in Azure.

---

## 1. Azure resources

### Storage Account
- **Name**: `adlsnorthwindmetropoc`
- **Critical requirement**: it must have **Hierarchical Namespace (HNS)** enabled (that is, be a real ADLS Gen2 account, not flat Blob Storage). HNS can only be enabled when the account is created, not afterwards.
- **Containers created**:
  - `landing` — source of the raw JSON files (they arrive partitioned by date, e.g. `ioth-northwind-metro-poc-dev-27/01/2026/07/04/00/00.json`)
  - `bronze`
  - `silver`
  - `gold`

### Access Connector for Azure Databricks
- **Name**: `ac-adlsnorthwindmetropoc` (or the assigned name)
- **Purpose**: managed identity that Databricks uses to authenticate against the Storage Account, required by Unity Catalog.
- **Same resource group and region** as the Storage Account.

### IAM roles assigned to the Access Connector (on the Storage Account)
Assigned in: Storage Account → **Access control (IAM)** → Add role assignment → Managed identity → select the Access Connector.

| Role | Purpose |
|---|---|
| Storage Blob Data Contributor | Read/write blobs |
| Storage Account Contributor | Account management, required for file events |
| EventGrid EventSubscription Contributor | Create event subscriptions (file events) |
| Storage Queue Data Contributor | Event queue used by Autoloader for notifications |

### Required Resource Provider
- **`Microsoft.EventGrid`** must be **registered** in the Azure subscription.
- Register it in: Azure Portal → **Subscriptions** → your subscription → **Resource providers** → search for `Microsoft.EventGrid` → **Register**.
- Without this registration, creating External Locations fails when trying to provision file events (error `Microsoft.EventGrid is not registered...`).

---

## 2. Databricks configuration (Unity Catalog)

> Note: this configuration only applies to the workspace that has **Unity Catalog enabled** (`adb-0000000000000000.0.azuredatabricks.net`, catalog `adbr_northwind_metro_poc_27`). The first workspace used (`adbr-northwind-metro-poc-dev-27`) did not have UC enabled (it ran on `hive_metastore`), so Storage Credentials/External Locations do not apply there.

### Storage Credential
- **Name**: `cred-adlsnorthwindmetropoc`
- **Type**: Azure Managed Identity
- **Configuration**: points to the Access Connector's **Resource ID**:
  ```
  /subscriptions/<sub-id>/resourceGroups/<rg-name>/providers/Microsoft.Databricks/accessConnectors/<connector-name>
  ```
- Created from: Catalog Explorer → **External Data** → **Credentials** → **Create credential**

### External Locations
Created from: Catalog Explorer → **External Data** → **External Locations** → **Create location**, using the Storage Credential above.

| Name | URL | Container |
|---|---|---|
| `ext-loc-landing` | `abfss://landing@adlsnorthwindmetropoc.dfs.core.windows.net/` | landing (source) |
| `ext-loc-bronze` | `abfss://bronze@adlsnorthwindmetropoc.dfs.core.windows.net/` | bronze |
| `ext-loc-silver` | `abfss://silver@adlsnorthwindmetropoc.dfs.core.windows.net/` | silver |
| `ext-loc-gold` | `abfss://gold@adlsnorthwindmetropoc.dfs.core.windows.net/` | gold |

### Catalog and Schemas
- **Catalog**: `adbr_northwind_metro_poc_27`
- **UC limitation**: you cannot specify a custom `path`/location per **individual table** inside a DLT pipeline. The physical location is defined at the **schema** level.
- **Adopted solution**: create one schema per medallion layer, each with its own storage location pointing to its corresponding External Location:

| Schema | Storage location |
|---|---|
| `bronze` | `abfss://bronze@adlsnorthwindmetropoc.dfs.core.windows.net/` |
| `silver` | `abfss://silver@adlsnorthwindmetropoc.dfs.core.windows.net/` |
| `gold` | `abfss://gold@adlsnorthwindmetropoc.dfs.core.windows.net/` |

Created from: Catalog Explorer → catalog `adbr_northwind_metro_poc_27` → **Create schema** → specifying the "Storage location" for each one.

---

## 3. DLT pipeline (Delta Live Tables)

- **Pipeline name**: `pipeline-iot-medallion`
- **Mode**: Triggered (not Continuous), so that no cluster is left running 24/7
- **Destination**: catalog `adbr_northwind_metro_poc_27`
- **Data source**: `abfss://landing@adlsnorthwindmetropoc.dfs.core.windows.net/ioth-northwind-metro-poc-dev-27/`
- **Authentication**: managed automatically by Unity Catalog via Storage Credential + External Locations — **no `spark.conf.set` or manual Access Key required**.

### Pipeline tables

| Layer | Table | Content |
|---|---|---|
| Bronze | `bronze.raw_iot_data` | Raw data read with Autoloader (`cloudFiles`), with the metadata columns `_ingestion_timestamp` and `_source_file` |
| Silver | `silver.iot_data` | `Body` field (already inferred as a struct by Autoloader) broken out into flat columns: `device_id`, `location_point`, `location_station`, `l5`, `l50`, `l95`, `laeq`, `laeqi`, `lzeq`, `max_value`, `min_value`, `measurement_type`, `protocol_selected`, `event_timestamp`, `enqueued_time_utc` |
| Gold | `gold.iot_data` | Copy of Silver for now, business aggregations pending |

### Technical notes on the code
- `input_file_name()` **is not compatible with Unity Catalog** — replaced by `col("_metadata.file_path")`.
- Autoloader with `cloudFiles.inferColumnTypes = true` already infers the nested `Body` JSON as a `struct`, so **`from_json` is not needed** — fields are accessed directly with `col("Body.field.subfield")`.
- `cloudFiles.schemaEvolutionMode = "addNewColumns"` lets the schema evolve if new fields arrive in the source JSON.

---

## 4. Incremental behavior (how ingestion works)

- Autoloader (`cloudFiles`) keeps a **checkpoint** per table that records which files have already been processed.
- On each pipeline run, **only the new files** detected since the last run are processed — history is not reprocessed.
- This cascades: Bronze detects new files in `landing` → Silver processes only the new rows from Bronze → Gold processes only the new rows from Silver.
- **Full Refresh All** is the exception: it deletes checkpoints and tables and reprocesses the entire history from scratch. It is used when the transformation logic or the physical location of the tables changes, not in normal operation.
- Empirical validation: compare `count(*)` before/after uploading a test file, or check `DESCRIBE HISTORY <table>` to confirm the `numOutputRows` of each operation.

---

## 5. Errors found and their solutions (log)

| Error | Cause | Solution |
|---|---|---|
| `FileAlreadyExistsException` / `BlobStorageEvents or SoftDelete` | Soft Delete enabled on the Storage Account, incompatible with the `dfs.core.windows.net` endpoint | Disable Soft Delete (Storage Account → Data protection) |
| `CONFIG_NOT_AVAILABLE.WITHOUT_SUGGESTION` with `fs.azure.account.key...` | A cluster in Shared/Serverless mode blocks `spark.conf.set` of storage keys | Use a cluster in "Single User" mode, or migrate to authentication via Unity Catalog (Storage Credential) |
| `403 AuthenticationFailed` / "Server failed to authenticate the request" | Access Key copied incorrectly (spaces, incomplete key) when saving the secret | Copy the key again with the copy button in the Azure Portal and re-save the secret with `--string-value` |
| `input_file_name are not supported in Unity Catalog` | Function deprecated under UC | Replace with `col("_metadata.file_path")` |
| `Cannot resolve "from_json(Body)"` — Body is already a STRUCT | Autoloader had already inferred `Body` as a struct, not a string | Remove `from_json`, access directly with `col("Body.field")` |
| `null` columns mixed with new data in Silver | Schema changes accumulated across runs (Delta keeps old columns) | Run **Full Refresh All** |
| `Hierarchical namespace (HNS) disabled` | The Storage Account is not a real ADLS Gen2 account | Create a new Storage Account with HNS enabled from the start (it cannot be enabled later) |
| `File event permissions not verified` — missing IAM roles | The Access Connector was missing roles to provision Event Grid/Queues | Assign the 4 IAM roles listed in section 1 |
| `Microsoft.EventGrid is not registered in Azure Subscription` | Resource Provider not registered in the subscription | Register `Microsoft.EventGrid` in Subscriptions → Resource providers |
| `Cannot specify an explicit path for a table when using Unity Catalog` | UC does not allow a custom `path` per individual table in DLT | Define the storage location at the **schema** level (one per layer: bronze/silver/gold), not per table |
| `Quota Exhaustion` when launching the pipeline cluster | Insufficient VM quota in the subscription/region | Switch to a smaller node type in the pipeline's compute configuration, or request a quota increase in Azure |

---

## 6. Pending items / next steps

- [ ] Confirm the exact syntax supported by DLT to qualify tables with a schema (`name="bronze.raw_iot_data"` vs an alternative configuration) after creating the 3 schemas with their locations.
- [ ] Run **Full Refresh All** once the code has been migrated to the new schema structure.
- [ ] Define real business transformations for Silver (cleansing/validation) and Gold (aggregations); they are currently direct copies of the previous layer.
- [ ] Define the pipeline execution trigger in production: scheduled Job vs File Arrival Trigger.
- [ ] Evaluate whether data needs to be migrated from the first Storage Account (`dlsnorthwindmetropocdev27`, without UC) if that initial POC is discontinued in favor of this second workspace.
