---
id: task-8
title: Implement main application orchestrator
status: Done
assignee: []
created_date: '2025-08-01'
updated_date: '2025-08-02'
labels: []
dependencies: []
---

## Description

Create the main application entry point that initializes and coordinates all modules with proper lifecycle management and graceful shutdown

## Acceptance Criteria

- [ ] ✓ Main function initializes configuration logging and all modules
- [ ] ✓ MQTT client data processor and web server start correctly
- [ ] ✓ Graceful shutdown handles SIGTERM and SIGINT
- [ ] ✓ All background threads and connections are properly closed
- [ ] ✓ Command line interface works with console script entry point
- [ ] ✓ Application can run in different modes (full web-only etc)

## Implementation Notes

Implementation completed successfully. Created a comprehensive Application class in main.py that orchestrates all system components with proper lifecycle management. Key features implemented:

- Configuration loading with error handling and graceful exit on failures
- Structured logging setup with both console and file output
- Component initialization in proper order (storage → data processor → MQTT client → web server)
- Thread-based web server startup for non-blocking operation
- Signal handlers for SIGINT and SIGTERM with graceful shutdown
- Proper resource cleanup in stop() method
- Command-line argument parsing with --web-only mode support
- Console script entry points configured in pyproject.toml
- Version information support via --version flag

All acceptance criteria verified through testing:
- Console scripts mqtt-camera-loudness and mqtt-camera-loudness-web work correctly
- Web-only mode functions properly
- Graceful shutdown handles interrupts
- Components start and stop cleanly
- Different run modes supported

The orchestrator follows the architecture guidelines and integrates all modules seamlessly.
