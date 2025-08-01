---
id: task-6
title: Create web server and REST API
status: To Do
assignee: []
created_date: '2025-08-01'
labels: []
dependencies: []
---

## Description

Implement Flask web server with REST API endpoints for serving loudness data to the frontend dashboard

## Acceptance Criteria

- [ ] Flask web server starts on configurable port
- [ ] GET /api/cameras endpoint lists available cameras
- [ ] GET /api/loudness/raw endpoint returns raw data with time filtering
- [ ] GET /api/loudness/averaged endpoint returns averaged data
- [ ] API supports camera name and time range filtering
- [ ] CORS headers allow frontend access
- [ ] Static file serving for HTML/CSS/JS
