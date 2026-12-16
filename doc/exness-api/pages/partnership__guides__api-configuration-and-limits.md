---
title: "API Configuration and Limits"
source: "https://www.exness-api.com/partnership/guides/api-configuration-and-limits"
retrieved: "2026-12-16"
---

# API Configuration and Limits

Use the limits below to plan request rates, page sizes and report date ranges.

Use these limits when configuring your integration.

The shared request-rate limit applies to all Partnership operations. The tables list additional limits for specific operations; they are not the complete API inventory. An operation missing from a table does not mean unlimited access. See [API Reference](https://www.exness-api.com/reference/partnership/exness-partner-api) for supported parameters and other restrictions.

## Request rates

| Operation | Requests | Window (seconds) |
| --- | --- | --- |
| All Partnership operations combined | 600 | 60 |
| [POST `/v1/partnership/affiliation`](https://www.exness-api.com/reference/partnership/check-partner-affiliation) | 100 | 60 |
| [POST `/v1/partnership/referral-agent-links`](https://www.exness-api.com/reference/partnership/create-referral-agent-link) | 5 | 60 |
| [POST `/v1/partnership/referral-agent-links/{agent_link_id}/archive`](https://www.exness-api.com/reference/partnership/archive-referral-agent-link) | 60 | 60 |

Shared partner budget

The overall budget is **600 requests per 60 seconds per partner**, shared across all of that partner's API keys. Creating or switching keys does not provide a separate overall budget. Coordinate request scheduling across the applications and workers using those keys.

Operation-specific limits apply in addition to the shared budget. A request must fit both limits where an operation-specific rate is listed.

## Startup flow

1. 1

   Prepare credentials and confirm access with [Send Your First Request](https://www.exness-api.com/partnership/get-started/send-first-request).
2. 2

   Configure request scheduling, page sizes and date ranges using the tables on this page.
3. 3

   Match each request to its operation and apply the shared rate limit, any additional operation limit, and the relevant page-size or date-range settings.
4. 4

   Coordinate request counts across workers and keys for the same partner. Apply backoff when a rate-limit error is returned.

## REST capacity planning

Track the total requests sent for the partner and the requests sent for operations with an additional rate limit. Delay a request when either applicable budget is exhausted. Spread requests over time instead of treating the listed values as permission to send a burst.

Local counters help schedule requests; they do not guarantee server-side capacity, especially if other applications use the same partner's keys. Always handle rate-limit responses.

## Request limits

### Page sizes

For the operations below, `limit` controls the number of rows requested. If you omit it, the default applies.

| Operation | Default rows | Maximum rows |
| --- | --- | --- |
| [GET `/v1/partnership/referral-agent-links`](https://www.exness-api.com/reference/partnership/list-referral-agent-links) | 100 | 1000 |
| [GET `/v1/partnership/autorebates`](https://www.exness-api.com/reference/partnership/list-rebates) | 100 | 1000 |
| [GET `/v1/partnership/autorebates/clients`](https://www.exness-api.com/reference/partnership/list-rebate-clients) | 100 | 1000 |
| [GET `/v1/partnership/autorebates/groups`](https://www.exness-api.com/reference/partnership/list-rebate-groups) | 100 | 1000 |
| [GET `/v1/partnership/autorebates/groups/{group_id}/clients`](https://www.exness-api.com/reference/partnership/list-rebate-group-clients) | 100 | 1000 |
| [GET `/v1/partnership/autorebates/history`](https://www.exness-api.com/reference/partnership/list-rebate-history) | 100 | 1000 |
| [GET `/v1/partnership/autorebates/payments`](https://www.exness-api.com/reference/partnership/list-rebate-payments) | 100 | 1000 |
| [GET `/v1/partnership/autorebates/payments/{payment_id}/rebate-rows`](https://www.exness-api.com/reference/partnership/list-rebate-payment-rebate-rows) | 100 | 1000 |
| [GET `/v1/partnership/autorebates/{rebate_id}/aggregates`](https://www.exness-api.com/reference/partnership/list-rebate-aggregates) | 100 | 1000 |
| [GET `/v1/partnership/autorebates/{rebate_id}/clients`](https://www.exness-api.com/reference/partnership/list-rebate-clients-by-rebate) | 100 | 1000 |
| [GET `/v1/partnership/reports/clients`](https://www.exness-api.com/reference/partnership/list-report-clients) | 100 | 1000 |
| [GET `/v1/partnership/reports/rewards`](https://www.exness-api.com/reference/partnership/list-reward-reports) | 100 | 1000 |
| [GET `/v1/partnership/reports/rewards/secondlevel`](https://www.exness-api.com/reference/partnership/list-second-level-reward-reports) | 100 | 1000 |
| [GET `/v1/partnership/reports/clients/accounts`](https://www.exness-api.com/reference/partnership/list-report-client-accounts) | 10 | 1000 |
| [GET `/v1/partnership/reports/clients/accounts/second-level`](https://www.exness-api.com/reference/partnership/list-second-level-report-client-accounts) | 10 | 1000 |
| [GET `/v1/partnership/reports/conversion`](https://www.exness-api.com/reference/partnership/list-conversion-reports) | 100 | 1000 |
| [GET `/v1/partnership/reports/ib/performance`](https://www.exness-api.com/reference/partnership/get-ib-performance-report) | 100 | 1000 |
| [GET `/v1/partnership/reports/orders`](https://www.exness-api.com/reference/partnership/list-order-reports) | 100 | 1000 |
| [GET `/v1/partnership/reports/orders/pending`](https://www.exness-api.com/reference/partnership/list-pending-order-reports) | 100 | 1000 |
| [GET `/v1/partnership/reports/progress-reward/{compensation_id}/detailed`](https://www.exness-api.com/reference/partnership/get-progress-reward-details) | 20 | 1000 |

These values apply only to the listed operations. Keep filters and ordering unchanged while paging. See [Reports](https://www.exness-api.com/partnership/guides/reports) for report selection and reconciliation.

### Date ranges

| Operation | Condition | Maximum days |
| --- | --- | --- |
| [GET `/v1/partnership/reports/clients/registrations/byday`](https://www.exness-api.com/reference/partnership/list-daily-client-registrations) | Maximum date range | 366 |
| [GET `/v1/partnership/reports/conversion`](https://www.exness-api.com/reference/partnership/list-conversion-reports) | Maximum date range when grouping by day | 180 |
| [GET `/v1/partnership/reports/orders`](https://www.exness-api.com/reference/partnership/list-order-reports) | Maximum date range | 32 |

For larger exports, request smaller date ranges within the applicable limit. Follow the selected operation's date-filter definitions in API Reference.

## Rate-limit errors

On HTTP `429`, inspect the returned code and follow [Troubleshooting Your API Requests](https://www.exness-api.com/partnership/guides/troubleshooting). The Partnership contract documents `Throttled` and numeric `1003` / `AUTH_RATE_LIMIT`; use the response for the selected operation.

- •

  Slow downSlow down requests and honor `Retry-After` when returned.
- •

  Account for other workersAccount for requests from other workers and API keys belonging to the same partner.
- •

  Retry deliberatelyRetry only when the operation is still needed and the applicable recovery guidance permits it. Generate a fresh timestamp and signature for each retry.

## Related pages

- [Guides Overview](https://www.exness-api.com/partnership/guides)
- [Recommended Integration Flow](https://www.exness-api.com/partnership/get-started/recommended-integration-flow)
- [Reports](https://www.exness-api.com/partnership/guides/reports)
- [Troubleshooting Your API Requests](https://www.exness-api.com/partnership/guides/troubleshooting)
- [API Reference](https://www.exness-api.com/reference/partnership/exness-partner-api)
