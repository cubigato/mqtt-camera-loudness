---
id: TASK-10.1
title: Refresh container dependencies and verify Podman build
status: Done
assignee:
  - Codex
created_date: '2026-11-27 16:55'
updated_date: '2026-11-27 16:59'
labels: []
dependencies: []
modified_files:
  - Dockerfile
  - .dockerignore
  - .gitignore
  - pyproject.toml
  - uv.lock
  - README.md
  - CONFIGURATION.md
  - ARCHITECTURE.md
parent_task_id: TASK-10
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Update the container runtime and its production dependencies so a fresh checkout can build and run the application with Podman.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A fresh checkout contains the dependency inputs needed to build the image.
- [x] #2 Podman builds the image and the application responds to its health check as the configured non-root user.
- [x] #3 The container documentation reflects the updated build.
<!-- AC:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Refresh the Debian-based Python runtime and the pinned uv build tool.
2. Generate a current lockfile and make the package metadata available in the build context.
3. Install the locked production environment in a build stage and update the container documentation.
4. Build with Podman and verify the running image, then run the Python test suite.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
The old container build expected a lockfile excluded by both Git and the build context. The build context also excluded the README needed by Hatchling. The new build includes both files and installs the production environment from the lockfile with uv 0.13.10.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Updated the container to Python 3.13 on Debian 13 and moved uv and dependency installation to a separate build stage. The image contains the locked production environment and runs as mqtt-loudness. Updated the container documentation with the Podman build command and Docker image format for the health check.

Podman 5.4.2 built the image with fresh base images and an empty build cache. Runtime smoke tests passed on ports 8080 and 8081 against a temporary Mosquitto broker. The application stored the MQTT sample in SQLite and the Chromium dashboard listed the test camera. All 132 pytest tests passed.
<!-- SECTION:FINAL_SUMMARY:END -->
