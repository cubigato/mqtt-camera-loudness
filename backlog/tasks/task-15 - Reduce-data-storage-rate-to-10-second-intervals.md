---
id: task-15
title: Reduce data storage rate to 10-second intervals
status: To Do
assignee: []
created_date: '2025-08-02'
updated_date: '2025-08-02'
labels:
  - backend
  - storage
dependencies: []
---

## Description

Database grows too quickly with current sub-second data collection rate (~118 records/minute per camera). Implement 10-second throttling to reduce storage by 95% while maintaining adequate temporal resolution for loudness monitoring.

## Acceptance Criteria

- [ ] Raw data storage rate reduced to max 1 record per 10 seconds per camera
- [ ] Database growth rate reduced by at least 90%
- [ ] Existing functionality preserved (averaging
- [ ] web dashboard)
- [ ] No data loss during transition period
- [ ] One-off cleanup: Existing high-frequency raw data aggregated to 10-second intervals to reduce current database size
