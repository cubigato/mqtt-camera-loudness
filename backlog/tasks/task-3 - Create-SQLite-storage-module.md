---
id: task-3
title: Create SQLite storage module
status: In Progress
assignee: []
created_date: '2025-08-01'
updated_date: '2025-08-01'
labels: []
dependencies: []
---

## Description

Implement the database layer with SQLite for storing raw loudness data and 10-minute averages, including database initialization and migration support

## Acceptance Criteria

- [ ] SQLite database is created automatically
- [ ] loudness_raw table stores camera name timestamp and values
- [ ] loudness_averages table stores 10-minute aggregated data
- [ ] Database indexes are created for optimal query performance
- [ ] Database connection is properly managed with context managers
- [ ] Migration system handles schema changes
