---
id: task-4
title: Implement MQTT client module
status: To Do
assignee: []
created_date: '2025-08-01'
labels: []
dependencies: []
---

## Description

Create MQTT client that connects to Frigate broker and subscribes to camera audio level topics with proper error handling and reconnection logic

## Acceptance Criteria

- [ ] MQTT client connects to broker using config.yml credentials
- [ ] Subscribes to frigate/+/audio/dBFS topics
- [ ] Handles MQTT connection failures with exponential backoff
- [ ] Processes incoming loudness messages and extracts camera name
- [ ] Emits structured data to data processor
- [ ] Graceful shutdown on application exit
