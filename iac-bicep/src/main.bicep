// =============================================================================
// MAIN ORCHESTRATOR — main.bicep
// =============================================================================
// Project   : nw / iot (IoT Homologation POC on Azure — Northwind metro)
// Scope     : the estimate (ExportedEstimate.xlsx). Exactly 6 services:
//   IoT Hub (S1) · ADLS Gen2 (medallion Data Lake) · Key Vault · Databricks (premium)
//   · Databricks Access Connector · Azure Monitor (Log Analytics + App Insights).
//
// ORDER (Bicep resolves dependencies through outputs):
//   1. Resource Group
//   2. ADLS Gen2 (dls) + Key Vault + Log Analytics        (in parallel)
//   3. Application Insights                                (needs Log Analytics)
//   4. IoT Hub (+RBAC storage) · Databricks · Access Connector (+RBAC storage)
//   5. KV secrets (datalake + iothub-hostname)             (needs KV, storage, IoT Hub)
//   6. Key Vault RBAC for the developer                    (optional)
// =============================================================================

targetScope = 'subscription'

// =============================================================================
// PARAMETERS — IDENTITY
// =============================================================================
@description('Short identifier of the company/client. E.g.: nw (Northwind Metro).')
param empresa string

@description('Short name of the project or workload. E.g.: iot.')
param proyecto string

@description('Workload type that classifies the purpose of the project.')
@allowed([
  'ia'    // Artificial Intelligence
  'da'    // Data & Analytics
  'mvp'   // Minimum Viable Product
  'app'   // Business application
  'plat'  // Shared platform / infrastructure
  'ops'   // Operations / DevOps
  'data'  // Data / analytics / ML
  'int'   // Integrations
])
param tipo string

@description('Deployment environment.')
@allowed(['poc', 'dev', 'qa', 'prod'])
param entorno string

@description('2-3 digit enumerator. E.g.: 001.')
@minLength(2)
@maxLength(3)
param enumerador string

@description('Azure region. E.g.: eastus.')
param location string

@description('Tag map applied to all resources.')
param tags object

@description('Developer Object ID for Key Vault Secrets Officer. Empty = not assigned.')
param developerObjectId string = ''

// =============================================================================
// PARAMETERS — SERVICE CONFIGURATION (adjustable per environment)
// =============================================================================
@description('IoT Hub SKU. S1 per the estimate.')
param iotHubSku string = 'S1'

@description('IoT Hub units.')
param iotHubUnits int = 1

@description('Databricks SKU. premium (Unity Catalog) per the estimate.')
@allowed(['standard', 'premium', 'trial'])
param databricksSku string = 'premium'

@description('Create the roleAssignments (IoT Hub / Access Connector MSI -> Storage). true requires the deployer to be Owner/User Access Administrator; false leaves them as a post-deploy admin step (POST-DEPLOY.md).')
param assignStorageRbac bool = true

@description('Log Analytics retention days. Min 30, Max 730.')
@minValue(30)
@maxValue(730)
param logRetentionDays int = 30

// =============================================================================
// VARIABLES — NAMES (ACME / CAF standard)
// =============================================================================
var rgName = toLower('rg-${empresa}-${proyecto}-${tipo}-${entorno}-${enumerador}')

// ADLS Gen2 (medallion Data Lake). 24-char limit: dls+nw+iot+da+poc+001 = 16. OK.
var storageAccountName = toLower('dls${empresa}${proyecto}${tipo}${entorno}${enumerador}')

// Monitoring
var logName  = toLower('log-${empresa}-${proyecto}-${tipo}-${entorno}-${enumerador}')
var appiName = toLower('appi-${empresa}-${proyecto}-${tipo}-${entorno}-${enumerador}')

// Key Vault: compact form (first 2 letters of empresa) to fit in 24 chars.
var kvName = toLower('kv-${take(empresa, 2)}-${proyecto}-${tipo}-${entorno}-${enumerador}')

// IoT Hub / Databricks / Access Connector
var iotHubName = toLower('iot-${empresa}-${proyecto}-${tipo}-${entorno}-${enumerador}')
var dbwName    = toLower('dbw-${empresa}-${proyecto}-${tipo}-${entorno}-${enumerador}')
var dbwAcName  = toLower('dbwac-${empresa}-${proyecto}-${tipo}-${entorno}-${enumerador}')

// =============================================================================
// RESOURCE GROUP
// =============================================================================
resource rg 'Microsoft.Resources/resourceGroups@2024-11-01' = {
  name: rgName
  location: location
  tags: tags
}

// =============================================================================
// MODULES
// =============================================================================

// --- [1] ADLS Gen2 — medallion Data Lake (landing/bronze/silver/gold) ---------
module stg 'modules/storage/account.bicep' = {
  name: 'deploy-${storageAccountName}'
  scope: resourceGroup(rg.name)
  params: {
    storageAccountName: storageAccountName
    location: location
    tags: tags
    containers: [
      { name: 'landing', publicAccess: 'None' }  // landing zone: raw telemetry (JSON) from IoT Hub
      { name: 'bronze',  publicAccess: 'None' }
      { name: 'silver',  publicAccess: 'None' }
      { name: 'gold',    publicAccess: 'None' }
    ]
    allowBlobPublicAccess: false
    isHnsEnabled: true      // ADLS Gen2 (medallion Data Lake)
    enableChangeFeed: false
  }
}

// --- [2] Key Vault -----------------------------------------------------------
module kv 'modules/keyvault/keyvault.bicep' = {
  name: 'deploy-${kvName}'
  scope: resourceGroup(rg.name)
  params: {
    keyVaultName: kvName
    location: location
    tags: tags
  }
}

// --- [3] Log Analytics -------------------------------------------------------
module log 'modules/monitor/loganalytics.bicep' = {
  name: 'deploy-${logName}'
  scope: resourceGroup(rg.name)
  params: {
    workspaceName: logName
    location: location
    tags: tags
    retentionInDays: logRetentionDays
  }
}

// --- [4] Application Insights ------------------------------------------------
module appi 'modules/monitor/appinsights.bicep' = {
  name: 'deploy-${appiName}'
  scope: resourceGroup(rg.name)
  params: {
    appInsightsName: appiName
    location: location
    tags: tags
    workspaceResourceId: log.outputs.workspaceId
  }
}

// --- [5] IoT Hub (S1) + RBAC storage (routing identityBased) -----------------
module iothub 'modules/iothub/iothub.bicep' = {
  name: 'deploy-${iotHubName}'
  scope: resourceGroup(rg.name)
  params: {
    iotHubName: iotHubName
    location: location
    tags: tags
    skuName: iotHubSku
    skuUnits: iotHubUnits
    storageAccountName: storageAccountName
    assignStorageRbac: assignStorageRbac
  }
  dependsOn: [stg]
}

// --- [6] Azure Databricks (premium) ------------------------------------------
module databricks 'modules/databricks/workspace.bicep' = {
  name: 'deploy-${dbwName}'
  scope: resourceGroup(rg.name)
  params: {
    workspaceName: dbwName
    location: location
    tags: tags
    skuName: databricksSku
  }
}

// --- [7] Databricks Access Connector (Unity Catalog Storage Access) ----------
module dbwAccessConnector 'modules/databricks/accessconnector.bicep' = {
  name: 'deploy-${dbwAcName}'
  scope: resourceGroup(rg.name)
  params: {
    connectorName: dbwAcName
    location: location
    tags: tags
    storageAccountName: storageAccountName
    assignStorageRbac: assignStorageRbac
  }
  dependsOn: [stg]
}

// --- [8] KV secrets (KV-first) ----------------------------------------------
module secrets 'modules/keyvault/secrets.bicep' = {
  name: 'deploy-kv-secrets-${rgName}'
  scope: resourceGroup(rg.name)
  params: {
    keyVaultName: kv.outputs.keyVaultName
    datalakeAccountName: storageAccountName
    iotHubHostName: iothub.outputs.iotHubHostName
  }
  dependsOn: [stg]
}

// --- [9] Key Vault RBAC — Secrets Officer for the developer (optional) -------
module kvRbac 'modules/keyvault/rbac.bicep' = if (!empty(developerObjectId)) {
  name: 'deploy-kv-rbac-developer-${rgName}'
  scope: resourceGroup(rg.name)
  params: {
    keyVaultName: kv.outputs.keyVaultName
    developerObjectId: developerObjectId
  }
}

// =============================================================================
// OUTPUTS
// =============================================================================
output resourceGroupName string = rg.name
output keyVaultUrl string = kv.outputs.keyVaultUri
output storageName string = storageAccountName
output storageAccountId string = stg.outputs.storageAccountId
output logWorkspaceId string = log.outputs.workspaceId
output appInsightsConnString string = appi.outputs.connectionString
output iotHubName string = iothub.outputs.iotHubName
output iotHubHostName string = iothub.outputs.iotHubHostName
output databricksWorkspaceName string = databricks.outputs.workspaceName
output databricksWorkspaceUrl string = databricks.outputs.workspaceUrl
output accessConnectorId string = dbwAccessConnector.outputs.accessConnectorId
