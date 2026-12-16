---
title: "Recommended Integration Flow"
source: "https://www.exness-api.com/partnership/get-started/recommended-integration-flow"
retrieved: "2026-12-16"
---

# Recommended Integration Flow

Start with a successful signed request. Use the identifiers returned in the response for subsequent requests, and follow the recovery guidance for your integration.

## Recommended journey

1. 1

   Create an API key and store credentials securely. Follow [Authentication](https://www.exness-api.com/authentication/api-key-and-host-setup).
2. 2

   Choose the scopes required for your integration when creating the API key.
3. 3

   Send a signed request to retrieve your default partner link and confirm that your credentials and read access work.
4. 4

   Apply the shared partner request budget and the operation settings from [API Configuration and Limits](https://www.exness-api.com/partnership/guides/api-configuration-and-limits) before starting recurring requests or exports.
5. 5

   Choose what you want to build: manage campaigns, retrieve reports, check rebate payments, manage referral-agent links, or monitor your partner tier. Open the corresponding guide for the next steps.
6. 6

   If your workflow requires creating a campaign or referral-agent link, save the identifier returned in the response. Use it in subsequent requests to retrieve or update that resource.
7. 7

   Keep filters and ordering unchanged while paging through reports. Re-read recent data when reconciling asynchronous results.
8. 8

   Handle errors by their HTTP status and machine-readable code. After an unknown write outcome, read current state before deciding whether to repeat the write.

## Example pseudo-code

Conceptual pseudo-code; `signed_request`, storage and application decisions must be implemented by your integration.

```text
credentials = load_credentials_from_secure_backend_storage()
link = signed_request(GET, /v1/partnership/partner/default-link)
existing_campaigns = signed_request(GET, /v1/partnership/campaigns)
if application_requires_a_new_campaign:
    try:
        campaign = signed_request(POST, /v1/partnership/campaigns, campaign_input)
        store(campaign.campaign_code)
    on timeout_or_connection_loss:
        campaigns = signed_request(GET, /v1/partnership/campaigns)
        reconcile_with_the_intended_change(campaigns)
        require_a_decision_before_another_create()
```

## Decision points

| Situation | Next action |
| --- | --- |
| You only need reports or rebate results | Use `partnership.all:read` for reads. Use `partnership.all` if you also need to change rebate settings. |
| You need to create a campaign or referral-agent link | Use `partnership.all`. Check the operation’s required fields and restrictions in [API Reference](https://www.exness-api.com/reference/partnership/exness-partner-api) before sending the request. |
| An EXD transfer times out or its response is lost | Retry with the same body, the same `operation_uid` and a fresh signature. See [EXD Transfers](https://www.exness-api.com/partnership/guides#exd-transfers). |
| Another write times out or its response is lost | Read the resource or its list and compare the returned state with your intended change. If the outcome remains unclear, do not automatically repeat the write. |
| A report does not yet reflect a recent change | Re-read the affected report with the same filters. Keep filters and ordering unchanged while paging. Reports update asynchronously; pages and report families do not share a guaranteed snapshot. |
| A rebate batch is `PROCESSED` | Inspect rejected amounts and individual row statuses. A completed batch does not mean every row was paid. See [Rebates](https://www.exness-api.com/partnership/guides/autorebates#interpreting-status). |
| You need shared-report data or different referral-agent terms | These operations are not available in this API version. Referral-agent responses expose the current terms and shared-report configuration only. |
| A read receives a temporary error or rate limit | Follow the retry rule for the returned error code in [Troubleshooting](https://www.exness-api.com/partnership/guides/troubleshooting). Use backoff where instructed and honor `Retry-After` when returned. Generate a fresh timestamp and signature for each retry. |

## Related pages

- [Guides Overview](https://www.exness-api.com/partnership/guides)
- [Troubleshooting Your API Requests](https://www.exness-api.com/partnership/guides/troubleshooting)
- [Core Concepts](https://www.exness-api.com/partnership/core-concepts)
