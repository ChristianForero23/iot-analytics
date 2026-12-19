# Post-deploy steps — ingestion layer (IoT Hub → Landing)

The IaC provisions IoT Hub (with MSI), Databricks, Access Connector, Key Vault, ADLS
Gen2 and Monitor. These steps are run **after** the deploy. The names below
are the real ones for the `poc-001` environment; adjust them if you change the naming.

```bash
SUB=$(az account show --query id -o tsv)   # TARGET subscription
RG=rg-nw-iot-da-poc-001
HUB=iot-nw-iot-da-poc-001
SA=dlsmbiotdapoc001
AC=dbwac-nw-iot-da-poc-001
KV=kv-nw-iot-da-poc-001
```

---

## 0. RBAC: MSI → Storage (Storage Blob Data Contributor)

With `assignStorageRbac=false` (poc.bicepparam) the deploy does NOT create these roleAssignments,
because the deployer is usually a Contributor and cannot. They are applied by **an admin with
User Access Administrator/Owner** on the subscription (or on the Storage account).

> ⚠️ **In this environment `az role assignment create` fails with `MissingSubscription`**
> (a CLI bug, not a permissions issue). Use the **ARM REST API** with `az rest`, which does
> work. After granting a new role, RBAC propagation takes a few minutes.

```bash
SA_ID=$(az storage account show -n "$SA" -g "$RG" --query id -o tsv)
HUB_MI=$(az iot hub identity show -n "$HUB" -g "$RG" --query principalId -o tsv)
AC_MI=$(az databricks access-connector show -n "$AC" -g "$RG" --query identity.principalId -o tsv)
RD_SBDC="/subscriptions/${SUB}/providers/Microsoft.Authorization/roleDefinitions/8e3af657-a8ff-443c-a75c-2fe8c4bcb635" # Storage Blob Data Contributor

for MI in "$HUB_MI" "$AC_MI"; do
  GUID=$(cat /proc/sys/kernel/random/uuid 2>/dev/null || powershell -NoProfile -Command "[guid]::NewGuid().ToString()" | tr -d '\r')
  az rest --method put \
    --url "https://management.azure.com${SA_ID}/providers/Microsoft.Authorization/roleAssignments/${GUID}?api-version=2022-04-01" \
    --body "{\"properties\":{\"roleDefinitionId\":\"${RD_SBDC}\",\"principalId\":\"${MI}\",\"principalType\":\"ServicePrincipal\"}}"
done
```

> Alternative: set `assignStorageRbac=true` in poc.bicepparam and redeploy with an
> account that has permissions (Owner) — the deployment itself creates the roleAssignments.

---

## 1. Built-in routing: IoT Hub → Landing (JSON), managed identity auth (KV-first)

> ⚠️ With a managed identity, the CLI requires `--auth-type identityBased` **and**
> `--endpoint-uri` (the Storage blob endpoint). Without them it fails with
> `IH400140 Valid EndpointUri should be provided`.

```bash
BLOB=$(az storage account show -n "$SA" -g "$RG" --query "primaryEndpoints.blob" -o tsv)

az iot hub routing-endpoint create \
  --hub-name "$HUB" -g "$RG" \
  --endpoint-name landing --endpoint-type azurestoragecontainer \
  --endpoint-resource-group "$RG" --endpoint-subscription-id "$SUB" \
  --container landing --encoding json \
  --identity [system] --auth-type identityBased --endpoint-uri "$BLOB" \
  --batch-frequency 100 --chunk-size 100 \
  --ff '{iothub}/{partition}/{YYYY}/{MM}/{DD}/{HH}/{mm}'

az iot hub message-route create \
  --hub-name "$HUB" -g "$RG" \
  --route-name to-landing --source devicemessages \
  --endpoint-name landing --condition true --enabled true
```

> **Readable JSON (not base64):** with `--encoding json`, for the `Body` to be
> stored as JSON rather than base64, each message must be sent with
> `content-type: application/json` and `content-encoding: utf-8` (configure this in
> the device/simulator). The downstream consumer (Databricks Autoloader)
> reads these files as JSON.

Requires the RBAC from step 0 (the IoT Hub MSI needs **Storage Blob Data
Contributor**) for the route to deliver. The endpoint stays in `unknown` health
until the first message flows.

---

## 2. Device registration (SAS) and connection config for the simulators

60 devices are registered with **SAS** identity (symmetric key, the default) across 3 sensor
types: `air-quality-sensor`, `noise-monitor`, `vibration-sensor` (`-1`..`-20`).

**Current approach (PoC): direct SAS connection, no Key Vault.** A
`devices-connection.json` is generated with the MQTT parameters + one SAS token per device
(valid for 60 days, `sas_duration=5184000`), which the simulators consume.

```bash
HOST=$(az iot hub show -n "$HUB" -g "$RG" --query properties.hostName -o tsv)
DUR=5184000; INTERVAL=3.5; API=2021-04-12
OUT=devices-connection.json
echo "[" > "$OUT"; first=1

for kind in air-quality-sensor noise-monitor vibration-sensor; do
  for i in $(seq 1 20); do
    dev="${kind}-${i}"
    az iot hub device-identity create --hub-name "$HUB" -g "$RG" --device-id "$dev" >/dev/null 2>&1 # idempotent
    sas=$(az iot hub generate-sas-token -d "$dev" -n "$HUB" -g "$RG" --du "$DUR" --query sas -o tsv)
    [ $first -eq 1 ] && first=0 || echo "," >> "$OUT"
    cat >> "$OUT" <<JSON
  { "device_id": "$dev", "sensor_type": "$kind", "interval": $INTERVAL,
    "mqtt": { "host": "$HOST", "port": 8883, "client_id": "$dev",
      "username": "$HOST/$dev/?api-version=$API",
      "password": "$sas",
      "topic": "devices/$dev/messages/events/", "sas_duration": $DUR } }
JSON
  done
done
echo "]" >> "$OUT"
```

- **`interval`** (3.5 s) is a uniform default, **adjustable** per sensor.
- **`password`** is the SAS token: **it expires after 60 days**; regenerate it with
  `az iot hub generate-sas-token -d <dev> -n "$HUB" -g "$RG" --du 5184000`.
- ⚠️ `devices-connection.json` **contains credentials** — do not version it or
  publish it on open channels.

> **Future option (Key Vault, KV-first):** instead of distributing the SAS, store each
> device's connection string as a `device-<id>-cs` secret in `$KV` and have the
> simulators read it from there. Requires the **Key Vault Secrets Officer** role on `$KV`.
> ```bash
> cs=$(az iot hub device-identity connection-string show --hub-name "$HUB" --device-id "$dev" --query connectionString -o tsv)
> az keyvault secret set --vault-name "$KV" --name "device-${dev}-cs" --value "$cs" >/dev/null
> ```
