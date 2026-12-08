---
type: DataLake
title: Retail Commerce Lake
description: Primary commerce lakehouse
platform: fabric-onelake
uri: "abfss://lake@onelake/retail"
tags:
  - data-lake
  - dekc
  - fabric-onelake
timestamp: "2026-08-09T12:22:13Z"
status: stable
wiki_key: lake-retail-commerce-lake
truth_state: current
links:
  - target: /layers/bronze.md
    to: /layers/bronze.md
    rel: contains
  - target: /layers/silver.md
    to: /layers/silver.md
    rel: contains
  - target: /layers/gold.md
    to: /layers/gold.md
    rel: contains
  - target: /diagrams/architecture-commerce-lake-architecture.md
    to: /diagrams/architecture-commerce-lake-architecture.md
    rel: documented_by
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T12:22:13Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# Retail Commerce Lake

Primary commerce lakehouse

**Platform:** fabric-onelake

**URI:** `abfss://lake@onelake/retail`

## Layers

- [bronze](/layers/bronze.md)
- [silver](/layers/silver.md)
- [gold](/layers/gold.md)

## Architecture

```mermaid
flowchart LR
  S[Sources] --> B[Bronze] --> V[Silver] --> G[Gold]
```

## Related

- documented_by: [architecture-commerce-lake-architecture](/diagrams/architecture-commerce-lake-architecture.md)
