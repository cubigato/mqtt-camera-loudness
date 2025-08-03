---
id: task-14
title: Fix timezone display in web dashboard charts
status: Done
assignee: []
created_date: '2025-08-02'
updated_date: '2025-08-03'
labels:
  - bug
  - frontend
  - timezone
dependencies: []
---

## Description

Web dashboard has two critical issues: 1) All timestamps are displayed in UTC format with explicit 'UTC' labels, making it difficult for users to relate data to their local time. 2) Raw data charts are limited to 100,000 records, causing recent data to be cut off. For example, when selecting 'Last 24h' for Hof2 camera, the charts should show data until 16:42 CEST but actually stop at 15:18 CEST due to the API limit (missing ~1.5 hours of recent data). The database contains 110,822 records but only 100,000 are displayed. The backend correctly stores all data in UTC format, but the frontend should convert timestamps to local timezone AND ensure all available data is shown.
## Acceptance Criteria

- [x] ✓ Raw data chart shows timestamps in local timezone (CEST)
- [x] ✓ 10-minute averages chart shows timestamps in local timezone
- [x] ✓ Chart labels indicate local timezone instead of UTC
- [x] ✓ Time axis is correctly formatted for local timezone display
- [x] ✓ Backend continues to store and work with UTC internally
- [x] ✓ Raw data API limit is increased or pagination implemented to show all available data
- [x] ✓ All data within selected time range is displayed (currently missing ~1.5h of recent data due to 100k limit)
## Implementation Plan

1. Analyze current timestamp handling in app.js and API limit issues
2. Modify updateRawChart() function to convert UTC timestamps to local time for display
3. Modify updateAveragedChart() function to convert UTC timestamps to local time for display  
4. Update chart axis labels to show local timezone abbreviation (e.g., CEST)
5. Ensure Date parsing correctly handles UTC timestamps from database
6. Fix API limit issue for raw data - either increase limit or implement pagination/sampling
7. Test with different timezones to ensure proper conversion
8. Verify all available data is displayed for selected time ranges
9. Verify backend continues to work with UTC internally

## Implementation Notes

APPROACH TAKEN:
1. Modified frontend JavaScript (app.js) to convert UTC timestamps to local timezone for display using toLocaleString() with timeZoneName: 'short'
2. Updated chart axis labels to dynamically show local timezone using Intl.DateTimeFormat().resolvedOptions().timeZone
3. Fixed backend storage query ordering from ASC to DESC to ensure most recent data is returned first when limit is applied
4. Increased API limit from 100,000 to 200,000 records to handle high-frequency data (142k+ records per 24h)

FEATURES IMPLEMENTED:
- Local timezone display for both raw and averaged charts (Europe/Berlin/GMT+2)
- Dynamic timezone detection and labeling
- Recent data coverage for all time ranges including 24h
- Maintained UTC storage in backend with local display conversion

TECHNICAL DECISIONS:
- Used browser's Intl API for robust timezone handling instead of hardcoding
- Applied sorting on frontend to maintain chronological chart display after DESC database query
- Increased limits rather than pagination to avoid UI complexity while maintaining performance through Chart.js sampling

MODIFIED FILES:
- src/mqtt_camera_loudness/static/app.js: Timezone conversion and API limit increase
- src/mqtt_camera_loudness/storage.py: Query ordering fix for recent data retrieval
