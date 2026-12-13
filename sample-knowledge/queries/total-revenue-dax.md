---
type: Query
title: total-revenue-dax
description: Power BI total revenue measure
dialect: dax
tags:
  - query
  - dax
  - dekc
timestamp: "2026-08-09T10:28:09Z"
status: stable
wiki_key: query-total-revenue-dax
truth_state: current
links:
  - target: /tables/gold-order-daily.md
    to: /tables/gold-order-daily.md
    rel: queries
  - target: /dax/total-revenue-dax.md
    to: /dax/total-revenue-dax.md
    rel: implements
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T10:28:09Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# total-revenue-dax

Power BI total revenue measure

## DAX

```dax
Total Revenue = SUMX('order_daily','order_daily'[gross_revenue])
```

## Related

- queries: [gold-order-daily](/tables/gold-order-daily.md)
- implements: [total-revenue-dax](/dax/total-revenue-dax.md)
