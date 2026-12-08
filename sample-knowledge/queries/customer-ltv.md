---
type: Query
title: customer_ltv
description: Discovered SQL from gold/marts/customer_ltv.sql
dialect: sql
tags:
  - query
  - sql
  - dekc
timestamp: "2026-08-09T10:28:10Z"
status: stable
wiki_key: query-customer-ltv
truth_state: current
links:
  - target: /tables/silver-orders.md
    to: /tables/silver-orders.md
    rel: queries
  - target: /sql/customer-ltv.md
    to: /sql/customer-ltv.md
    rel: implements
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T10:28:10Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# customer_ltv

Discovered SQL from gold/marts/customer_ltv.sql

## SQL

```sql
CREATE OR REPLACE VIEW gold.customer_ltv AS
SELECT
  customer_id,
  SUM(gross_amount) AS lifetime_value,
  COUNT(*) AS order_count
FROM silver.orders
GROUP BY customer_id;
```

## Related

- queries: [silver-orders](/tables/silver-orders.md)
- implements: [customer-ltv](/sql/customer-ltv.md)
