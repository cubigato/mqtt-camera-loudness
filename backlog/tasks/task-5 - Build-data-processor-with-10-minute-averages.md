---
id: task-5
title: Build data processor with 10-minute averages
status: To Do
assignee: []
created_date: '2025-08-01'
labels: []
dependencies: []
---

## Description

Create data processing module that maintains in-memory buffers for each camera and calculates 10-minute rolling averages of loudness data

## Acceptance Criteria

- [ ] In-memory buffer maintains last 10 minutes of data per camera
- [ ] Calculates and stores 10-minute averages automatically
- [ ] Raw loudness values are stored immediately
- [ ] Buffer cleanup prevents memory leaks
- [ ] Handles multiple cameras simultaneously
- [ ] Average calculation includes sample count for accuracy
