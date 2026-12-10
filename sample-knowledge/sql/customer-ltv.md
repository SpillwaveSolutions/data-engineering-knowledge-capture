---
type: SqlArtifact
title: customer_ltv (SQL)
description: Discovered SQL from gold/marts/customer_ltv.sql
dialect: sql
tags:
  - sql
  - dekc
timestamp: "2026-08-09T10:28:10Z"
status: stable
wiki_key: sql-customer-ltv
truth_state: current
links:
  - target: /queries/customer-ltv.md
    to: /queries/customer-ltv.md
    rel: implements
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: false
---

# customer_ltv (SQL)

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

- implements: [customer-ltv](/queries/customer-ltv.md)
