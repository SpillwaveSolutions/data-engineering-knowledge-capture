---
type: Transformation
title: aggregate-order-daily
description: Daily grain aggregation for revenue reporting
from_layer: silver
to_layer: gold
tags:
  - transformation
  - dekc
  - silver
  - gold
timestamp: "2026-08-09T10:28:09Z"
status: stable
wiki_key: xform-aggregate-order-daily
truth_state: current
links:
  - target: /layers/silver.md
    to: /layers/silver.md
    rel: reads_from
  - target: /layers/gold.md
    to: /layers/gold.md
    rel: writes_to
  - target: /layers/silver.md
    to: /layers/silver.md
    rel: transforms_to
  - target: /tables/silver-orders.md
    to: /tables/silver-orders.md
    rel: reads_from
  - target: /tables/gold-order-daily.md
    to: /tables/gold-order-daily.md
    rel: writes_to
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T10:28:09Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# aggregate-order-daily

**silver → gold**

Daily grain aggregation for revenue reporting

## Related

- reads_from: [silver](/layers/silver.md)
- writes_to: [gold](/layers/gold.md)
- reads_from: [silver-orders](/tables/silver-orders.md)
- writes_to: [gold-order-daily](/tables/gold-order-daily.md)
