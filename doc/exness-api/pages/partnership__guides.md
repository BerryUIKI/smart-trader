---
title: "Guides Overview"
source: "https://www.exness-api.com/partnership/guides"
retrieved: "2026-12-16"
---

# Guides Overview

Guides explain how to complete a task. The [API Reference](https://www.exness-api.com/reference/partnership/exness-partner-api) supplies the exact fields, parameters and responses for each operation.

## Choose your task

[Limits

API Configuration and Limits

Plan request rates, page sizes and report date ranges.

](https://www.exness-api.com/partnership/guides/api-configuration-and-limits)[Links

Partner Links and Attribution

Obtain partner links and attribution identifiers.

](https://www.exness-api.com/partnership/guides/partner-profile-links)[Campaigns

Campaigns

Create campaigns and tracking links.

](https://www.exness-api.com/partnership/guides/campaigns)[Reporting

Reports

Select and export commercial reports.

](https://www.exness-api.com/partnership/guides/reports)[Rebates

Rebates

Inspect rebate configuration and reconcile results.

](https://www.exness-api.com/partnership/guides/autorebates)[Referrals

Referral Agents

Create and maintain referral-agent links.

](https://www.exness-api.com/partnership/guides/referral-agents)[Tiers

Partner Tiers and Progress Rewards

Inspect tier conditions and progress rewards.

](https://www.exness-api.com/partnership/guides/partner-tiers)

## EXD Transfers

Use [Get EXD partner wallet balance](https://www.exness-api.com/reference/partnership/get-exd-partner-wallet-balance) to check your current balance and whether EXD transfers are enabled before creating a transfer. An API key with `partnership.all:read` or `partnership.all` can read the balance. Check `service_enabled` for availability. A zero balance alone does not indicate that transfers are disabled.

Use [Transfer EXD to clients](https://www.exness-api.com/reference/partnership/transfer-exd-to-clients) to send Exness Dollars (EXD) from your partner wallet to eligible referred clients. Your partner account must have EXD transfers enabled, and your API key must have `partnership.all`.

- Include 1 to 100 unique client UIDs. The `amount` applies to each recipient. For example, `10.00` EXD for three clients creates an operation for `30.00` EXD.
- Check the operation status in the response. `PENDING` means the transfer is still processing.
- If the request times out or you lose the response, resend the same body with the same `operation_uid` and a fresh signature to retrieve the existing operation if it was created.

## OpenAPI download

[Download OpenAPI YAML](https://www.exness-api.com/openapi/partnership.public.yaml)

The YAML defines the request and response contract. The current contract version is `1.1.0`. See [Releases](https://www.exness-api.com/partnership/changelog/releases) for release notices.

## Integration resources

- [Recommended Integration Flow](https://www.exness-api.com/partnership/get-started/recommended-integration-flow)
- [Code Examples](https://www.exness-api.com/partnership/guides/code-examples)
- [Troubleshooting Your API Requests](https://www.exness-api.com/partnership/guides/troubleshooting)
- [API Reference](https://www.exness-api.com/reference/partnership/exness-partner-api)
