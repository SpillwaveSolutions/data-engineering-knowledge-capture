---
type: DataMart
title: Revenue Mart
description: Gold revenue aggregates for exec reporting
domain: Commerce
tags:
  - data-mart
  - gold
  - dekc
timestamp: "2026-08-09T12:22:13Z"
status: stable
wiki_key: mart-revenue-mart
truth_state: current
links:
  - target: /domains/commerce.md
    to: /domains/commerce.md
    rel: belongs_to_domain
  - target: /lakes/retail-commerce-lake.md
    to: /lakes/retail-commerce-lake.md
    rel: part_of_lake
  - target: /tables/gold-order-daily.md
    to: /tables/gold-order-daily.md
    rel: contains
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T12:22:13Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# Revenue Mart

Gold revenue aggregates for exec reporting

Curated business-facing mart (typically gold).

## Tables

- /tables/gold-order-daily.md

## Related

- belongs_to_domain: [commerce](/domains/commerce.md)
- part_of_lake: [retail-commerce-lake](/lakes/retail-commerce-lake.md)
- contains: [gold-order-daily](/tables/gold-order-daily.md)
