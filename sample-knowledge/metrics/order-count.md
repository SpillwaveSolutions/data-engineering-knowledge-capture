---
type: Metric
title: Order Count
description: Count of distinct completed orders.
expression: "COUNT(*)"
dialect: sql
tags:
  - metric
  - dekc
timestamp: "2026-08-09T10:28:09Z"
status: stable
wiki_key: metric-order-count
truth_state: current
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T10:28:09Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# Order Count

## Definition

Count of distinct completed orders.

## Expression (sql)

```sql
COUNT(*)
```
