---
id: task-6
title: Create web server and REST API
status: Done
assignee: []
created_date: '2025-08-01'
updated_date: '2025-08-01'
labels: []
dependencies: []
---

## Description

Implement Flask web server with REST API endpoints for serving loudness data to the frontend dashboard

## Acceptance Criteria

- [ ] ✓ Flask web server starts on configurable port
- [ ] ✓ GET /api/cameras endpoint lists available cameras
- [ ] ✓ GET /api/loudness/raw endpoint returns raw data with time filtering
- [ ] ✓ GET /api/loudness/averaged endpoint returns averaged data
- [ ] ✓ API supports camera name and time range filtering
- [ ] ✓ CORS headers allow frontend access
- [ ] ✓ Static file serving for HTML/CSS/JS

## Implementation Notes

Successfully implemented Flask web server with comprehensive REST API and frontend.

## Approach Taken
- Used Flask as the web framework for simplicity and lightweight footprint
- Implemented manual CORS headers instead of external dependency to keep the project lean
- Separated static frontend files (HTML, CSS, JS) for maintainability
- Used Chart.js from CDN for data visualization
- Implemented proper error handling and JSON responses for all API endpoints

## Features Implemented
- **Web Server**: Flask server with configurable port, runs on all interfaces (0.0.0.0)
- **REST API Endpoints**:
  - GET /api/cameras - Lists available cameras from database
  - GET /api/loudness/raw - Returns raw loudness data with filtering
  - GET /api/loudness/averaged - Returns 10-minute averaged data
  - GET /api/stats - Provides data statistics
  - GET /api/status - Server health check
- **Frontend Dashboard**: Complete HTML/CSS/JS dashboard with:
  - Camera selection dropdown
  - Time range selector (1h, 6h, 24h, 7d, 30d)
  - Tabbed interface for raw vs averaged data
  - Interactive charts using Chart.js
  - Auto-refresh functionality
  - Statistics display
- **CORS Support**: Manual implementation with proper headers for cross-origin requests
- **Static File Serving**: Serves HTML, CSS, and JS files from /static/ directory
- **Query Parameters**: Full support for camera name and time range filtering
- **Error Handling**: Comprehensive error responses with appropriate HTTP status codes

## Technical Decisions
- Manual CORS implementation instead of flask-cors dependency to reduce external dependencies
- Used Chart.js from CDN to avoid bundling/build process complexity
- Separated frontend files for better maintainability and compliance with architecture
- Implemented OPTIONS request handling for proper CORS preflight support

## Modified Files
- Enhanced src/mqtt_camera_loudness/web_server.py with CORS support
- All static files (index.html, style.css, app.js) were already properly implemented
- Frontend provides full dashboard functionality with responsive design

## Testing Performed
- Verified all API endpoints return correct JSON responses
- Tested CORS headers with cross-origin requests
- Confirmed static file serving works correctly
- Tested configurable port functionality
- Validated time and camera filtering parameters
- All existing tests continue to pass (64/64)
