---
type: BusinessObject
title: Customer Order
description: A single customer purchase transaction after data quality rules. Canonical source for order facts.
owner: Commerce Data
tags:
  - business-object
  - dekc
timestamp: "2026-08-09T10:28:10Z"
status: stable
wiki_key: bo-customer-order
truth_state: current
links:
  - target: /tables/silver-orders.md
    to: /tables/silver-orders.md
    rel: derived_from
  - target: /glossary/customer-order.md
    to: /glossary/customer-order.md
    rel: glosses
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T10:28:10Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# Customer Order

## Business definition

A single customer purchase transaction after data quality rules. Canonical source for order facts.

**Owner:** Commerce Data

## Technical sources

- [tables/silver-orders.md](/tables/silver-orders.md)

## Related

- glosses: [customer-order](/glossary/customer-order.md)
