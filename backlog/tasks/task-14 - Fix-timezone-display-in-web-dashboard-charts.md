---
id: task-14
title: Fix timezone display in web dashboard charts
status: To Do
assignee: []
created_date: '2025-08-02'
updated_date: '2025-08-02'
labels:
  - bug
  - frontend
  - timezone
dependencies: []
---

## Description

Web dashboard has two critical issues: 1) All timestamps are displayed in UTC format with explicit 'UTC' labels, making it difficult for users to relate data to their local time. 2) Raw data charts are limited to 100,000 records, causing recent data to be cut off. For example, when selecting 'Last 24h' for Hof2 camera, the charts should show data until 16:42 CEST but actually stop at 15:18 CEST due to the API limit (missing ~1.5 hours of recent data). The database contains 110,822 records but only 100,000 are displayed. The backend correctly stores all data in UTC format, but the frontend should convert timestamps to local timezone AND ensure all available data is shown.
## Acceptance Criteria

- [ ] Raw data chart shows timestamps in local timezone (CEST)
- [ ] 10-minute averages chart shows timestamps in local timezone
- [ ] Chart labels indicate local timezone instead of UTC
- [ ] Time axis is correctly formatted for local timezone display
- [ ] Backend continues to store and work with UTC internally
- [ ] Raw data API limit is increased or pagination implemented to show all available data
- [ ] All data within selected time range is displayed (currently missing ~1.5h of recent data due to 100k limit)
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
