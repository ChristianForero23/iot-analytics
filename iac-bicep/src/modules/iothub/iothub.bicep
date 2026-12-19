// =============================================================================
// MODULE: Azure IoT Hub
// =============================================================================
// Telemetry ingestion hub for the IoT devices. Devices authenticate
// with SAS (symmetric key per device) and publish over MQTT/TLS. Telemetry is routed
// to the ADLS Gen2 Landing zone through built-in routing (JSON format).
//
// ROUTING AUTHENTICATION (KV-first): the storage endpoint is configured with a
// managed identity (identityBased), NOT a connection string — so there are no
// storage secrets in the code. This module creates the hub's MSI and assigns it
// Storage Blob Data Contributor on the ADLS Gen2 account.
//
// SCOPE: 'resourceGroup'
// =============================================================================

targetScope = 'resourceGroup'

@description('IoT Hub name (CAF: iot-...).')
param iotHubName string
param location string
param tags object

// Source (P1 foundations): IoT Hub tiers and quotas — S1 = 400,000 msg/day/unit.
//   https://learn.microsoft.com/azure/iot-hub/iot-hub-scaling
// ARM resource Microsoft.Devices/IotHubs@2023-06-30:
//   https://learn.microsoft.com/azure/templates/microsoft.devices/iothubs
@description('IoT Hub SKU. S1 per the estimate (400,000 msg/day).')
param skuName string = 'S1'

@description('IoT Hub units.')
param skuUnits int = 1

@description('Target Storage Account (ADLS Gen2) for routing to the Landing zone.')
param storageAccountName string

@description('Create the MSI->Storage roleAssignment. Requires the deployer to have User Access Administrator/Owner. If false, an admin applies it post-deploy (see POST-DEPLOY.md).')
param assignStorageRbac bool = true

// Existing storage (created by the storage module in the same deployment).
resource sa 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}

// IoT Hub with a managed identity for identityBased routing (KV-first).
resource iot 'Microsoft.Devices/IotHubs@2023-06-30' = {
  name: iotHubName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  sku: {
    name: skuName
    capacity: skuUnits
  }
  properties: {}
}

// RBAC: the hub's MSI needs to write the routed telemetry to ADLS Gen2.
// Storage Blob Data Contributor: ba92f5b4-2d11-453d-a403-e96b0029c9fe
var storageBlobDataContributor = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions', 'ba92f5b4-2d11-453d-a403-e96b0029c9fe')

resource iotStorageRbac 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (assignStorageRbac) {
  name: guid(sa.id, iot.id, storageBlobDataContributor)
  scope: sa
  properties: {
    roleDefinitionId: storageBlobDataContributor
    principalId: iot.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// ponytail: the built-in storageContainers routing (JSON -> landing) is configured
// POST-DEPLOY with `az iot hub routing-endpoint`/`message-route` once the MSI and its
// RBAC exist — this avoids the chicken-and-egg problem of validating identityBased when the hub is created.
// Command in infra/POST-DEPLOY.md. Upgrade: move it to Bicep with a 2-phase deployment.

output iotHubName string = iot.name
output iotHubId string = iot.id
output iotHubHostName string = '${iot.name}.azure-devices.net'
output iotHubPrincipalId string = iot.identity.principalId
