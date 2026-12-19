// =============================================================================
// MODULE: Databricks Access Connector
// =============================================================================
// Managed identity that Unity Catalog uses to access ADLS Gen2 without
// account keys (Unity Catalog Storage Access, per the estimate). It is
// assigned Storage Blob Data Contributor on the Data Lake.
//
// SCOPE: 'resourceGroup'
// =============================================================================

targetScope = 'resourceGroup'

@description('Access Connector name (CAF: dbwac-...).')
param connectorName string
param location string
param tags object

@description('Storage Account (ADLS Gen2) that Unity Catalog accesses through this connector.')
param storageAccountName string

@description('Create the connector->Storage roleAssignment. Requires User Access Administrator/Owner. If false, an admin applies it post-deploy (see POST-DEPLOY.md).')
param assignStorageRbac bool = true

resource sa 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}

// Source (P1 foundations): Databricks Access Connector for Unity Catalog storage access.
//   https://learn.microsoft.com/azure/databricks/connect/unity-catalog/storage-credentials
// ARM resource Microsoft.Databricks/accessConnectors@2024-05-01:
//   https://learn.microsoft.com/azure/templates/microsoft.databricks/accessconnectors
resource ac 'Microsoft.Databricks/accessConnectors@2024-05-01' = {
  name: connectorName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
}

// Storage Blob Data Contributor so that Unity Catalog can read/write the Data Lake.
var storageBlobDataContributor = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions', 'ba92f5b4-2d11-453d-a403-e96b0029c9fe')

resource acStorageRbac 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (assignStorageRbac) {
  name: guid(sa.id, ac.id, storageBlobDataContributor)
  scope: sa
  properties: {
    roleDefinitionId: storageBlobDataContributor
    principalId: ac.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

output accessConnectorId string = ac.id
output accessConnectorName string = ac.name
output principalId string = ac.identity.principalId
