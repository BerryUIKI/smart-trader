---
title: "Breaking Changes"
source: "https://www.exness-api.com/partnership/changelog/breaking-changes"
retrieved: "2026-12-16"
---

# Breaking Changes

Breaking changes that require client-side migration.

| Date | Change | Client action | Reference |
| --- | --- | --- | --- |
| 2026-10-29 | `GET /v1/partnership/reports/conversion` requires a non-empty `ordering` query parameter. A request without it returns HTTP 400. | Include at least one supported sort field in every request. For example, use `group_by=day&ordering=-day` to sort daily results newest first. | [Get performance statistics (conversion)](https://www.exness-api.com/reference/partnership/list-conversion-reports) |
