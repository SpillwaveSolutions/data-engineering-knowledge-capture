---
type: Transformation
title: cleanse-orders
description: Type coercion, null status drop, commerce order cleanse
from_layer: bronze
to_layer: silver
tags:
  - transformation
  - dekc
  - bronze
  - silver
timestamp: "2026-08-09T10:28:09Z"
status: stable
wiki_key: xform-cleanse-orders
truth_state: current
links:
  - target: /layers/bronze.md
    to: /layers/bronze.md
    rel: reads_from
  - target: /layers/silver.md
    to: /layers/silver.md
    rel: writes_to
  - target: /layers/bronze.md
    to: /layers/bronze.md
    rel: transforms_to
  - target: /tables/bronze-orders-raw.md
    to: /tables/bronze-orders-raw.md
    rel: reads_from
  - target: /tables/silver-orders.md
    to: /tables/silver-orders.md
    rel: writes_to
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T10:28:09Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# cleanse-orders

**bronze → silver**

Type coercion, null status drop, commerce order cleanse

## SQL

```sql
SELECT * FROM bronze.orders_raw WHERE status IS NOT NULL
```

## Related

- reads_from: [bronze](/layers/bronze.md)
- writes_to: [silver](/layers/silver.md)
- reads_from: [bronze-orders-raw](/tables/bronze-orders-raw.md)
- writes_to: [silver-orders](/tables/silver-orders.md)
