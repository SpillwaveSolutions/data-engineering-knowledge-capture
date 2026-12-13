---
type: Metric
title: Gross Merchandise Value
description: Sum of gross order amounts before returns and discounts, in transaction currency.
expression: SUM(gross_revenue)
dialect: sql
tags:
  - metric
  - dekc
timestamp: "2026-08-09T10:28:09Z"
status: stable
wiki_key: metric-gross-merchandise-value
truth_state: current
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T10:28:09Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# Gross Merchandise Value

## Definition

Sum of gross order amounts before returns and discounts, in transaction currency.

## Expression (sql)

```sql
SUM(gross_revenue)
```
