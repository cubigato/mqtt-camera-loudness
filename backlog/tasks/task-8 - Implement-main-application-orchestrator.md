---
id: task-8
title: Implement main application orchestrator
status: To Do
assignee: []
created_date: '2025-08-01'
labels: []
dependencies: []
---

## Description

Create the main application entry point that initializes and coordinates all modules with proper lifecycle management and graceful shutdown

## Acceptance Criteria

- [ ] Main function initializes configuration logging and all modules
- [ ] MQTT client data processor and web server start correctly
- [ ] Graceful shutdown handles SIGTERM and SIGINT
- [ ] All background threads and connections are properly closed
- [ ] Command line interface works with console script entry point
- [ ] Application can run in different modes (full web-only etc)
