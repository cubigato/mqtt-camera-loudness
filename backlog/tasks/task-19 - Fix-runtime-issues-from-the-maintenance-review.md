---
id: TASK-19
title: Fix runtime issues from the maintenance review
status: Done
assignee:
  - Codex
created_date: '2026-11-27 17:36'
updated_date: '2026-11-27 17:43'
labels: []
dependencies: []
modified_files:
  - API.md
  - CONFIGURATION.md
  - README.md
  - src/mqtt_camera_loudness/data_processor.py
  - src/mqtt_camera_loudness/main.py
  - src/mqtt_camera_loudness/mqtt_client.py
  - src/mqtt_camera_loudness/static/app.js
  - src/mqtt_camera_loudness/storage.py
  - src/mqtt_camera_loudness/web_server.py
  - tests/test_data_processor.py
  - tests/test_main.py
  - tests/test_mqtt_client.py
  - tests/test_web_server.py
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Fix the five confirmed runtime issues in MQTT security, loudness recording and averages, process lifecycle, and HTTP parameter handling.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 MQTT over TLS validates broker certificates and uses the default TLS port when omitted.
- [x] #2 Raw samples are throttled per camera and metric and the dashboard displays dBFS statistics.
- [x] #3 Averages are stored for completed windows even when a camera pauses, and the background worker stops with the application.
- [x] #4 MQTT startup failures exit with an error, and web-only servers respond to SIGTERM.
- [x] #5 Invalid raw and averaged query parameters return HTTP 400 while valid requests still work.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Enable certificate-verified TLS for mqtts and test default and custom ports.
2. Throttle each metric independently and use dBFS for chart queries and loudness statistics.
3. Start and stop the existing averaging worker with the application and preserve pending measurements across long gaps.
4. Propagate startup failures and handle termination in dashboard-only mode.
5. Validate both loudness endpoints and run regression and Podman smoke tests.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
The dashboard requests dBFS rows explicitly, while unfiltered raw API requests still include RMS. The averaging worker uses a stop event and processes completed windows before pruning the buffer.

Dashboard-only commands use the interrupt handler for SIGTERM so Werkzeug can close its listener in containers.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Fixed the five confirmed runtime defects. MQTT over TLS uses the default port 8883 and verifies broker certificates. Raw samples have independent throttles per metric, dBFS statistics exclude RMS, and pending averages are saved during pauses. MQTT startup errors propagate and both dashboard-only commands exit cleanly on SIGTERM. Both loudness endpoints return HTTP 400 for invalid query parameters.

All 160 pytest tests passed. A Podman build and runtime smoke test verified certificate acceptance and rejection, exit code 1 for a refused broker connection, independent storage of both metrics, an average from an idle camera, HTTP 400 responses, a Chromium dashboard displaying 0.00 dBFS, and successful SIGTERM shutdowns.
<!-- SECTION:FINAL_SUMMARY:END -->
