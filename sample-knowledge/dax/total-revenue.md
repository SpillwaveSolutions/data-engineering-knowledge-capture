---
type: DaxArtifact
title: total_revenue (DAX)
description: Discovered DAX from dax/total_revenue.dax
tags:
  - dax
  - dekc
timestamp: "2026-08-09T10:28:10Z"
status: stable
wiki_key: dax-total-revenue
truth_state: current
links:
  - target: /queries/total-revenue.md
    to: /queries/total-revenue.md
    rel: implements
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: false
---

# total_revenue (DAX)

```dax
Total Revenue =
SUMX(
  'order_daily',
  'order_daily'[gross_revenue]
)
```

## Related

- implements: [total-revenue](/queries/total-revenue.md)
