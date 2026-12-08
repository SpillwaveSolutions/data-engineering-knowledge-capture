---
type: Stream
title: orders-events
description: Order placement events
platform: eventhubs
uri: "endpoints://eventhubs/orders"
format: json
tags:
  - stream
  - dekc
  - eventhubs
timestamp: "2026-08-09T12:22:13Z"
status: stable
wiki_key: stream-orders-events
truth_state: current
links:
  - target: /tables/bronze-orders-raw.md
    to: /tables/bronze-orders-raw.md
    rel: lands_as
  - target: /tables/bronze-orders-raw.md
    to: /tables/bronze-orders-raw.md
    rel: feeds
  - target: /ingestion/orders-stream-landing.md
    to: /ingestion/orders-stream-landing.md
    rel: ingested_by
verified:
  - by: okf-migrate/0.3
    at: "2026-08-09T12:22:13Z"
x-sbc-record: active
x-sbc-legacy:
  generated: true
  verified: true
---

# orders-events

Order placement events

**Platform:** eventhubs  
**URI:** `endpoints://eventhubs/orders`  
**Format:** json

**Lands as:** /tables/bronze-orders-raw.md

```mermaid
flowchart LR
  P[Producers] --> S[Stream] --> B[Bronze landing]
```

## Related

- lands_as: [bronze-orders-raw](/tables/bronze-orders-raw.md)
- ingested_by: [orders-stream-landing](/ingestion/orders-stream-landing.md)
