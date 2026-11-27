---
id: TASK-20
title: Export loudness metrics and support RAM-only dashboard history
status: Done
assignee: []
created_date: '2026-11-27 17:54'
updated_date: '2026-11-27 18:10'
labels: []
dependencies: []
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Expose live camera monitoring to external scrapers and let deployments retain only recent dashboard history without SQLite.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 VictoriaMetrics and Alloy can scrape labeled loudness readings as Prometheus-compatible metrics.
- [x] #2 A configurable RAM-only mode supports the dashboard and expires history without opening a SQLite database.
- [x] #3 Collector examples, retention behavior, and memory sizing for ten cameras are documented and verified.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Verify scrape format compatibility and add a live metrics endpoint.
2. Add a bounded RAM storage backend using the existing dashboard API.
3. Test both storage modes, real scrapers, and the memory cost for ten cameras.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
- Added /metrics with live dBFS, RMS, receive timestamps, and MQTT connection state. The endpoint supports Prometheus text 0.0.4 and OpenMetrics 1.0.
- Added packed RAM history with automatic expiry, dashboard range selection, and streaming raw JSON. SQLite remains the default.
- Documented scraper configuration and measured history RSS for ten cameras.
- Verified 168 tests, lint, a Podman build, direct VictoriaMetrics scraping, Alloy remote write to VictoriaMetrics, both storage modes, and both charts in Chromium.
<!-- SECTION:NOTES:END -->
