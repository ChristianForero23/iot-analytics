// =============================================================================
// MODULE: Azure Databricks Workspace
// =============================================================================
// Databricks workspace (Premium per the estimate: Unity Catalog + Jobs Compute).
// Processes the Bronze->Silver->Gold medallion on ADLS Gen2 via Delta Lake.
// Storage access is governed by Unity Catalog using the Access Connector
// (accessconnector.bicep module), not account keys.
//
// SCOPE: 'resourceGroup'
// =============================================================================

targetScope = 'resourceGroup'

@description('Databricks workspace name (CAF: dbw-...).')
param workspaceName string
param location string
param tags object

// Source (P1 foundations): Azure Databricks tiers — premium enables Unity Catalog
//   and table/cluster access control.
//   https://learn.microsoft.com/azure/databricks/getting-started/concepts#pricing-tiers
// ARM resource Microsoft.Databricks/workspaces@2024-05-01:
//   https://learn.microsoft.com/azure/templates/microsoft.databricks/workspaces
@description('Databricks SKU: premium (Unity Catalog) per the estimate.')
@allowed(['standard', 'premium', 'trial'])
param skuName string = 'premium'

resource dbw 'Microsoft.Databricks/workspaces@2024-05-01' = {
  name: workspaceName
  location: location
  tags: tags
  sku: {
    name: skuName
  }
  properties: {
    // Managed RG where Databricks creates its internal resources (VNet, NSG, etc.).
    managedResourceGroupId: '${subscription().id}/resourceGroups/databricks-rg-${workspaceName}'
  }
}

output workspaceName string = dbw.name
output workspaceId string = dbw.id
output workspaceUrl string = dbw.properties.workspaceUrl
