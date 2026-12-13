---
type: StorageLocation
title: bronze-orders-prefix
description: "Storage: bronze-orders-prefix"
storage_kind: path
uri: "abfss://lake@onelake/retail/bronze/orders"
format: delta
layer: bronze
tags:
  - storage
  - path
  - dekc
timestamp: "2026-08-09T12:22:13Z"
status: stable
wiki_key: storage-bronze-orders-prefix
truth_state: current
links:
  - target: /layers/bronze.md
    to: /layers/bronze.md
    rel: layered_as
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T12:22:13Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# bronze-orders-prefix



**Kind:** path  
**URI:** `abfss://lake@onelake/retail/bronze/orders`  
**Format:** delta

## Related

- layered_as: [bronze](/layers/bronze.md)
