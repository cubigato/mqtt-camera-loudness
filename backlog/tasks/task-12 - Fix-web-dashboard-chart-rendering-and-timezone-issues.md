---
id: task-12
title: Fix web dashboard chart rendering and timezone issues
status: Done
assignee: []
created_date: '2025-08-02'
updated_date: '2025-08-02'
labels:
  - bug
  - frontend
dependencies: []
---

## Description

Charts were not displaying data due to Chart.js canvas reuse errors, data filtering issues, and timezone mismatches between frontend and backend

## Acceptance Criteria

- [ ] Charts display real data without errors
- [ ] Timezone handling works correctly for local time display
- [ ] Chart.js canvas reuse errors are resolved
- [ ] Data filtering correctly separates dBFS from RMS data
- [ ] Time range filters show exact duration requested (e.g. Last Hour shows exactly 1 hour)
## Implementation Plan

1. Analyze Chart.js canvas reuse errors and chart destruction logic\n2. Fix timezone mismatch between frontend time calculations and UTC database timestamps\n3. Implement proper data filtering to separate dBFS from RMS metrics\n4. Add chronological sorting of time series data before display formatting\n5. Remove Chart.js time adapter dependency to avoid external library issues\n6. Test with various time ranges and camera selections

## Implementation Notes

Fixed multiple issues with web dashboard chart rendering:\n\n**Chart.js Canvas Issues:**\n- Fixed canvas reuse errors by properly destroying charts and setting references to null\n- Removed interfering test chart code that was blocking real chart creation\n- Added proper error handling around chart creation\n\n**Timezone Handling:**\n- Fixed timezone mismatch where frontend used local time but database stored UTC timestamps\n- Added timezone buffer to time range calculations to capture actual data\n- Implemented proper local time display using toLocaleTimeString() for user-friendly timestamps\n\n**Data Filtering:**\n- Added filtering to separate dBFS data from RMS data (only dBFS should be charted)\n- Improved data validation and error handling for invalid values\n- Added extensive debugging to track data flow and identify issues\n\n**Timeline Ordering:**\n- Fixed chronological ordering by sorting timestamp objects before converting to display strings\n- Ensured timeline progresses correctly from earliest to latest time\n\n**Architecture Decisions:**\n- Kept backend in UTC for robustness (database, APIs, calculations)\n- Frontend displays local time for user convenience\n- Removed Chart.js time adapter dependency to avoid external library complexity\n- Used category scale with local time strings for reliable display\n\n**Files Modified:**\n- static/app.js: Chart creation, data filtering, timezone handling\n- static/index.html: Chart.js library configuration\n- ARCHITECTURE.md: Added 'let it crash' philosophy to error handling\n\nThe dashboard now correctly displays real-time loudness data with proper local time display and robust timezone handling.

Fixed multiple issues with web dashboard chart rendering:\n\n**Chart.js Canvas Issues:**\n- Fixed canvas reuse errors by properly destroying charts and setting references to null\n- Removed interfering test chart code that was blocking real chart creation\n- Added proper error handling around chart creation\n\n**Timezone Handling:**\n- Fixed timezone mismatch where frontend used local time but database stored UTC timestamps\n- Implemented precise UTC time calculation using Date.UTC() to match database timestamps exactly\n- Implemented proper local time display using toLocaleTimeString() for user-friendly timestamps\n- Removed timezone buffer that was causing time range filters to show more data than requested\n\n**Data Filtering:**\n- Added filtering to separate dBFS data from RMS data (only dBFS should be charted)\n- Improved data validation and error handling for invalid values\n- Added extensive debugging to track data flow and identify issues\n\n**Timeline Ordering:**\n- Fixed chronological ordering by sorting timestamp objects before converting to display strings\n- Ensured timeline progresses correctly from earliest to latest time\n\n**Time Range Precision:**\n- Fixed 'Last Hour' showing more than 1 hour of data due to timezone buffer\n- Time ranges now show exact duration requested (1 hour = exactly 1 hour of data)\n- UTC time calculation precisely matches database timestamp format\n\n**Architecture Decisions:**\n- Kept backend in UTC for robustness (database, APIs, calculations)\n- Frontend displays local time for user convenience\n- Removed Chart.js time adapter dependency to avoid external library complexity\n- Used category scale with local time strings for reliable display\n\n**Files Modified:**\n- static/app.js: Chart creation, data filtering, timezone handling, time range precision\n- static/index.html: Chart.js library configuration\n- ARCHITECTURE.md: Added 'let it crash' philosophy to error handling\n\nThe dashboard now correctly displays real-time loudness data with proper local time display, robust timezone handling, and precise time range filtering.
