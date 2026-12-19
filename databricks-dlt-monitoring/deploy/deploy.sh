#!/usr/bin/env bash
# End-to-end deploy of the Northwind Metro pipeline: creates the catalog, external locations, schemas,
# the config Volume (and uploads its content), the DLT pipeline, the SQL warehouse and the dashboard.
# Re-runnable: each step is create-if-not-exists or already idempotent on its own.
set -euo pipefail

# Git Bash / MSYS on Windows rewrites arguments that start with "/" (such as Azure Resource IDs,
# e.g. /subscriptions/...) as if they were Windows file paths. This breaks the 'az' commands
# that receive a Resource ID. We do NOT disable it globally because that would also break
# the local path conversion that 'databricks fs cp' does need — az_id() applies
# the fix only to the specific commands that need it.
az_id() { MSYS_NO_PATHCONV=1 az "$@"; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$SCRIPT_DIR/deploy.env"

log() { echo "[deploy] $*"; }
fail() { echo "[deploy] ERROR: $*" >&2; exit 1; }

[[ -f "$ENV_FILE" ]] || fail "$ENV_FILE does not exist. Copy deploy.env.example to deploy.env and fill in the values."
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

for var in AZURE_SUBSCRIPTION_ID AZURE_RESOURCE_GROUP STORAGE_ACCOUNT ACCESS_CONNECTOR_ID \
           STORAGE_CREDENTIAL_NAME LANDING_CONTAINER LANDING_PATH \
           BRONZE_CONTAINER SILVER_CONTAINER GOLD_CONTAINER DEFAULT_CONTAINER \
           DATABRICKS_HOST CATALOG_NAME CONFIG_SCHEMA WAREHOUSE_CLUSTER_SIZE BUNDLE_TARGET; do
  [[ -n "${!var:-}" ]] || fail "Variable $var is missing in $ENV_FILE"
done

command -v az >/dev/null 2>&1 || fail "Azure CLI (az) is not installed. https://learn.microsoft.com/cli/azure/install-azure-cli"
command -v databricks >/dev/null 2>&1 || fail "Databricks CLI is not installed. https://docs.databricks.com/dev-tools/cli/install.html"

# If two versions of the Databricks CLI are installed (e.g. the old pip one + the new one from
# winget/the official installer), the 'databricks' on the PATH may be a version-selection
# wrapper that does NOT propagate the real command's exit code — every "exists/does not exist"
# check in this script would always return "exists". We resolve the real binary once and use it
# throughout the script via db(), never invoking 'databricks' directly.
resolve_databricks_cli() {
  local probe resolved
  probe="$(databricks version 2>&1 || true)"
  resolved="$(echo "$probe" | grep -m1 '^Databricks CLI v.* found at ' | sed -E 's/^Databricks CLI v[^ ]+ found at //')"
  if [[ -n "$resolved" && -x "$resolved" ]]; then
    echo "$resolved"
  else
    command -v databricks
  fi
}
DATABRICKS_CLI="$(resolve_databricks_cli)"
db() { "$DATABRICKS_CLI" "$@"; }

log "Actual Databricks CLI: $DATABRICKS_CLI ($(db version 2>/dev/null | tail -1))"

# --- Azure: session + containers ---
if ! az account show >/dev/null 2>&1; then
  log "No active Azure CLI session, opening login..."
  az login >/dev/null
fi
az account set --subscription "$AZURE_SUBSCRIPTION_ID"

# --- Azure: the resource group and storage account are prerequisites — the script does NOT create them,
#     it only checks that they exist and stops with a clear message if either is missing. ---
az group show --name "$AZURE_RESOURCE_GROUP" >/dev/null 2>&1 \
  || fail "Resource group '$AZURE_RESOURCE_GROUP' does not exist. Create it before running deploy.sh."

az storage account show --name "$STORAGE_ACCOUNT" --resource-group "$AZURE_RESOURCE_GROUP" >/dev/null 2>&1 \
  || fail "Storage account '$STORAGE_ACCOUNT' does not exist in '$AZURE_RESOURCE_GROUP'. Create it first (ADLS Gen2 with HNS enabled — it cannot be enabled later)."

# --- HNS (Hierarchical Namespace) is mandatory for Unity Catalog and CANNOT be enabled
#     after the account is created — fail fast and clearly here, instead of 10 steps later
#     in the middle of 'bundle deploy' with a confusing error (it already happened to us once). ---
HNS_ENABLED="$(az storage account show --name "$STORAGE_ACCOUNT" --resource-group "$AZURE_RESOURCE_GROUP" \
  --query isHnsEnabled -o tsv 2>/dev/null)"
if [[ "$HNS_ENABLED" != "true" ]]; then
  fail "Storage account '$STORAGE_ACCOUNT' does NOT have Hierarchical Namespace (HNS) enabled — it is not a real ADLS Gen2 account. This cannot be fixed on the existing account: you must create a new account with '--hns true' (e.g. az storage account create ... --kind StorageV2 --hns true) and point STORAGE_ACCOUNT in deploy.env to that new account."
fi

# --- Blob Soft Delete is incompatible with the ADLS Gen2 endpoint (dfs.core.windows.net)
#     we use further down (az storage fs ...) — with Soft Delete enabled, those calls
#     fail with "EndpointUnsupportedAccountFeatures". We already hit this once with the original
#     account (see INFRAESTRUCTURA.md); here it is resolved automatically. ---
SOFT_DELETE_ENABLED="$(az storage account blob-service-properties show --account-name "$STORAGE_ACCOUNT" \
  --resource-group "$AZURE_RESOURCE_GROUP" --query deleteRetentionPolicy.enabled -o tsv 2>/dev/null)"
if [[ "$SOFT_DELETE_ENABLED" == "true" ]]; then
  log "Blob Soft Delete is enabled on $STORAGE_ACCOUNT (incompatible with ADLS Gen2) — disabling..."
  az storage account blob-service-properties update --account-name "$STORAGE_ACCOUNT" \
    --resource-group "$AZURE_RESOURCE_GROUP" --enable-delete-retention false --output none
else
  log "Blob Soft Delete is already disabled on $STORAGE_ACCOUNT."
fi

STORAGE_ACCOUNT_ID="$(az storage account show --name "$STORAGE_ACCOUNT" --resource-group "$AZURE_RESOURCE_GROUP" --query id -o tsv)"
[[ -n "$STORAGE_ACCOUNT_ID" ]] || fail "Storage account '$STORAGE_ACCOUNT' was not found in resource group '$AZURE_RESOURCE_GROUP'."

# Note: creating containers and the landing directory (below) requires whoever runs
# this script to have a data role (e.g. "Storage Blob Data Contributor") on the storage
# account, not just control-plane permissions. The script does NOT self-assign it — if it fails on
# permissions, assign it manually in the portal before retrying.

log "Creating containers in $STORAGE_ACCOUNT (idempotent, does not fail if they already exist)..."
az storage container create --name "$LANDING_CONTAINER" --account-name "$STORAGE_ACCOUNT" --auth-mode login --output none
az storage container create --name "$BRONZE_CONTAINER" --account-name "$STORAGE_ACCOUNT" --auth-mode login --output none
az storage container create --name "$SILVER_CONTAINER" --account-name "$STORAGE_ACCOUNT" --auth-mode login --output none
az storage container create --name "$GOLD_CONTAINER" --account-name "$STORAGE_ACCOUNT" --auth-mode login --output none
az storage container create --name "$DEFAULT_CONTAINER" --account-name "$STORAGE_ACCOUNT" --auth-mode login --output none

# --- The folder where IoT Hub drops the JSON files (LANDING_PATH) is a real ADLS Gen2
#     directory (HNS enabled) — if it does not exist, the pipeline fails when starting Autoloader
#     because it cannot find the path. We create it empty; the Hub will fill it with files. ---
LANDING_PATH_TRIMMED="${LANDING_PATH%/}"
if az storage fs directory exists --file-system "$LANDING_CONTAINER" --name "$LANDING_PATH_TRIMMED" \
    --account-name "$STORAGE_ACCOUNT" --auth-mode login --query exists -o tsv 2>/dev/null | grep -qi true; then
  log "Directory '$LANDING_PATH_TRIMMED' already exists in container $LANDING_CONTAINER."
else
  log "Creating directory '$LANDING_PATH_TRIMMED' in container $LANDING_CONTAINER..."
  az storage fs directory create --file-system "$LANDING_CONTAINER" --name "$LANDING_PATH_TRIMMED" \
    --account-name "$STORAGE_ACCOUNT" --auth-mode login --output none
fi

# --- Azure: grant the Access Connector the IAM roles it needs on this storage
#     account (idempotent: if the role is already assigned, it is skipped).
#     Requires whoever runs this script to be Owner or to have the "User Access
#     Administrator" role on the storage account — otherwise 'az role assignment
#     create' fails with AuthorizationFailed. ---
ACCESS_CONNECTOR_PRINCIPAL_ID="$(az_id resource show --ids "$ACCESS_CONNECTOR_ID" --query identity.principalId -o tsv)"
[[ -n "$ACCESS_CONNECTOR_PRINCIPAL_ID" ]] || fail "Could not read identity.principalId from $ACCESS_CONNECTOR_ID. Does it have a system-assigned managed identity?"

log "Assigning IAM roles to the Access Connector on $STORAGE_ACCOUNT (idempotent)..."
for role in "Storage Blob Data Contributor" "Storage Account Contributor" \
            "EventGrid Data Contributor" "Storage Queue Data Contributor"; do
  if [[ -n "$(az_id role assignment list --assignee "$ACCESS_CONNECTOR_PRINCIPAL_ID" --scope "$STORAGE_ACCOUNT_ID" --role "$role" --output tsv 2>/dev/null)" ]]; then
    log "  '$role' was already assigned."
  else
    az_id role assignment create --assignee-object-id "$ACCESS_CONNECTOR_PRINCIPAL_ID" \
      --assignee-principal-type ServicePrincipal --role "$role" --scope "$STORAGE_ACCOUNT_ID" --output none
    log "  '$role' assigned."
  fi
done

# The jobs' 'file_arrival' trigger needs Databricks to be able to create an
# Event Grid event subscription on the storage account. That role goes at the
# resource group level (not the storage account) according to the official Databricks docs:
# https://learn.microsoft.com/en-us/azure/databricks/ingestion/cloud-object-storage/auto-loader/file-notification-mode
AZURE_RESOURCE_GROUP_ID="/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP"
log "Assigning IAM role to the Access Connector on resource group $AZURE_RESOURCE_GROUP (for file_arrival triggers, idempotent)..."
role="EventGrid EventSubscription Contributor"
if [[ -n "$(az_id role assignment list --assignee "$ACCESS_CONNECTOR_PRINCIPAL_ID" --scope "$AZURE_RESOURCE_GROUP_ID" --role "$role" --output tsv 2>/dev/null)" ]]; then
  log "  '$role' was already assigned."
else
  az_id role assignment create --assignee-object-id "$ACCESS_CONNECTOR_PRINCIPAL_ID" \
    --assignee-principal-type ServicePrincipal --role "$role" --scope "$AZURE_RESOURCE_GROUP_ID" --output none
  log "  '$role' assigned."
fi

log "Note: a newly created role assignment can take a few minutes to propagate in Azure AD."
log "If the next step fails on permissions, run deploy.sh again in a few minutes."

# --- Databricks: session ---
export DATABRICKS_HOST
if ! db current-user me >/dev/null 2>&1; then
  log "No active Databricks CLI session for $DATABRICKS_HOST, opening OAuth login..."
  db auth login --host "$DATABRICKS_HOST"
fi

# --- Databricks: storage credential (Access Connector) create-if-not-exists ---
if db storage-credentials get "$STORAGE_CREDENTIAL_NAME" >/dev/null 2>&1; then
  log "Storage credential '$STORAGE_CREDENTIAL_NAME' already exists."
else
  log "Creating storage credential '$STORAGE_CREDENTIAL_NAME'..."
  db storage-credentials create --json "$(cat <<JSON
{
  "name": "$STORAGE_CREDENTIAL_NAME",
  "azure_managed_identity": {"access_connector_id": "$ACCESS_CONNECTOR_ID"}
}
JSON
)" >/dev/null
fi

# --- Dashboard: generate the real file from the template (replaces __CATALOG_NAME__) ---
DASHBOARD_TEMPLATE="$PROJECT_ROOT/dashboard/metro_monitoring.template.lvdash.json"
DASHBOARD_OUT="$PROJECT_ROOT/dashboard/metro_monitoring_adapted.lvdash.json"
log "Generating $DASHBOARD_OUT from the template (catalog: $CATALOG_NAME)..."
sed "s/__CATALOG_NAME__/$CATALOG_NAME/g" "$DASHBOARD_TEMPLATE" > "$DASHBOARD_OUT"

# --- Bundle: catalog, external locations, schemas, volume, pipeline, warehouse, dashboard ---
# DATABRICKS_HOST was already exported above — the CLI uses it for workspace.host (${var...}
# cannot be interpolated in that field).
export BUNDLE_VAR_catalog_name="$CATALOG_NAME"
export BUNDLE_VAR_config_schema="$CONFIG_SCHEMA"
export BUNDLE_VAR_storage_account="$STORAGE_ACCOUNT"
export BUNDLE_VAR_storage_credential_name="$STORAGE_CREDENTIAL_NAME"
export BUNDLE_VAR_access_connector_id="$ACCESS_CONNECTOR_ID"
export BUNDLE_VAR_landing_container="$LANDING_CONTAINER"
export BUNDLE_VAR_landing_path="$LANDING_PATH"
export BUNDLE_VAR_bronze_container="$BRONZE_CONTAINER"
export BUNDLE_VAR_silver_container="$SILVER_CONTAINER"
export BUNDLE_VAR_gold_container="$GOLD_CONTAINER"
export BUNDLE_VAR_default_container="$DEFAULT_CONTAINER"
export BUNDLE_VAR_warehouse_cluster_size="$WAREHOUSE_CLUSTER_SIZE"

cd "$PROJECT_ROOT"
log "Validating bundle (target $BUNDLE_TARGET)..."
db bundle validate -t "$BUNDLE_TARGET"

# --- Adopt (bind) Unity Catalog resources that already exist in the workspace, so that
#     'bundle deploy' updates them instead of trying to create them (and failing). If a resource
#     was left 'bound' from a previous run but no longer exists remotely, it is
#     unbound first so that the next deploy creates it cleanly. ---
adopt_if_exists() {
  local key="$1" exists_check="$2" resource_id="$3"
  if eval "$exists_check" >/dev/null 2>&1; then
    if db bundle deployment bind "$key" "$resource_id" -t "$BUNDLE_TARGET" --auto-approve >/dev/null 2>&1; then
      log "  '$resource_id' -> bound to '$key'."
    else
      log "  '$resource_id' was already bound to '$key' (or the bind does not apply); continuing."
    fi
  else
    db bundle deployment unbind "$key" -t "$BUNDLE_TARGET" >/dev/null 2>&1 || true
    log "  '$resource_id' does not exist yet -> 'bundle deploy' will create it."
  fi
}

log "Checking which Unity Catalog resources already exist (catalog, external locations, schemas)..."
adopt_if_exists "main"          "db catalogs get '$CATALOG_NAME'"                    "$CATALOG_NAME"
adopt_if_exists "ext_loc_landing" "db external-locations get ext-loc-$CATALOG_NAME-landing" "ext-loc-$CATALOG_NAME-landing"
adopt_if_exists "ext_loc_bronze"  "db external-locations get ext-loc-$CATALOG_NAME-bronze"  "ext-loc-$CATALOG_NAME-bronze"
adopt_if_exists "ext_loc_silver"  "db external-locations get ext-loc-$CATALOG_NAME-silver"  "ext-loc-$CATALOG_NAME-silver"
adopt_if_exists "ext_loc_gold"    "db external-locations get ext-loc-$CATALOG_NAME-gold"    "ext-loc-$CATALOG_NAME-gold"
adopt_if_exists "ext_loc_default" "db external-locations get ext-loc-$CATALOG_NAME-default" "ext-loc-$CATALOG_NAME-default"
adopt_if_exists "bronze_schema" "db schemas get '$CATALOG_NAME.bronze'"               "$CATALOG_NAME.bronze"
adopt_if_exists "silver_schema" "db schemas get '$CATALOG_NAME.silver'"               "$CATALOG_NAME.silver"
adopt_if_exists "gold_schema"   "db schemas get '$CATALOG_NAME.gold'"                 "$CATALOG_NAME.gold"
# config_schema/config_files go through the same function: if they do not exist yet with the
# exact expected name (e.g. after a previous failed deploy that created them with another name by
# mistake), any old state is unbound so that 'bundle deploy' creates them cleanly.
adopt_if_exists "config_schema" "db schemas get '$CATALOG_NAME.$CONFIG_SCHEMA'"       "$CATALOG_NAME.$CONFIG_SCHEMA"
adopt_if_exists "config_files"  "db volumes read '$CATALOG_NAME.$CONFIG_SCHEMA.config_files'" "$CATALOG_NAME.$CONFIG_SCHEMA.config_files"

# --- Safety brake: preview the plan and abort if it involves recreating/deleting anything.
#     This is exactly what would have prevented a failed 'recreate' from deleting the
#     catalog in a previous attempt. It only continues automatically if the plan consists of
#     safe creates/updates. ---
log "Generating deployment plan (dry-run) to review before applying..."
PLAN_OUTPUT="$(db bundle plan -t "$BUNDLE_TARGET" 2>&1)" || true
echo "$PLAN_OUTPUT"
# Each resource appears as "<action> <resource.key>" at the start of a line (create/update/
# recreate/delete). We only abort if a line starts with recreate/delete/destroy —
# searching for those words anywhere is NOT enough (the summary "Plan: N to add, 0 to
# change, 0 to delete, ..." always mentions "delete" even when the count is 0).
if echo "$PLAN_OUTPUT" | grep -Eq '^(recreate|delete|destroy) '; then
  fail "The plan includes a recreate/delete on an existing resource. For safety, NOT continuing automatically (this is what deleted the catalog before) — review the plan above and run 'databricks bundle deploy -t $BUNDLE_TARGET' manually if you are sure."
fi

log "Plan OK (only safe creates/updates). Deploying..."
db bundle deploy -t "$BUNDLE_TARGET" --auto-approve

# --- Upload the config Volume content (the 'volumes' resource only creates the empty Volume) ---
VOLUME_PATH="dbfs:/Volumes/$CATALOG_NAME/$CONFIG_SCHEMA/config_files"
log "Uploading volume_config_files/ to $VOLUME_PATH ..."
for f in "$PROJECT_ROOT"/volume_config_files/*; do
  db fs cp "$f" "$VOLUME_PATH/$(basename "$f")" --overwrite
done

log "Done."
log "Catalog: $CATALOG_NAME  |  Schemas: bronze, silver, gold (dedicated containers) + $CONFIG_SCHEMA (metastore)"
log "View deployed resources: databricks bundle summary -t $BUNDLE_TARGET"
