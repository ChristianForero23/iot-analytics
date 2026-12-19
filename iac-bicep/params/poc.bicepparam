// =============================================================================
// PARAMETERS — poc.bicepparam  (IoT Homologation POC — Northwind metro)
// =============================================================================
using '../src/main.bicep'

// --- Identity (CAF: {abrev}-{empresa}-{proyecto}-{tipo}-{entorno}-{enum}) ---
param empresa    = 'nw'
param proyecto   = 'iot'
param tipo       = 'da'    // Data & Analytics
param entorno    = 'poc'
param enumerador = '001'
param location   = 'eastus'

// --- Service configuration (per the estimate) ---
param iotHubSku       = 'S1'      // Standard S1, 400,000 msg/day
param iotHubUnits     = 1
param databricksSku   = 'premium' // Unity Catalog + Jobs Compute
param logRetentionDays = 30

// The deployer (Contributor, not Owner) cannot create roleAssignments in this
// subscription → false. The MSI->Storage RBAC is applied post-deploy by an admin with
// User Access Administrator (infra/POST-DEPLOY.md). Set to true if the deployer is Owner.
param assignStorageRbac = false

// Developer Object ID for Key Vault Secrets Officer (empty = skip).
// IMPORTANT (what-if/deploy): it must be a VALID Object ID in the tenant of the
// TARGET subscription, not the one from the tenant where the IaC was generated.
// Get it with: az ad signed-in-user show --query id -o tsv
param developerObjectId = ''

// --- Tags (ACME standard) ---
param tags = {
  Company:     'nw'
  Project:     'iot'
  Type:        'da'
  Environment: 'poc'
  Owner:       'IA-Team'
  CostCenter:  'iot'
}
