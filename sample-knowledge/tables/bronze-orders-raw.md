---
type: Table
title: orders_raw
description: Inferred table from bronze/sales/orders_raw.sql
layer: bronze
schema: ""
fqn: orders_raw
tags:
  - table
  - dekc
  - bronze
timestamp: "2026-08-09T10:28:09Z"
status: stable
wiki_key: table-bronze-orders-raw
truth_state: current
links:
  - target: /layers/bronze.md
    to: /layers/bronze.md
    rel: layered_as
  - target: /sources/retail-lake-walk.md
    to: /sources/retail-lake-walk.md
    rel: sourced_from
  - target: /streams/orders-events.md
    to: /streams/orders-events.md
    rel: sourced_from
  - target: /ingestion/orders-stream-landing.md
    to: /ingestion/orders-stream-landing.md
    rel: sourced_from
  - target: /ingestion/orders-stream-landing.md
    to: /ingestion/orders-stream-landing.md
    rel: ingested_by
sql_fingerprint: 247273013766
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T10:28:09Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# orders_raw

**Layer:** bronze  

Inferred table from bronze/sales/orders_raw.sql

## SQL

```sql
CREATE OR REPLACE TABLE bronze.orders_raw AS
SELECT * FROM landing.orders_api;
```

## Related

- layered_as: [bronze](/layers/bronze.md)
- sourced_from: [retail-lake-walk](/sources/retail-lake-walk.md)
- sourced_from: [orders-events](/streams/orders-events.md)
- sourced_from: [orders-stream-landing](/ingestion/orders-stream-landing.md)
