---
id: task-11
title: remove remote / CDN resources
status: Done
assignee: []
created_date: '2025-08-01'
updated_date: '2025-08-03 20:41'
labels: []
dependencies: []
---

## Description

All resources like js and css should be delivered by the local webserver nerver by public CDN.

## Acceptance Criteria

- [x] Chart.js library is served locally instead of from CDN
- [x] Web application loads and functions correctly without internet connection
- [x] All charts display properly with local Chart.js

## Implementation Plan

1. Download Chart.js library to local static directory
2. Update index.html to reference local Chart.js file
3. Test web application functionality
4. Verify charts work correctly
5. Test that application works without internet connection

## Implementation Notes

- Downloaded Chart.js v4.5.0 from https://cdn.jsdelivr.net/npm/chart.js and saved as `/static/chart.min.js`
- Updated `index.html` to reference local Chart.js file instead of CDN URL
- Verified web application loads and functions correctly with local Chart.js
- Tested chart rendering with camera selection - both raw and averaged charts display properly
- Confirmed no external CDN requests are made by the application
- All 126 tests pass successfully
- Files modified:
  - `src/mqtt_camera_loudness/static/index.html` - updated script src from CDN to local file
  - `src/mqtt_camera_loudness/static/chart.min.js` - added local Chart.js library file
