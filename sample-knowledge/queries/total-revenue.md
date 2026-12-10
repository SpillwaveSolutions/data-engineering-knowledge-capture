---
type: Query
title: total_revenue
description: Discovered DAX from dax/total_revenue.dax
dialect: dax
tags:
  - query
  - dax
  - dekc
timestamp: "2026-08-09T10:28:10Z"
status: stable
wiki_key: query-total-revenue
truth_state: current
links:
  - target: /dax/total-revenue.md
    to: /dax/total-revenue.md
    rel: implements
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T10:28:10Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# total_revenue

Discovered DAX from dax/total_revenue.dax

## DAX

```dax
Total Revenue =
SUMX(
  'order_daily',
  'order_daily'[gross_revenue]
)
```

## Related

- implements: [total-revenue](/dax/total-revenue.md)
