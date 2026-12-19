// =============================================================================
// MODULE: Key Vault Secrets (IoT POC — ingestion layer)
// =============================================================================
// Creates the KV-first secrets required by the estimate plan + the IoT Hub
// hostname consumed by the simulators (config.get_secret("iothub-hostname")).
// Per-device X.509 certificates are loaded into Key Vault outside Bicep
// (device registration step — see infra/README.md).
//
//   azure-datalake-account-name → ADLS Gen2 account name
//   azure-datalake-account-key  → ADLS Gen2 account key (via listKeys)
//   iothub-hostname             → <hub>.azure-devices.net (for the simulators)
//
// SCOPE: 'resourceGroup'
// =============================================================================

targetScope = 'resourceGroup'

param keyVaultName string
@description('Name of the ADLS Gen2 Storage Account (for listKeys).')
param datalakeAccountName string
@description('IoT Hub hostname (<hub>.azure-devices.net).')
param iotHubHostName string

resource kv 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}

resource sa 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: datalakeAccountName
}

resource secretDatalakeAccountName 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'azure-datalake-account-name'
  properties: {
    value: sa.name
  }
}

resource secretDatalakeAccountKey 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'azure-datalake-account-key'
  properties: {
    value: sa.listKeys().keys[0].value
  }
}

resource secretIotHubHostName 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'iothub-hostname'
  properties: {
    value: iotHubHostName
  }
}
