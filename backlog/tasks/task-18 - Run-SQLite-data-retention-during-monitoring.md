---
id: TASK-18
title: Run SQLite data retention during monitoring
status: Done
assignee:
  - Codex
created_date: '2026-11-27 17:23'
updated_date: '2026-11-27 17:31'
labels: []
dependencies: []
modified_files:
  - src/mqtt_camera_loudness/config.py
  - src/mqtt_camera_loudness/main.py
  - src/mqtt_camera_loudness/storage.py
  - tests/test_config.py
  - tests/test_main.py
  - tests/test_storage.py
  - CONFIGURATION.md
  - README.md
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Apply the configured retention window to existing and incoming loudness records so installations bound their SQLite history during normal operation.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The full application expires old raw and averaged data on startup and periodically while running.
- [x] #2 A retention period of zero disables expiry and positive periods preserve measurements inside the window.
- [x] #3 Retention handles timestamp formats written by older versions and is tested without touching an existing installation.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Honor the documented retention setting and the zero-day opt-out.
2. Schedule cleanup at the start of normal monitoring and hourly afterward, with a short retry for SQLite lock and I/O errors.
3. Use chronological SQLite timestamp comparisons for current and legacy rows.
4. Verify expiry and scheduling with isolated tests, then review the other application paths for actionable bugs.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
The MQTT monitoring loop schedules startup and hourly retention using a monotonic clock. A SQLite operational error schedules a retry after one minute. Shutdown is deferred until the active cleanup has finished to avoid joining a writer while holding the storage lock.

Age comparisons use SQLite date conversion for current and legacy timestamps with an indexed candidate range.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Activated SQLite retention for raw and averaged data during normal MQTT monitoring. The 30-day default and the zero-day opt-out are covered by configuration tests. Retention scheduling, retries, signal handling, and mixed timestamp formats are covered by regression tests.

All 141 pytest tests and flake8 on the changed Python files passed. A Podman smoke test with two temporary SQLite databases verified cleanup for seven days, preservation with zero, the image health check, and dashboard rendering in Chromium. The production database was not used.
<!-- SECTION:FINAL_SUMMARY:END -->
