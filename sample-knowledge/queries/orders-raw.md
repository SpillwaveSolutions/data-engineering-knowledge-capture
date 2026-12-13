---
type: Query
title: orders_raw
description: Discovered SQL from bronze/sales/orders_raw.sql
dialect: sql
tags:
  - query
  - sql
  - dekc
timestamp: "2026-08-09T10:28:10Z"
status: stable
wiki_key: query-orders-raw
truth_state: current
links:
  - target: /tables/bronze-orders-api.md
    to: /tables/bronze-orders-api.md
    rel: queries
  - target: /sql/orders-raw.md
    to: /sql/orders-raw.md
    rel: implements
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T10:28:10Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# orders_raw

Discovered SQL from bronze/sales/orders_raw.sql

## SQL

```sql
CREATE OR REPLACE TABLE bronze.orders_raw AS
SELECT * FROM landing.orders_api;
```

## Related

- queries: [bronze-orders-api](/tables/bronze-orders-api.md)
- implements: [orders-raw](/sql/orders-raw.md)
