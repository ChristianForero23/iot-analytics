# IaC Accelerator — Bicep

Infrastructure as Code (IaC) using Azure Bicep with the **solution + modules** pattern:
an orchestrator (`main.bicep`) that calls reusable per-service modules.

> **Parameterized guide:** The resource names, commands and examples in this README
> use the values from the `infra/params/poc.bicepparam` file as a reference.
> If you change `empresa`, `proyecto`, `tipo`, `entorno` or `enumerador` in that file,
> all resource names will change automatically. Adjust the commands in this
> README to the real values of your configuration.

---

## Project structure

```
infra/
├─ src/
│  ├─ main.bicep                        # Orchestrator: creates the RG and calls the modules
│  └─ modules/
│     ├─ appservice/
│     │  ├─ plan.bicep                  # Shared App Service Plan (Web App)
│     │  └─ webapp.bicep                # Web App (API / frontend)
│     ├─ communication/
│     │  ├─ email.bicep                 # Email Communication Services + managed domain
│     │  └─ services.bicep              # Azure Communication Services
│     ├─ containerapps/
│     │  ├─ app.bicep                   # Container App *(module commented out)*
│     │  └─ environment.bicep           # Container Apps Environment *(module commented out)*
│     ├─ containerregistry/
│     │  └─ registry.bicep              # Azure Container Registry (ACR)
│     ├─ cosmosdb/
│     │  └─ account.bicep               # Cosmos DB for NoSQL (serverless)
│     ├─ datafactory/
│     │  └─ factory.bicep               # Azure Data Factory — factory (V2) *(library module, not wired into main.bicep)*
│     ├─ eventgrid/
│     │  └─ systemtopic.bicep           # Event Grid System Topic *(module commented out — disabled)*
│     ├─ foundry/
│     │  ├─ deployments.bicep           # Model deployments (gpt-5.4-mini, embeddings)
│     │  ├─ hub.bicep                   # AI Foundry Account (AIServices) + Project
│     │  ├─ openai-account.bicep        # Azure OpenAI account (hub sub-module)
│     │  ├─ project-connection-search.bicep  # Foundry → AI Search connection *(commented out)*
│     │  └─ rbac.bicep                  # Foundry Account RBAC
│     ├─ function/
│     │  ├─ flexfunctionapp.bicep       # Flex Consumption Function App (one per use-case role)
│     │  ├─ flexplan.bicep              # Flex Consumption Plan (1 plan per Function App)
│     │  └─ functionapp.bicep           # Containerized Linux Function App (reference)
│     ├─ keyvault/
│     │  ├─ acs-secrets.bicep           # KV secret: ACS connection string
│     │  ├─ keyvault.bicep              # Key Vault
│     │  ├─ rbac.bicep                  # Key Vault RBAC (Secrets Officer for the developer)
│     │  └─ secrets.bicep               # Secrets: OpenAI, Data Lake, Cosmos, email, etc.
│     ├─ logicapp/
│     │  ├─ connections-sharepoint.bicep  # SharePoint + Azure Blob API Connections (for the SP Logic App)
│     │  ├─ connections.bicep             # ACS Email API Connection (for the email Logic App)
│     │  ├─ logicapp-secrets.bicep        # KV secret: trigger URL of the email Logic App
│     │  ├─ logicapp-sharepoint.bicep     # SP Logic App: poll SharePoint → Data Lake → orchst
│     │  └─ logicapp.bicep               # Email Logic App: sends via ACS
│     ├─ monitor/
│     │  ├─ appinsights.bicep           # Application Insights
│     │  └─ loganalytics.bicep          # Log Analytics Workspace
│     ├─ search/
│     │  └─ aisearch.bicep              # Azure AI Search *(module commented out — disabled)*
│     └─ storage/
│        └─ account.bicep               # Storage Account (ADLS Gen2 or classic Blob)
├─ params/
│  └─ poc.bicepparam                    # Environment values (nw/iot/da/poc/001)
└─ README.md
```

**Design pattern:**
- `main.bicep` = *orchestrator* — knows **which** resources to create and in what order
- `modules/`   = *implementation* — knows **how** to create each resource type
- `params/`    = *configuration*  — values that change per environment or project

---

## Deployed resources

Names are built automatically in `main.bicep` following the abbreviations of the
[Cloud Adoption Framework (CAF)](https://learn.microsoft.com/en-us/azure/cloud-adoption-framework/ready/azure-best-practices/resource-abbreviations)
with the pattern:

```
{abbreviation}-{empresa}-{proyecto}-{tipo}-{entorno}-{enumerador}
```

The following table shows the names generated with the values from `params/poc.bicepparam`
(`empresa=nw`, `proyecto=iot`, `tipo=da`, `entorno=poc`, `enumerador=001`):

| Resource | Generated name | CAF abbreviation |
|---|---|---|
| Resource Group | `rg-nw-iot-da-poc-001` | `rg` |
| Data Lake Storage (ADLS Gen2) | `dlsmbiotdapoc001` | `dls` |
| Storage Account (Blob, Functions) | `stmbiotdapoc001` | `st` |
| Log Analytics Workspace | `log-nw-iot-da-poc-001` | `log` |
| Application Insights | `appi-nw-iot-da-poc-001` | `appi` |
| Azure AI Search | `srch-nw-iot-da-poc-001` | `srch` |
| App Service Plan (Web App) | `asp-nw-iot-da-poc-001` | `asp` |
| Web App | `app-nw-iot-da-poc-001` | `app` |
| Flex Consumption Plans (one per role) | `asp-flex-nw-iot-da-poc-001-{rol}` | `asp` |
| Function Apps (one per role) | `func-nw-iot-da-poc-001-{rol}` | `func` |
| Event Grid System Topic | `evgt-nw-iot-da-poc-001-orchst` | `evgt` | *(module commented out — disabled)* |
| Key Vault | `kv-nw-iot-da-poc-001` | `kv` |
| AI Foundry Account (AIServices) | `hub-nw-iot-da-poc-001` | `hub` |
| AI Foundry Project | `proj-nw-iot-da-poc-001` | `proj` |
| Cosmos DB for NoSQL | `cosmos-nw-iot-da-poc-001` | `cosmos` |
| Container Registry | `crmbiotdapoc001` | `cr` |
| Container Apps Environment | `cae-nw-iot-da-poc-001` | `cae` | *(module commented out)* |
| Container App | `ca-nw-iot-da-poc-001` | `ca` | *(module commented out)* |
| Azure Data Factory | `adf-nw-iot-da-poc-001` | `adf` | *(library module, not wired into main.bicep)* |
| Email Communication Services | `ecs-nw-iot-da-poc-001` | `ecs` |
| Azure Communication Services | `acs-nw-iot-da-poc-001` | `acs` |
| Logic App (email sending) | `logic-email-nw-iot-da-poc-001` | `logic` |
| Logic App (SharePoint upload) | `logic-sp-nw-iot-da-poc-001` | `logic` |
| API Connection (ACS Email) | `apicon-acsemail-nw-iot-da-poc-001` | — |
| API Connection (SharePoint) | `apicon-sp-nw-iot-da-poc-001` | — |
| API Connection (Azure Blob) | `apicon-blob-nw-iot-da-poc-001` | — |

> **Note on Storage Accounts and Data Lake:** Names do not allow hyphens and are limited to 24 characters.
> `dls` = ADLS Gen2 (Hierarchical Namespace enabled, for the medallion pipeline data).
> `st` = classic Blob Storage (no HNS, required by the Azure Functions runtime).

> **Note on Key Vault:** The name uses the compact form `kv-{first 2 letters of empresa}-{proyecto}-...` (e.g. `kv-nw-iot-...`) to respect Key Vault's 24-character limit. The abbreviation is derived automatically from `empresa` in `main.bicep` with `take(empresa, 2)`.

---

## Key concepts

| Concept | Description |
|---|---|
| `targetScope = 'subscription'` | The deployment runs at subscription level, which allows creating Resource Groups |
| `targetScope = 'resourceGroup'` | The deployment runs inside an RG (used in the modules) |
| `module` | Calls another `.bicep` file as a reusable sub-template |
| `scope: resourceGroup(rg.name)` | Tells the module which RG to deploy its resources into |
| `param` | Input value injected at deploy time (comes from the `.bicepparam`) |
| `var` | Internally computed value, derived from the parameters |
| `output` | Value that the deployment exposes when it finishes (queryable with the CLI) |
| `.bicepparam` | Per-environment parameter file; replaces `parameters.json` |

---

## Prerequisites

```bash
# 1. Sign in to Azure
az login

# 2. Select the subscription to deploy into
az account set --subscription "<SUBSCRIPTION_ID>"

# 3. Check that Bicep is installed
az bicep version
# If it is not installed: az bicep install
```

---

## Recommended workflow

### Step 1 — Build (catches syntax errors before touching Azure)

```bash
# Compiles Bicep to ARM JSON and reports linter errors or warnings.
# Creates nothing in Azure, it only validates the code.
az bicep build --file infra/src/main.bicep
```

### Step 2 — What-If (simulates the deployment WITHOUT creating anything in Azure)

```bash
# Pattern — replace <location> and <entorno> with your values:
az deployment sub what-if \
  --location <location> \
  --template-file infra/src/main.bicep \
  --parameters infra/params/<entorno>.bicepparam

# Example (nw/iot/da/poc/001 — eastus):
az deployment sub what-if 
  --location eastus 
  --template-file infra/src/main.bicep 
  --parameters infra/params/poc.bicepparam
```

### Step 3 — Deploy (creates the resources in Azure)

```bash
# Pattern — the --name value is free-form; including the environment is recommended:
az deployment sub create \
  --location <location> \
  --name "<{empresa}-{proyecto}-{tipo}-{entorno}-{enumerador}-deploy>" \
  --template-file infra/src/main.bicep \
  --parameters infra/params/<entorno>.bicepparam

# Example (nw/iot/da/poc/001 — eastus):
az deployment sub create 
  --location eastus 
  --name "mb001" 
  --template-file infra/src/main.bicep 
  --parameters infra/params/poc.bicepparam
```

### Step 4 — Authorize the SharePoint Logic App (post-IaC, manual, one time only)

The `sharepointonline` connection used by the SP Logic App requires **interactive OAuth authorization**.
Without it, the trigger fails with `Connection is not authenticated`.

1. Go to the Azure portal → Resource Group `rg-{empresa}-{proyecto}-...`
2. Open the `Microsoft.Web/connections` resource → `apicon-sp-{name}`
3. Click **Edit API Connection** → **Authorize**
4. Sign in with the Microsoft 365 account that has read access to the configured SharePoint library
5. Save

> This authorization persists indefinitely until the token expires or the account is rotated.
> It is only needed once per environment.

### Step 5 — Publish the Function App image (post-IaC)

The IaC creates the Function App but **does not assign an image**. The indexing pipeline
runs as a Docker container; the image must be published after the infra is deployed.

```bash
# From the repository root, in the folder of the component to publish:
cd <path-to-the-function-app>
./deploy.sh
```

The `deploy.sh` script automatically resolves the names from the deployment outputs
(ACR, Function App, Resource Group). It requires the Bicep deployment to exist with the
name used in `--name` in the previous step.

> **Note:** The Function App exposes a health check endpoint at `/api/health`,
> configured in `siteConfig.healthCheckPath`. Azure pings that endpoint every minute
> to detect unhealthy instances and restart them automatically.

### Query the deployment outputs

```bash
# Pattern — use the same --name as in the 'create' command:
az deployment sub show \
  --name "<deployment-name>" \
  --query properties.outputs

# Example (nw/iot/da/poc/001):
az deployment sub show \
  --name "nw-iot-da-poc-001-deploy" \
  --query properties.outputs
```

---

## Clean up resources (PoC)

```bash
# Pattern:
az group delete --name <rg-{empresa}-{proyecto}-{tipo}-{entorno}-{enumerador}> --yes --no-wait

# Example (nw/iot/da/poc/001):
az group delete --name rg-nw-iot-da-poc-001 --yes --no-wait
```

> For PoCs with a controlled lifecycle, consider **Deployment Stacks**
> (`az stack sub create/delete`), which let you delete all resources
> managed by the stack with a single command.

---

## Purge soft-deleted resources before recreating

Some Azure services have **soft delete** enabled: when the resource is deleted,
Azure retains it in a "deleted" state for a retention period (7-90 days).
If you try to recreate the same resource (same name and region) without purging it first,
the deployment fails.

The affected services in this stack are:

| Service | Name pattern | Error if not purged |
|---|---|---|
| Azure OpenAI | `oai-{empresa}-{proyecto}-{tipo}-{entorno}-{enumerador}` | `FlagMustBeSetForRestore` |
| Key Vault | `kv-{2 letters of empresa}-{proyecto}-{tipo}-{entorno}-{enumerador}` | `ConflictError: vault in deleted state` |

> The commands below use the example values from `params/dev.bicepparam`.
> Replace each name with the one that matches your parameter configuration.

### Step 1 — Delete the Resource Group

```bash
# Pattern (without --no-wait, to wait until it finishes before purging):
az group delete --name <rg-{empresa}-{proyecto}-{tipo}-{entorno}-{enumerador}> --yes

# Example (nw/iot/da/poc/001):
az group delete --name rg-nw-iot-da-poc-001 --yes
```

### Step 2 — Identify soft-deleted resources

```bash
# Lists soft-deleted Cognitive Services (OpenAI) accounts
az cognitiveservices account list-deleted --query "[].{name:name, location:location}" -o table

# Lists soft-deleted Key Vaults
az keyvault list-deleted --query "[].{name:name, location:properties.location}" -o table
```

### Step 3 — Purge Azure OpenAI

```bash
# Pattern (--resource-group is required even if the RG has already been deleted):
az cognitiveservices account purge \
  --name <oai-{empresa}-{proyecto}-{tipo}-{entorno}-{enumerador}> \
  --location <location> \
  --resource-group <rg-{empresa}-{proyecto}-{tipo}-{entorno}-{enumerador}>

# Example (nw/iot/da/poc/001 — eastus):
az cognitiveservices account purge \
  --name oai-nw-iot-da-poc-001 \
  --location eastus \
  --resource-group rg-nw-iot-da-poc-001
```

### Step 4 — Purge Key Vault

```bash
# Pattern:
az keyvault purge \
  --name <kv-{empresa}-{proyecto}-{tipo}-{entorno}-{enumerador}> \
  --location <location>

# Example (nw/iot/da/poc/001 — eastus):
az keyvault purge \
  --name kv-nw-iot-da-poc-001 \
  --location eastus
```

### Step 5 — Redeploy

```bash
# Pattern:
az deployment sub create \
  --location <location> \
  --name "<{empresa}-{proyecto}-{tipo}-{entorno}-{enumerador}-redeploy>" \
  --template-file infra/src/main.bicep \
  --parameters infra/params/<entorno>.bicepparam

# Example (nw/iot/da/poc/001 — eastus):
az deployment sub create \
  --location eastus \
  --name "nw-iot-da-poc-001-redeploy" \
  --template-file infra/src/main.bicep \
  --parameters infra/params/poc.bicepparam
```

> **Note:** The Key Vault purge can take several minutes to propagate.
> If the deployment fails with `ConflictError` right after purging,
> wait 1-2 minutes and try again.

---

## Add a new environment

1. Copy `params/dev.bicepparam` to `params/qa.bicepparam` or `params/prod.bicepparam`
2. Change the `entorno` value and adjust the other values as needed
3. Run the workflow: build -> what-if -> create, pointing to the new params file

---

## Infrastructure change history

This section documents the significant changes applied to the IaC since the initial version,
with direct references to the modified files to make it easier to communicate changes.

---

### [May 26, 2026] SharePoint Logic App: direct call to orchst + Event Grid disabled

**Modified files:**
- `infra/src/modules/logicapp/logicapp-sharepoint.bicep` — Action 3 added
- `infra/src/main.bicep` — Event Grid commented out, Change Feed disabled, `orchstBaseUrl` passed to the SP Logic App

**Description:**

The trigger mechanism of the indexing pipeline was replaced: previously the SP Logic App
uploaded the file to the Data Lake and waited for Event Grid to detect the new blob in order to
trigger the orchst function. Now the SP Logic App calls the orchst HTTP endpoint directly
after uploading the file, removing the dependency on Event Grid.

**Previous flow:**
```
SharePoint → Logic App SP → landing/ → Event Grid → orchst
```

**New flow:**
```
SharePoint → Logic App SP → landing/ → POST /api/start → orchst
```

**Changes in `logicapp-sharepoint.bicep`:**

**Action 3** `Activar_pipeline_de_indexacion` of type `Http` was added:

| Payload field | Runtime value |
|---|---|
| `adls_path` | `landing/{filename}` |
| `file_name` | file name from SharePoint |
| `file_url` | original URL of the file in SharePoint |
| `sharepoint_item_id` | unique ID of the item in SharePoint (enables idempotency: HTTP 409 if already indexed) |
| `library` | name of the SharePoint library |
| `created_at` | UTC timestamp of the run |

New `orchstBaseUrl` parameter — baked in at deploy time from `main.bicep`:
`https://func-{empresa}-{proyecto}-{tipo}-{entorno}-{enumerador}-orchst.azurewebsites.net`

**Changes in `main.bicep`:**

| Aspect | Before | Now |
|---|---|---|
| `enableChangeFeed` on ADLS Gen2 | `true` | `false` — the change log is no longer needed |
| `INDEXING_BLOB_TRIGGER_SOURCE` in orchstSettings | `'EventGrid'` | commented out |
| `alwaysReadyHttpInstances` for orchst | `1` (for the EG handshake) | `0` — standard Flex Consumption |
| `enableEventGridRole` for orchst | `true` | `false` — EG Subscription Contributor role not assigned |
| `egSystemTopic` module | active | commented out |
| `egSystemTopicName` output | active | commented out |

> **Note:** The `eventgrid/systemtopic.bicep` module and its output remain commented out (not deleted)
> to make it easier to re-enable them if the Event Grid pattern is used again in the future.

---

### [Mar 16, 2026] AI Foundry migration: AML Hub → Foundry Account (AIServices)

**Commits:** `01ad8d5`, `020128c`

**Modified files:**
- `infra/src/modules/foundry/hub.bicep` — full refactor of the module
- `infra/src/main.bicep` — removal of the Hub's dedicated storage and simplification of parameters

**Description:**

The AI Foundry module migrated from the classic Azure ML-based model to the new GA model
of Azure AI Foundry, which uses `Microsoft.CognitiveServices/accounts` instead of
`Microsoft.MachineLearningServices/workspaces`.

| Aspect | Previous model (AML Hub) | New model (AIServices) |
|---|---|---|
| Resource type (Foundry) | `MachineLearningServices/workspaces` kind:`Hub` | `CognitiveServices/accounts` kind:`AIServices` |
| Resource type (Project) | `MachineLearningServices/workspaces` kind:`Project` | `CognitiveServices/accounts/projects` |
| Resource type (Connection) | `MachineLearningServices/workspaces/connections` | `CognitiveServices/accounts/connections` |
| API version | `2024-04-01` | `2025-04-01-preview` |
| Dedicated Storage Account | Required (Blob without HNS) | **Removed** — AIServices does not need it |
| Key Vault as a dependency | Required | **Removed** |
| App Insights as a dependency | Required | **Removed** |
| Access portal | ml.azure.com (Azure ML Studio) | foundry.azure.com (new AI Foundry) |
| Agent Service | Not natively supported | **Enabled** (`allowProjectManagement: true`) |
| Managed Identity | No MI of its own for the Hub | **SystemAssigned** on the Foundry Account and on the Project |

**Key properties of the new Foundry Account (`hub.bicep`):**
- `kind: 'AIServices'` — replaces the Azure ML Hub
- `sku.name: 'S0'` — the only SKU available for AIServices
- `allowProjectManagement: true` — enables projects and the Agent Service from the portal
- `customSubDomainName: hubName` — generates the endpoint `https://<hubName>.cognitiveservices.azure.com/`
- `disableLocalAuth: false` — allows authentication with API keys (simplifies dev/poc)
- `identity.type: 'SystemAssigned'` — Managed Identity of the account (Foundry Account and Project)

**Changes in `main.bicep`:**
- The `stgHub` module (classic Blob Storage Account for the Hub) was disabled and left commented out
- The `hubStorageAccountName` variable was removed
- The `foundryHub` module no longer receives `storageAccountId`, `keyVaultId` or `appInsightsId`
- The deployment order comment was updated: step 9 now reads
  "AI Foundry Account (AIServices) + Connection + Project (needs OpenAI Account)"

---

### [Mar 18, 2026] Azure OpenAI Account: custom endpoint enabled

**Commit:** `f89774b`

**Modified file:**
- `infra/src/modules/foundry/openai-account.bicep`

**Description:**

The `customSubDomainName: openAiName` property was added to the Azure OpenAI Account resource.
This enables the `https://{name}.openai.azure.com/` endpoint required by the native
Azure AI Search vectorizer. Without this subdomain the vectorizer cannot authenticate against
the OpenAI account when indexing or searching with embeddings.

---

### [Mar 18, 2026] Key Vault: additional secrets for the AI Search vectorizer

**Commit:** `f89774b`

**Modified file:**
- `infra/src/modules/keyvault/secrets.bicep`

**Description:**

4 new Key Vault secrets were added to support the Azure AI Search vectorizer:

| Secret name in Key Vault | Description |
|---|---|
| `azure-openai-endpoint` | Native Azure OpenAI endpoint (`https://<name>.openai.azure.com/`) |
| `azure-openai-api-key` | Primary API key of the Azure OpenAI account |
| `azure-openai-embedding-deployment` | Name of the embeddings deployment (e.g. `text-embedding-3-large`) |
| `azure-openai-embedding-model-name` | Name of the embeddings model |

The new secrets are fed by two new parameters passed from `main.bicep`:
`openAiNativeEndpoint` (built as `https://<oaiName>.openai.azure.com/`) and
`openAiEmbeddingModelName` (taken from the output of the `deployments.bicep` module).

---

### [Mar 18, 2026] Azure AI Search: semantic search enabled

**Commit:** `f89774b`

**Modified file:**
- `infra/src/modules/search/aisearch.bicep`

**Description:**

The `semanticSearch: 'free'` property was added to the AI Search service.
This enables the L2 semantic reranker (a language model that reorders results
by semantic relevance, beyond pure vector similarity).
The `free` tier includes 1,000 semantic queries per month at no additional cost.
For high-volume production it should be changed to `'standard'`.

---

### [Mar 18, 2026] Cosmos DB: new containers and unified database name

**Commit:** `f89774b`

**Modified file:**
- `infra/src/modules/cosmosdb/account.bicep`

**Description:**

The default value of the `databaseName` parameter changed from `'main'` to `'regulatory-ops-db'`,
aligning it with the name used by the indexing process.

2 new containers, created automatically by the IaC, were added:

| Container | Partition Key | Purpose |
|---|---|---|
| `etl-processing-logs` | `/file_hash` | ETL audit: PDF processing records from the indexing pipeline |
| `agent_chat_history` | `/id` | Agent conversation history (Chainlit) |

> The `regulations` container (main storage for regulatory documents) already existed
> previously. The new containers complement the existing database.

---

### [Mar 13, 2026] Key Vault: ACS secret moved to a dedicated module

**Commits:** `bae52d9`, `473f574`

**Modified / created files:**
- `infra/src/modules/keyvault/acs-secrets.bicep` *(new module)*
- `infra/src/modules/keyvault/secrets.bicep` — conditional ACS logic removed
- `infra/src/main.bicep` — new `acsSecrets` module added

**Description:**

The Azure Communication Services (ACS) connection string secret was moved to a dedicated
module (`acs-secrets.bicep`) to avoid the Bicep linter warning BCP422:
when the `existing` reference to the ACS resource was inside `secrets.bicep` conditionally,
the linter reported that `listKeys()` might not be valid. By moving it to its own
module where `communicationServiceName` is a required (non-conditional) parameter,
the reference becomes unambiguous and the warning goes away.

---

### [Mar 11–16, 2026] Function App: containerization, health check and managed identities

**Commits:** `9dbdff7` (dynamic app settings), `e32bb73` (health check and ACR with MI)

**Modified files:**
- `infra/src/modules/function/functionapp.bicep`
- `infra/src/main.bicep`

**Changes in the `functionapp.bicep` module:**

| Aspect | Before | Now |
|---|---|---|
| App type (`kind`) | `functionapp,linux` | `functionapp,linux,container` |
| Image pull from ACR | Via ACR admin credentials | `acrUseManagedIdentityCreds: true` (no hardcoded credentials) |
| Health check | Not configured | `healthCheckPath: '/api/health'` |
| Additional app settings | Fixed list | Dynamic `appSettings` object (concatenated with the base settings) |
| Managed Identity | `SystemAssigned` (from the start) | Same — no change |
| `AcrPull` role on the ACR | Assigned (from the start) | Same — no change |
| `Key Vault Secrets User` role | Assigned (from the start) | Same — no change |

**Additional app settings configured in `main.bicep` (commit `9dbdff7`):**

| Environment variable | Description |
|---|---|
| `AZURE_SEARCH_INDEX_NAME` | Name of the article-centric index in AI Search |
| `DEFAULT_DOCUMENT_VERSION` | Default document version when it cannot be inferred from the name |
| `APP_PIPELINE_MODE` | Pipeline mode (`units_centric`) |
| `BRONZE_FILESYSTEM_NAME` | Name of the bronze container in the Data Lake |
| `LANDING_DIRECTORY_NAME` | Landing directory in bronze |
| `SILVER_FILESYSTEM_NAME` | Name of the silver container in the Data Lake |
| `GOLD_FILESYSTEM_NAME` | Name of the gold container in the Data Lake |
| `AZURE_COSMOS_AUDIT_DATABASE_NAME` | Cosmos database for the ETL audit |
| `AZURE_COSMOS_AUDIT_CONTAINER_NAME` | Cosmos container for the ETL audit |

---

### [Mar 6, 2026] Initial setup: base modules and managed identities

**Commits:** `870d277` (initial structure), `2213f17` (Key Vault secrets and ADLS containers)

**Created/modified files:**
- `infra/src/main.bicep`
- `infra/src/modules/appservice/webapp.bicep`
- `infra/src/modules/function/functionapp.bicep`
- `infra/src/modules/keyvault/secrets.bicep` *(new in `2213f17`)*
- `infra/src/modules/storage/account.bicep`
- All other modules in `infra/src/modules/`

**Description:**

Base IaC structure with the solution + modules pattern. From the start, the following were configured:

- **Web App and Function App with Managed Identity (`SystemAssigned`)** and automatic RBAC role assignment:
  - `AcrPull` role on the Container Registry (allows pulling Docker images)
  - `Key Vault Secrets User` role on the Key Vault (allows reading secrets without hardcoded credentials)
- **ADLS Gen2 Storage Account** with the `landing`, `bronze`, `silver`, `gold` and `public` containers
- **`secrets.bicep` module** to create in Key Vault all the secrets consumed by the application
  (AI Search, OpenAI, Data Lake, Cosmos DB, email)

