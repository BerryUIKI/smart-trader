---
title: "Partner API OpenAPI Specification"
source: "https://www.exness-api.com/openapi/partnership.public.yaml"
retrieved: "2026-12-16"
---

# Partner API OpenAPI Specification

Official machine-readable API contract, reproduced verbatim below.

- [Source](https://www.exness-api.com/openapi/partnership.public.yaml)
- [Local YAML](partnership.public.yaml)

````yaml
---
openapi: 3.1.1
info:
  title: Exness Partner API
  version: 1.1.0
  description: |
    OpenAPI contract for Exness Partner API.

    The paths in this document are public Exness Partner API routes.

    Domain model:
    - Partner = commercial participant who uses partner links to attract clients and can receive rewards from eligible client activity.
    - Partner link = trackable public link or code used to attribute a registering client to a partner.
    - Client = person identified by `client_uid` who registers through partner attribution and can own one or more trading accounts.
    - Client attribution = association between a client or a client trading account and a partner. A client and that client's trading accounts can be attributed to different partners.
    - Client trading account = trading account owned by a client. The Client accounts and Client transactions reports provide information about activity on that account.
    - Campaign = partner-defined grouping of links and tracking attributes used to compare acquisition and conversion performance.
    - Reward order = reward contribution calculated from an eligible closed client order.
    - Reward = partner earnings from eligible trading activity by referred clients, paid as an aggregate of reward orders. Daily and instant rewards use different processing cycles; the API does not define a delivery-time SLA for either cycle.
    - Rebate = portion of partner reward returned to a client. A rebate can be calculated and processed through an automated configuration.
    - Rebate row = rebate amount calculated for one client trading account from the corresponding reward and rebate percentage. Its status and error fields show the processing result.
    - Rebate payment = aggregate over the rebate rows included in one payment. Its amounts, status, and processing result summarize those rows.
    - IB partner = partner whose eligible client trading activity can generate revenue-share rewards.
    - Revenue share = reward model in which eligible client trading activity contributes to a partner's reward. Calculation can vary by the client's trading account type.
    - Subpartner = partner registered under a master partner. The subpartner receives first-level reward, while the master partner can receive second-level reward.
    - Referral agent = agent who attracts clients directly for a master partner through a dedicated link and receives an agreed share of the master's reward for those clients.
    - Referral-agent link = link owned by a master partner and used by a referral agent to attract clients for that master partner. The link is used to track which clients were attracted by the referral agent.
    - Referral-agent agreement = versioned reward-share terms agreed between a master partner and a referral agent. The effective dates determine which reward-share percentage applies.
    - Referral-agent reward row = calculation record that links a processed partner reward to the agreement and reward-share percentage used for the agent payment.
    - Shared-report access = configuration that records report access granted by a master partner to a referral agent. This API version returns the configuration but does not include operations to change it or retrieve shared-report data.
    - Partner tier = partner reward level determined by qualification conditions. Current tier and qualification tier can differ.
    - Progress reward = additional compensation associated with reaching a higher partner tier during an applicable benefit period.
    - Report = read-only analytical view over partner-related commercial data. Report data is updated asynchronously, and changes may appear in different report families at different times.


    General API rules:

    Authorization:
    - The primary authentication method is request signing with an API key.
    - Signed requests use the `EXN-*` headers documented in the security schemes.
    - `EXN-DATA` contains a base64url-encoded JSON payload with the fields that are signed.
    - `EXN-SIGN` contains the Ed25519 signature of the decoded `EXN-DATA` payload.
    - `EXN-DATA` and `EXN-SIGN` must use base64url without `=` padding.
    - `EXN-SIGN-VERSION` must be `1`.
    - The signed payload must contain:
      - `api_key`: same value as `EXN-API-KEY`
      - `idempotency_key`: reserved signing field; use an empty string for the current Partnership API
      - `timestamp`: Unix time in milliseconds, same value as `EXN-TIMESTAMP`
      - `sign_version`: same value as `EXN-SIGN-VERSION`
      - `method`: uppercase HTTP method, for example `POST`
      - `path`: request path with query string exactly as sent by the client
      - `body_hash`: SHA-256 hash of the request body, base64url-encoded without padding
    - `EXN-SIGN` signs the decoded `EXN-DATA` payload bytes, not the base64url string.
    - For requests without a body, `body_hash` is the SHA-256 hash of the empty string, base64url-encoded without padding.
    - Query strings must be signed exactly as transmitted. Clients must not reorder or re-encode query parameters after signing.
    - Use the query encoding defined for each parameter. Repeat conversion tags for multiple values; keep the query exactly as transmitted when signing.
    - The timestamp must be close to the server time. Clients should generate a fresh signature for every request.
    - The API key must be allowed to access the requested partner, source IP, and operation scope.
    - Authentication headers are modeled as OpenAPI security schemes, not as ordinary operation parameters.
    - Authentication and request-processing errors use the numeric envelope documented below. Partnership operation errors use the string-code error response documented below.
    - Handle errors using the HTTP status and the returned error code. Use messages as explanations, not as exact strings to match.

    Scopes:
    - Read operations require `partnership.all:read`.
    - State-changing operations require `partnership.all`.
    - `partnership.all` includes read and write product access.
    - `partnership.all:read` is read-only and must not allow campaign, rebate, referral-agent, or report-comment mutations.

    Resource access:
    - Requests operate in the context of the partner associated with the API key.
    - Responses include only resources that the API key is allowed to access for that partner.
    - When a requested identifier does not exist or is not accessible to the partner, the API returns the string error code `NotFound` where that error is documented for the operation.

    Operation input:
    - Send the path, query, header, and request-body fields documented for the operation. Do not rely on behavior for undocumented inputs.
    - Operation descriptions list only endpoint-specific rules and restrictions. The general authorization, resource-access, and input rules in this section apply unless an operation says otherwise.

    Date and time:
    - all date-time values are returned in UTC when the field represents an absolute timestamp
    - ISO 8601 format with explicit offset is preferred, for example `2026-08-25T12:30:00+00:00`
    - report filters may also accept date-only values where the endpoint schema documents them

    Pagination and filtering:
    - list and report endpoints use offset pagination unless explicitly documented otherwise
    - `limit` controls page size and `offset` controls the starting row
    - clients should keep filter sets stable while paginating through reports
    - report endpoints may be eventually consistent; repeat reads with stable filters and interpret the identifiers defined by the selected report
    - clients should not infer totals by page size alone; use response metadata when provided

    Monetary and volume values:
    - monetary, rebate, reward-share, and volume values may be represented as strings or numbers as defined by each operation schema
    - clients should parse monetary values as decimals and avoid binary floating-point precision for accounting workflows

    Request replay and recovery:
    - EXD client transfers use the body field `operation_uid` to identify retries. See the operation for retry instructions.
    - `idempotency_key` remains a reserved field in `EXN-DATA` and must be an empty string
    - the other Partnership write operations do not use an idempotency key to prevent duplicate execution
    - after an unknown outcome on another write operation, read the affected resource or list before deciding whether to retry
    - a repeated create request may return a conflict when the resource or unique value was already created

    Client journeys:

    Before you start:
    1. You must have access to Partner Personal Area to create and manage an API key.
    2. The integration must use an active API key.
    3. The API key must include `partnership.all:read` for read-only integrations or `partnership.all`
       for integrations that create or change Partnership data.
    4. Store your API key and private signing key securely in trusted backend infrastructure. Do not expose them to browser code.

    Campaign and link journey:
    1. Read existing partner links with `GET /v1/partnership/partner/links`.
    2. Create a campaign and its initial link with `POST /v1/partnership/campaigns`.
    3. Add more links to the campaign with `POST /v1/partnership/campaigns/{campaign_code}/links`.
    4. Report operations use different attribution parameters: `campaign_code`, `link_code`, or `partner_code`.
       `partner_code` and `link_code` identify the same partner link; send only the parameter defined for the selected operation. The Client transactions report does not accept campaign or link filters.
    5. Update the campaign title, description, or archive state with
       `PATCH /v1/partnership/campaigns/{campaign_code}`.

    Reports journey:
    1. Use `GET /v1/partnership/reports/clients` for client-level information about referred clients.
    2. Use `GET /v1/partnership/reports/clients/accounts` when trading-account-level information is required.
    3. Use `GET /v1/partnership/reports/ib/performance` for Performance statistics.
       Use `GET /v1/partnership/reports/conversion` for conversion metrics.
       Each report supports its own filters and grouping fields.
    4. Use Reward history to analyze credited partner rewards and Client transactions to inspect the closed client orders
       associated with those rewards.
    5. Use progress-reward reports to track qualification progress and compensation details.
    6. Keep the same filters and ordering while paginating with `limit` and `offset`.
       Report pagination does not provide a stable snapshot while report data is changing.
    7. Report data is updated asynchronously. Recent changes can become visible in different report families at different times.

    Rebates journey:
    1. Use `GET /v1/partnership/autorebates` to list generated rebates by period and status.
    2. Use the group, client, and rule endpoints to inspect or manage rebate configuration. Write operations require `partnership.all`.
    3. Monitor rebate history, payment status, and payment rebate rows for reconciliation.
    4. Interpret batch, row, and payment statuses separately. A processed batch can include rejected rows; use individual row statuses and processed, rejected, and error amounts to reconcile the outcome.
    5. Processing error_code values in rebate records are separate from HTTP errors. This API version does not expose payment-retry operations.

    Referral-agent journey:
    1. Set up a referral agent by creating a dedicated link with `POST /v1/partnership/referral-agent-links`.
       The master partner owns the link, and the referral agent uses it to attract clients for the master partner.
    2. Read referral-agent links to show each agent's status, reward share, and shared-report configuration.
    3. Update the link alias with `PATCH /v1/partnership/referral-agent-links/{agent_link_id}`.
    4. Archive the link when it should no longer be used for new referrals.
    5. The current contract returns commercial terms and shared-report configuration, but does not include operations
       to change them or retrieve shared-report data.

    Consistency and recovery:
    - read endpoints are safe to retry
    - after an EXD client transfer timeout or connection failure, retry the same transfer with the same `operation_uid` and fresh authentication headers
    - after a timeout or connection failure on another write operation, read the affected resource or list before deciding whether to retry
    - reports can lag behind write operations and rebate payments; clients should reconcile through report rows and payment identifiers
    - public errors are non-retryable by default unless the code indicates rate limiting or temporary unavailability

    Public error contract:

    Partnership operation errors use this string-code error response:

    ```json
    {
      "code": "ValidationError",
      "message": "Invalid input.",
      "details": [
        {
          "field": "date_from",
          "code": "required",
          "message": "This field is required."
        }
      ]
    }
    ```

    - For Partnership operation errors, use the string `code` with the HTTP status to identify the error.
    - `message` explains the error. Its wording may vary, so do not match it as an exact string.
    - `details` is optional. It can contain an array, object, or string with additional information about the error.
    - For validation errors, structured `details` may identify the affected field and provide a validation code and explanation.
    - Each response represents one top-level error. Multiple field validation failures can be listed in `details`.
    - Errors are non-retryable by default. Retry only when the table explicitly allows it.

    Authentication, signature, permission, rate-limit, and request-processing failures use a numeric error response:

    ```json
    {
      "code": 1001,
      "error_message": "AUTH_INVALID_SIGNATURE",
      "description": "signature verification failed"
    }
    ```

    - For numeric errors, `code` is a number and `error_message` is its stable error name.
    - `description` is optional additional information. Do not rely on its exact wording.
    - `retry_after` is an optional RFC 3339 timestamp. Rate-limit responses also return `Retry-After` as seconds.
    - Errors can use either format. Check the HTTP status and the fields returned before choosing how to handle them.

    | `code` | HTTP | What it means | Retry behavior | Client action |
    | --- | ---: | --- | --- | --- |
    | `ValidationError` | 400 | Request validation failed, including bad-request or conflict conditions returned as validation errors. | Do not retry unchanged. | Correct the request using `details`; for an uncertain state, read the resource before deciding whether to submit a changed request. |
    | `NotUnique` | 400 | A campaign or campaign-link value conflicts with an existing value. | Do not retry unchanged. | Choose a different unique value or read the existing campaign or link. |
    | `ManyItems` | 400 | A campaign or campaign-link limit was reached. | Do not retry unchanged. | Review the existing campaigns or links and reuse an existing resource where possible. Do not retry the same create request until the limit has been resolved. |
    | `AuthenticationFailed` | 401 | A Partnership service rejected the authenticated request after request authentication. API-key and request-signature failures use the numeric authentication errors below. | Do not retry unchanged. | Check the request authorization context. When the response uses the numeric envelope, follow the action for its `error_message`. |
    | `PermissionDenied` | 403 | The authenticated identity cannot perform the operation or access the requested partner data. | Do not retry unchanged. | Use credentials with the required Partnership permission and resource access. |
    | `NotFound` | 404 | The resource does not exist or is not available to the partner. | Do not retry unchanged. | Verify the identifier and current resource list. |
    | `Throttled` | 429 | A Partnership operation rate limit was exceeded. | Retry after waiting; use backoff. | Slow down the request rate and honor `Retry-After` when it is returned. |
    | `Error` | 500 | A Partnership operation failed because a required service could not complete the request. | Retry only when safe. | Retry reads with backoff; for an uncertain write, read current state before deciding whether to retry. |
    | `ServiceTransportError` | 504 | A service required by the Partnership operation could not be reached or timed out. | Retry with exponential backoff. | For an uncertain write, read the affected resource before sending another write. |

    Authentication and request-processing errors:

    | `code` | `error_message` | HTTP | What it means | Retry behavior | Client action |
    | ---: | --- | ---: | --- | --- | --- |
    | `1` | `SYSTEM_BAD_GATEWAY` | 502 | The API could not complete the request to the Partnership service. | Retry with backoff. | Retry reads; for an uncertain write, read current state before deciding whether to retry. |
    | `2` | `SYSTEM_TEMPORARY_UNAVAILABLE` | 503 | A required service is temporarily unavailable or the request deadline was exceeded. | Retry with backoff. | Retry reads; for an uncertain write, read current state before deciding whether to retry. |
    | `3` | `SYSTEM_INTERNAL_ERROR` | 500 | The API encountered an unexpected internal error. | Retry only when safe. | Retry reads with backoff; check current state before retrying a write. |
    | `1000` | `AUTH_INVALID_API_KEY` | 401 | The API key is invalid, expired, revoked, or not allowed for the request source. | Do not retry unchanged. | Check the API key, its state, and its allowed source IP. |
    | `1001` | `AUTH_INVALID_SIGNATURE` | 401 | The request signature or signed timestamp is invalid. | Do not retry unchanged. | Rebuild the signature from the exact method, path, query, body, headers, and a fresh timestamp. |
    | `1002` | `AUTH_FORBIDDEN` | 403 | The API key does not have a required operation scope. | Do not retry unchanged. | Use an API key with the required Partnership scope. |
    | `1003` | `AUTH_RATE_LIMIT` | 429 | The authentication rate limit was exceeded. | Retry after waiting; use backoff. | Honor `Retry-After` and reduce request rate. |
    | `3001` | `REQUEST_INVALID_PARAMETERS` | 400 | Required headers or signed request data are malformed or inconsistent. | Do not retry unchanged. | Correct the headers or signed values named by `description`, then sign the exact request again. |


    Glossary:
    - `partner_uid`: stable identifier of the partner.
    - `partner_account`: partner account used to receive rewards and fund rebates.
    - `partner_code`: identifier embedded in a partner link and used during client registration to attribute the client to the corresponding partner. In this API, `partner_code` and `link_code` refer to the same link identifier; the field name depends on the operation.
    - `link_code`: alternative field name for `partner_code`, representing the same partner-link identifier.
    - `campaign_code`: stable partner campaign identifier used in campaign links and supported report filters.
    - `client_uid`: identifier of a referred client.
    - `client_account`: trading account associated with a referred client.
    - `reward_order`: reward contribution associated with an eligible closed client order.
    - `reward`: partner earnings from eligible client trading activity, represented as an aggregate of reward orders for a partner, client account, and payout cycle.
    - `revenue_share`: payout category used for IB partner rewards; it is not a separate reward record.
    - `first-level reward`: reward earned by the partner directly attributed to the client activity.
    - `second-level reward`: reward earned by a master partner from eligible activity attributed through a subpartner.
    - `rebate_id`: identifier of a generated rebate batch or period.
    - `rebate_row_id`: identifier of a client-account rebate calculation row.
    - `payment_id`: identifier of a rebate-payment aggregate used to reconcile its included rebate rows.
    - `group_id`: rebate group identifier.
    - `rule_id`: rebate rule identifier.
    - `agent_link_id`: referral-agent link identifier.
    - `share_perc`: percentage of the master's eligible reward assigned to the referral agent by the applicable agreement.
    - `shared_reports`: shared-report configuration returned for a referral-agent link. This API version does not include operations to retrieve shared-report data.
    - `order_id` query parameter: raw numeric trading order number used by the Client transactions report filter.
    - `order_id` in a Client transactions report row: composite string in `<server_code>:<order_number>` format. Extract the numeric part after `:` before using it in the `order_id` filter.
    - `compensation_id`: identifier of a progress-reward compensation record.


    Common troubleshooting scenarios:
    - A read-only key calling a write endpoint returns `403`; use a key with `partnership.all` or keep the integration read-only.
    - An empty report page is a valid result; confirm filters, retry later for recent periods, and reconcile with overlapping windows.
    - A campaign, rebate group, or referral-agent link may return `404` when the identifier is wrong or belongs to another partner.
security:
- ExnApiKeyAuth: []
  ExnTimestampAuth: []
  ExnDataAuth: []
  ExnSignatureAuth: []
  ExnSignVersionAuth: []
servers:
- url: https://{api_host}
  description: Replace the host with the Partnership API host provided for your access.
  variables:
    api_host:
      default: <your-api-host>
      description: Your Partnership API host, without the scheme or a path.
tags:
- name: Partner
  description: >-
    Partner profile, attribution, links, commission configuration, registration status, and partner-level summary APIs. Use this area to discover your partner setup and public tracking
    links before building reporting or automation flows.
- name: Campaigns
  description: Partner campaign and campaign-link management APIs. Campaigns group partner traffic and provide stable identifiers for attribution and report filtering.
- name: Reports
  description: >-
    Partner reports for clients, rewards, orders, conversion, IB, and progress-reward data. Report reads support polling and reconciliation with stable filters and identifiers. The client-comment
    operation creates or replaces a partner annotation.
- name: Rebates
  description: Create and manage rebate groups, client settings, and rules; review generated rebate batches, rows, and payments.
- name: Referral Agents
  description: >-
    Referral-agent management APIs. Use these operations to set up referral agents with dedicated master-partner-owned links, read their status and commercial configuration, rename their
    links, and archive links that should no longer accept new attribution.
- name: EXD
  description: Check your partner wallet balance and transfer EXD to eligible referred clients.
paths:
  "/v1/partnership/exd/partner-wallet":
    get:
      tags:
      - EXD
      summary: Get EXD partner wallet balance
      operationId: getExdPartnerWalletBalance
      description: |
        Return the current balance, incoming EXD total, and EXD transfer availability for the partner associated with your API key.

        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.

        Business rules:
        - Send the signed GET request without query parameters or a request body.
        - Check `service_enabled` to see whether EXD transfers are enabled for your partner account.
        - If EXD transfers are disabled, the API returns HTTP 200 with `service_enabled: false` and both balances are `"0.00"`.
        - Both balances are decimal strings. Parse them as decimals and allow a variable number of decimal places.
        - A positive current balance does not guarantee a transfer will succeed. Transfers also check client eligibility and funds needed for unfinished transfers.

        Rate limits:
        - This operation counts toward the shared [Partnership API rate limit](/partnership/guides/api-configuration-and-limits).

        Consistency and recovery notes:
        - For temporary errors, retry with backoff and fresh authentication headers. Honor `Retry-After` when returned. For authentication or access errors, correct the cause before retrying.
      responses:
        '200':
          description: EXD partner wallet balance and transfer availability.
          content:
            application/json:
              schema:
                "$ref": "#/components/schemas/ExdPartnerWallet"
              examples:
                enabled:
                  summary: EXD transfers enabled
                  value:
                    current_balance: '50.00'
                    income_balance: '120.00'
                    service_enabled: true
                    currency: EXD
                disabled:
                  summary: EXD transfers disabled
                  value:
                    current_balance: '0.00'
                    income_balance: '0.00'
                    service_enabled: false
                    currency: EXD
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/exd/transfers/clients":
    post:
      tags:
      - EXD
      summary: Transfer EXD to clients
      operationId: transferExdToClients
      description: |
        Transfer EXD from your partner wallet to one or more eligible referred clients. The `amount` applies to each recipient.

        Required scopes:
        - write: `partnership.all`.

        Business rules:
        - EXD transfers must be enabled for your partner account.
        - Use the authenticated partner's UID. You can get it from the `uid` field returned by `GET /v1/partnership/partner/summary`.
        - Provide 1 to 100 distinct client UIDs. Every client must be referred by you and eligible to receive EXD.
        - The amount must be greater than zero and have at most two decimal places. The total is `amount` multiplied by the number of recipients. Your available EXD balance must cover the total after accounting for unfinished transfers.
        - Sign the request as usual for the Partnership API. The request body does not require a separate verification token.

        Rate limits:
        - This operation has a dedicated rate limit of 20 requests per minute per API key. Honor `Retry-After` when returned.

        Consistency and recovery notes:
        - A successful response returns the operation and its current status. `PENDING` means processing is still in progress. `SUCCESS` means all transfers succeeded, `PARTIAL_SUCCESS` means some succeeded, and `ERROR` means all failed.
        - Generate a new `operation_uid` for each new transfer. If the outcome is unknown after a timeout or connection failure, retry with the same body and a fresh signature. The same partner and `operation_uid` identify the existing operation, whose current status can differ from the original response.

        Possible errors:
        - `InvalidOperationError` (400): Check that the partner UID matches your account, the recipients are eligible referred clients, and the operation UID was generated for this transfer.
        - `NotEnoughFundsError` (400): Check your available EXD balance, including transfers still in progress.
        - `PermissionDenied` (403): Check whether EXD transfers are enabled for your partner account.
        - `ValidationError` (422): Correct the invalid request fields using `details`.
      x-public-error-codes:
      - InvalidOperationError
      - NotEnoughFundsError
      - PermissionDenied
      - ValidationError
      requestBody:
        required: true
        content:
          application/json:
            schema:
              "$ref": "#/components/schemas/ExdClientTransferRequest"
      responses:
        '200':
          description: The transfer operation and its current status.
          content:
            application/json:
              schema:
                "$ref": "#/components/schemas/ExdClientTransferOperation"
        '400':
          description: Invalid request, invalid transfer, or insufficient EXD balance.
          content:
            application/json:
              schema:
                oneOf:
                - title: Request validation error
                  type: object
                  required: [code, error_message]
                  properties:
                    code:
                      type: integer
                      enum: [3001]
                    error_message:
                      type: string
                      enum: [REQUEST_INVALID_PARAMETERS]
                    description:
                      type: string
                - title: EXD transfer error
                  type: object
                  required: [code, message]
                  properties:
                    code:
                      type: string
                      enum: [InvalidOperationError, NotEnoughFundsError]
                    message:
                      type: string
                    details:
                      type: object
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '422':
          description: One or more request fields are invalid.
          content:
            application/json:
              schema:
                type: object
                required: [code, message, details]
                properties:
                  code:
                    type: string
                    enum: [ValidationError]
                  message:
                    type: string
                    example: Invalid input.
                  details:
                    type: array
                    items:
                      "$ref": "#/components/schemas/ErrorDetail"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/campaigns/{campaign_code}":
    get:
      tags:
      - Campaigns
      summary: "Get campaign details"
      description: |
        Retrieve one campaign by `campaign_code`, including its metadata, reward schema, base link, and campaign links. Use this operation before editing a campaign or displaying its current configuration.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: getCampaign
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: campaign_code
        required: true
        in: path
        description: "Stable campaign identifier returned by the campaign list and accepted by campaign-specific operations."
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - campaign_code
                - title
                - link_count
                - archived
                - is_blocked
                - base_link
                - created
                - links
                - reward_schema
                properties:
                  campaign_code:
                    type: string
                    description: campaign code
                  title:
                    type: string
                    description: campaign title
                  link_count:
                    type: integer
                    example: 1
                    description: number of agent links in campaign
                  archived:
                    type: boolean
                    example: true
                    description: whether campaign archived or not
                  is_blocked:
                    type: boolean
                    example: true
                    description: is campaign blocked
                  base_link:
                    type: string
                    description: campaign base agent link
                  created:
                    type: string
                    example: '2026-07-30T10:30:00Z'
                    description: campaign creation date
                    format: date-time
                  links:
                    type: array
                    items:
                      type: object
                      required:
                      - link
                      - platform
                      - os
                      - tags
                      properties:
                        link:
                          type: string
                          description: campaign selected agent link
                        platform:
                          type: string
                          description: type of platform, e.g., mobile
                        os:
                          type: string
                          description: type of os, e.g., android, ios
                        tags:
                          type: array
                          items:
                            type: string
                          description: agent link tags
                    description: campaign links
                  reward_schema:
                    type: string
                    description: 'Reward model of the campaign: revenue_share or cpa.'
                    enum:
                    - revenue_share
                    - cpa
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
    patch:
      tags:
      - Campaigns
      summary: "Update campaign"
      description: |
        Change the title, description, or archived state of a campaign. An archived campaign cannot be updated. The response returns the campaign after the update; read it again after an unknown write outcome before deciding whether to retry.
        
        Required scopes:
        - write: `partnership.all`.
        
        Runtime restrictions:
        - The campaign must belong to the partner associated with the API key. Archived campaigns cannot be updated.
        
        Rules:
        - `title`, when supplied, can contain up to 100 characters.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The current Partnership API does not provide idempotent-write semantics. After a timeout or connection failure, read the affected resource or list before deciding whether to retry.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
        - `NotUnique`
      operationId: updateCampaign
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      - NotUnique
      parameters:
      - name: campaign_code
        required: true
        in: path
        description: "Stable campaign identifier returned by the campaign list and accepted by campaign-specific operations."
        schema:
          type: string
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                title:
                  description: campaign title
                  type: string
                  maxLength: 100
                description:
                  description: campaign description
                  type: string
                archived:
                  description: archives the campaign
                  type: boolean
        required: true
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - campaign_code
                - title
                - link_count
                - archived
                - is_blocked
                - base_link
                - created
                - links
                - reward_schema
                properties:
                  campaign_code:
                    type: string
                    description: campaign code
                  title:
                    type: string
                    description: campaign title
                  link_count:
                    type: integer
                    example: 1
                    description: number of agent links in campaign
                  archived:
                    type: boolean
                    example: true
                    description: whether campaign archived or not
                  is_blocked:
                    type: boolean
                    example: true
                    description: is campaign blocked
                  base_link:
                    type: string
                    description: campaign base agent link
                  created:
                    type: string
                    example: '2026-07-30T10:30:00Z'
                    description: campaign creation date
                    format: date-time
                  links:
                    type: array
                    items:
                      type: object
                      required:
                      - link
                      - platform
                      - os
                      - tags
                      properties:
                        link:
                          type: string
                          description: campaign selected agent link
                        platform:
                          type: string
                          description: type of platform, e.g., mobile
                        os:
                          type: string
                          description: type of os, e.g., android, ios
                        tags:
                          type: array
                          items:
                            type: string
                          description: agent link tags
                    description: campaign links
                  reward_schema:
                    type: string
                    description: 'Reward model of the campaign: revenue_share or cpa.'
                    enum:
                    - revenue_share
                    - cpa
        '400':
          "$ref": "#/components/responses/CampaignUpdateBadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/campaigns":
    get:
      tags:
      - Campaigns
      summary: "Get campaigns list"
      description: |
        List campaigns for the selected reward model, including their links and archive state. 
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listCampaigns
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - campaign_code
                      - title
                      - link_count
                      - archived
                      - base_link
                      - link_code
                      - created
                      - links
                      - reward_schema
                      properties:
                        campaign_code:
                          type: string
                          description: campaign code
                        title:
                          type: string
                          description: campaign title
                        link_count:
                          type: integer
                          example: 1
                          description: number of agent links in campaign
                        archived:
                          type: boolean
                          example: true
                          description: whether campaign archived or not
                        base_link:
                          type: string
                          description: campaign base agent link
                        link_code:
                          type: string
                          description: campaign default partner_code
                        created:
                          type: string
                          example: '2026-07-30T10:30:00Z'
                          description: campaign creation date
                          format: date-time
                        links:
                          type: array
                          items:
                            type: object
                            required:
                            - link
                            - platform
                            - os
                            - tags
                            - link_code
                            - is_blocked
                            - is_custom
                            properties:
                              link:
                                type: string
                                description: campaign selected agent full link
                              platform:
                                type: string
                                description: type of platform, e.g., mobile
                              os:
                                type: string
                                description: type of os, e.g., android, ios
                              tags:
                                type: array
                                items:
                                  type: string
                                description: agent link tags
                              link_code:
                                type:
                                - string
                                - 'null'
                                description: Campaign link or partner code when returned by the service.
                              is_blocked:
                                type: boolean
                                example: true
                                description: is link/code blocked
                              is_custom:
                                type: boolean
                                example: true
                                description: is link/code are partner custom code
                          description: campaign links
                        reward_schema:
                          type: string
                          description: 'Reward model of the campaign: revenue_share or cpa.'
                          enum:
                          - revenue_share
                          - cpa
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: Total number of matching records.
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
      parameters:
      - name: reward_schema
        in: query
        required: false
        description: Return campaigns for this reward model.
        schema:
          type: string
          enum:
          - revenue_share
          - cpa
          default: revenue_share
      - name: archived
        in: query
        required: false
        description: Filter campaigns by their archived state.
        schema:
          type: boolean
      - name: is_blocked
        in: query
        required: false
        description: Filter by whether the partner link/code is blocked.
        schema:
          type: boolean
      - name: is_custom
        in: query
        required: false
        description: Filter by whether the link is a custom partner code.
        schema:
          type: boolean
      - name: partner_code
        in: query
        required: false
        description: Filter campaigns by partner-link codes. Send a comma-separated list.
        schema:
          type: array
          items:
            type: string
        style: form
        explode: false
    post:
      tags:
      - Campaigns
      summary: "Create campaign"
      description: |
        Create a campaign and its initial tracking link. Supply the campaign metadata and reward schema, then use the returned `campaign_code` for subsequent campaign and reporting requests.
        
        Required scopes:
        - write: `partnership.all`.
        
        Rules:
        - `title` can contain up to 100 characters.
        - `description`, when supplied, can contain up to 32 characters.
        - `partner_code`, when supplied, can contain up to 10 characters.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The current Partnership API does not provide idempotent-write semantics. After a timeout or connection failure, read the affected resource or list before deciding whether to retry.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
        - `NotUnique`
        - `ManyItems`
      operationId: createCampaign
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      - NotUnique
      - ManyItems
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                title:
                  description: campaign title. Leading and trailing whitespace is removed; the result must not be blank.
                  type: string
                  maxLength: 100
                  minLength: 1
                  pattern: "\\S"
                description:
                  description: campaign description
                  type: string
                  maxLength: 32
                reward_schema:
                  description: 'Campaign reward model: revenue_share or cpa. Defaults to revenue_share when omitted.'
                  type: string
                  enum:
                  - revenue_share
                  - cpa
                  default: revenue_share
                partner_code:
                  description: partner code
                  type: string
                  maxLength: 10
              required:
              - title
        required: true
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - campaign_code
                - title
                - link_count
                - archived
                - base_link
                - link_code
                - created
                - links
                - reward_schema
                properties:
                  campaign_code:
                    type: string
                    description: campaign code
                  title:
                    type: string
                    description: campaign title
                  link_count:
                    type: integer
                    example: 1
                    description: number of agent links in campaign
                  archived:
                    type: boolean
                    example: true
                    description: whether campaign archived or not
                  base_link:
                    type: string
                    description: campaign base agent link
                  link_code:
                    type: string
                    description: campaign default partner_code
                  created:
                    type: string
                    example: '2026-07-30T10:30:00Z'
                    description: campaign creation date
                    format: date-time
                  links:
                    type: array
                    items:
                      type: object
                      required:
                      - link
                      - platform
                      - os
                      - tags
                      - link_code
                      - is_blocked
                      - is_custom
                      properties:
                        link:
                          type: string
                          description: campaign selected agent full link
                        platform:
                          type: string
                          description: type of platform, e.g., mobile
                        os:
                          type: string
                          description: type of os, e.g., android, ios
                        tags:
                          type: array
                          items:
                            type: string
                          description: agent link tags
                        link_code:
                          type:
                          - string
                          - 'null'
                          description: Campaign link or partner code when returned by the service.
                        is_blocked:
                          type: boolean
                          example: true
                          description: is link/code blocked
                        is_custom:
                          type: boolean
                          example: true
                          description: is link/code are partner custom code
                    description: campaign links
                  reward_schema:
                    type: string
                    description: 'Reward model of the campaign: revenue_share or cpa.'
                    enum:
                    - revenue_share
                    - cpa
        '400':
          "$ref": "#/components/responses/CampaignCreateBadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/campaigns/{campaign_code}/links":
    post:
      tags:
      - Campaigns
      summary: "Create campaign tracking link"
      description: |
        Create an additional tracking link for an existing campaign. The response contains the generated URL, link code, platform, operating-system, and tag attributes used for campaign attribution.
        
        Required scopes:
        - write: `partnership.all`.
        
        Runtime restrictions:
        - `campaign_code` must identify a campaign belonging to the partner associated with the API key. Otherwise, the operation returns `NotFound`.
        
        Rules:
        - `platform`, when supplied, must be `mobile`; `os`, when supplied, must be `ios` or `android`.
        - You can provide up to five `tags`. Each tag must contain one to 16 ASCII letters or digits.
        - `partner_code`, when supplied, can contain up to 10 characters.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The current Partnership API does not provide idempotent-write semantics. After a timeout or connection failure, read the affected resource or list before deciding whether to retry.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
        - `NotUnique`
        - `ManyItems`
      operationId: createCampaignLink
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      - NotUnique
      - ManyItems
      parameters:
      - name: campaign_code
        required: true
        in: path
        description: "Stable campaign identifier returned by the campaign list and accepted by campaign-specific operations."
        schema:
          type: string
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                domain:
                  description: target domain in agent link, e.g., exness.com
                  type: string
                page:
                  description: target page in agent link, e.g., /tools/calculator/
                  type: string
                platform:
                  description: type of platform, e.g., mobile
                  type: string
                  enum:
                  - mobile
                os:
                  description: type of os, e.g., android, ios
                  type: string
                  enum:
                  - ios
                  - android
                tags:
                  description: each item must contain only letters of the latin alphabet and numbers, and be not longer than 16 symbols e.g., ['ru', 'banner']
                  type: array
                  maxItems: 5
                  items:
                    type: string
                    minLength: 1
                    maxLength: 16
                    pattern: '^[A-Za-z0-9]+$'
                partner_code:
                  description: partner_code
                  type: string
                  maxLength: 10
              required:
              - domain
        required: true
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - link
                - platform
                - os
                - tags
                - link_code
                - is_blocked
                - is_custom
                properties:
                  link:
                    type: string
                    description: campaign selected agent full link
                  platform:
                    type: string
                    description: type of platform, e.g., mobile
                  os:
                    type: string
                    description: type of os, e.g., android, ios
                  tags:
                    type: array
                    items:
                      type: string
                    description: agent link tags
                  link_code:
                    type:
                    - string
                    - 'null'
                    description: Campaign link or partner code when returned by the service.
                  is_blocked:
                    type: boolean
                    example: true
                    description: is link/code blocked
                  is_custom:
                    type: boolean
                    example: true
                    description: is link/code are partner custom code
        '400':
          "$ref": "#/components/responses/CampaignCreateBadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/affiliation":
    post:
      tags:
      - Partner
      summary: "Check client affiliation"
      description: |
        Check whether the client identified by email is affiliated with the partner. The response indicates the affiliation result and, when available, returns the client identifier and associated account numbers.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        - An additional limit of **100 requests per 60 seconds** applies to this operation. Both limits apply.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: checkPartnerAffiliation
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                email:
                  description: Client email address to check for partner affiliation.
                  format: email
                  type: string
              required:
              - email
        required: true
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - affiliation
                - accounts
                - client_uid
                properties:
                  affiliation:
                    type: boolean
                    example: true
                    description: Whether the client is affiliated with the partner.
                  accounts:
                    type: array
                    items:
                      type: string
                    description: Account numbers associated with the result.
                  client_uid:
                    type:
                    - string
                    - 'null'
                    description: First eight characters of the referred client identifier, or null when no client identifier is available.
                    examples:
                    - 
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/partner/codes":
    post:
      tags:
      - Partner
      summary: "Create custom partner code"
      description: |
        Create a unique custom partner code that can be included in a partner link used for client acquisition, optionally bound to a partner account. The response returns the created partner link with that custom partner code.
        
        Required scopes:
        - write: `partnership.all`.
        
        Runtime restrictions:
        - The partner must be permitted to create partner codes.
        
        Rules:
        - A partner can have up to 20 active custom partner codes.
        - `partner_code` must contain 3 to 10 lowercase Latin letters, digits, underscores, or hyphens. A numeric-only code and a code beginning with `c_` are not allowed.
        - The code must be unique and must not contain terms prohibited by the service, including explicit language or Exness-related terms.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The current Partnership API does not provide idempotent-write semantics. After a timeout or connection failure, read the affected resource or list before deciding whether to retry.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: createPartnerCode
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      requestBody:
        "$ref": "#/components/requestBodies/PartnerCodeCreateRequest"
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                "$ref": "#/components/schemas/PartnerCodeCreateResponse"
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/partner/default-link":
    get:
      tags:
      - Partner
      summary: "Get default partner link"
      description: |
        Return the partner’s default public link as both a complete URL and its domain, path, and code components. Use it when an integration needs the standard link without selecting a custom code.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Runtime restrictions:
        - To retrieve your default partner link, complete the identity verification required for your partner account in your country.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - For temporary errors, retry the request with backoff and fresh authentication headers. Honor `Retry-After` when returned. For authentication or access errors, correct the cause before retrying. See [Troubleshooting](/partnership/guides/troubleshooting) for code-specific actions.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: getDefaultPartnerLink
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - full_default_link
                - domain
                - code
                - path
                - url
                properties:
                  full_default_link:
                    type: string
                    description: Complete default tracking URL; url and full_default_link contain the same value.
                  domain:
                    type: string
                    description: Domain component of the partner link.
                  code:
                    type: string
                    description: Partner link code.
                  path:
                    type: string
                    description: Path component of the partner link.
                  url:
                    type: string
                    description: Complete default tracking URL; url and full_default_link contain the same value.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/partner/links":
    get:
      tags:
      - Partner
      summary: "Get partner links list"
      description: |
        List partner link codes and their reward schema, default, blocked, custom, and account-binding attributes. Use this list to select a valid link for campaigns or client acquisition.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - `exclude_ra=true` removes referral-agent links from the returned list.
        - Returned links are ordered with default links first, then custom links, then by link code.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listPartnerLinks
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: is_blocked
        required: false
        in: query
        description: "Return only blocked links when `true`, or only non-blocked links when `false`."
        schema:
          type: boolean
      - name: exclude_ra
        required: false
        in: query
        description: "When `true`, exclude referral-agent links from the returned list."
        schema:
          type: boolean
      - name: reward_schema
        required: false
        in: query
        description: "Return only links for the selected reward schema."
        schema:
          type: string
          enum:
          - revenue_share
          - cpa
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - total
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - reward_schema
                      - link_code
                      - is_default
                      - is_blocked
                      - is_custom
                      - partner_account
                      properties:
                        reward_schema:
                          type: string
                          description: reward schema
                        link_code:
                          type: string
                          description: Partner or referral-agent link code associated with the record.
                        is_default:
                          type: boolean
                          example: true
                          description: Whether this is the default partner link or group.
                        is_blocked:
                          type: boolean
                          example: true
                          description: Whether the link or partner is blocked.
                        is_custom:
                          type: boolean
                          example: true
                          description: Whether the link uses a custom partner code.
                        partner_account:
                          type:
                          - string
                          - 'null'
                          description: Partner account number.
                          examples:
                          - 
                    description: Rows returned for this page.
                  total:
                    type: integer
                    example: 1
                    description: Total number of links before referral-agent exclusion; it can exceed the number returned after exclude_ra is applied.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/partner-tier/partner-state":
    get:
      tags:
      - Partner
      summary: "Get partner tier status"
      description: |
        Return the partner’s current tier, client and volume values, grace-period information, and second-level availability. Use it to display the current tier state.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - For temporary errors, retry the request with backoff and fresh authentication headers. Honor `Retry-After` when returned. For authentication or access errors, correct the cause before retrying. See [Troubleshooting](/partnership/guides/troubleshooting) for code-specific actions.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: getPartnerTierState
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                "$ref": "#/components/schemas/PartnerTierState"
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/partner-tier/tier/{tier_id}/fix-per-lot-matrix":
    get:
      tags:
      - Partner
      summary: "Get tier fixed-per-lot matrices"
      description: |
        Return fixed-per-lot reward matrices for the requested tier. The `raw` and `zero` matrices apply to their respective client trading-account types: the matrix for the account on which a client trades is used to calculate the reward. Each matrix is grouped by instrument group and symbol, and includes first-level and, when available, second-level reward per lot.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: getPartnerTierFixPerLotMatrix
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: tier_id
        in: path
        required: true
        schema:
          type: integer
        description: "Partner-tier identifier returned in the partner tier state and used to select the corresponding fixed-per-lot matrix."
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                "$ref": "#/components/schemas/FixPerLotMatrix"
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/partner-tier/tier-conditions":
    get:
      tags:
      - Partner
      summary: "Get tier qualification requirements"
      description: |
        List partner tiers with the client, subpartner, and volume thresholds used for tier qualification. Compare these thresholds with the current partner tier state to assess qualification progress.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: getPartnerTierConditions
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                "$ref": "#/components/schemas/TierConditionsResponse"
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
      parameters:
      - name: page
        in: query
        required: false
        description: Page number, starting at 1.
        schema:
          type: integer
          default: 1
          minimum: 1
      - name: page_size
        in: query
        required: false
        description: Maximum number of tiers on a page.
        schema:
          type: integer
          default: 100
          minimum: 1
          maximum: 1000
  "/v1/partnership/lot-commission":
    get:
      tags:
      - Partner
      summary: "Get reward rates per lot"
      description: |
        Return the per-lot reward rates needed to calculate an expected reward for a selected client trading-account type and trading instrument. This operation accepts `account_type` and `symbol`; it does not accept a number of lots or return a final reward amount. `multipliers` contains the available reward-per-lot rates for the requested account type and instrument, keyed by lowercase tier name. To estimate the reward for your current tier, obtain `tier_name` from `GET /v1/partnership/partner-tier/partner-state` and convert it to lowercase (for example, `Bronze` to `bronze`). Look up that key in `multipliers` and multiply the returned rate by the number of lots. If the key is absent, the rate is unavailable in this response; do not treat it as zero.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Runtime restrictions:
        - Rates are retrieved using the partner's country.
        
        Rules:
        - For revenue-share (spread-share) account types, a calculated total is an estimate and can vary with spread.
        - For fixed-per-lot account types, `multipliers` contains fixed per-lot rates.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: getLotCommission
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - account_type
                - symbol
                - multipliers
                properties:
                  account_type:
                    type: string
                    description: Client trading account type used for the calculation.
                    example: Standard
                  symbol:
                    type: string
                    description: Trading instrument used for the calculation.
                    example: XAUUSDm
                  multipliers:
                    type: object
                    description: "Available reward-per-lot rates keyed by lowercase tier name, for example bronze for tier_name Bronze. Multiply the matching rate by the number of lots to estimate the reward. A missing key means that no rate is available in this response; it does not mean a zero rate."
                    additionalProperties:
                      type: number
                    example:
                      common: 1.25
                      bronze: 1.5
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
      parameters:
      - name: symbol
        required: true
        in: query
        description: Trading instrument for which to calculate commission per lot.
        schema:
          type: string
        example: XAUUSDm
      - name: account_type
        required: true
        in: query
        description: Client trading account type for which to calculate commission per lot.
        schema:
          type: string
        example: Standard
  "/v1/partnership/referral-agent-links":
    get:
      tags:
      - Referral Agents
      summary: "Get referral-agent links list"
      description: |
        List referral-agent links with their lifecycle status, attributed-client count, current reward-share percentage, shared-report configuration, and available reward totals. Use the returned link identifiers to read, rename, or archive a link.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listReferralAgentLinks
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                "$ref": "#/components/schemas/ReferralAgentLinkListResponse"
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
      parameters:
      - name: limit
        in: query
        required: false
        description: Maximum number of links to return.
        schema:
          type: integer
          default: 100
          minimum: 0
          maximum: 1000
      - name: offset
        in: query
        required: false
        description: Number of links to skip.
        schema:
          type: integer
          default: 0
          minimum: 0
    post:
      tags:
      - Referral Agents
      summary: "Add referral agent"
      description: |
        Set up a referral agent for the person identified by email by creating a dedicated master-partner-owned link and assigning a partner-visible alias. The referral agent must satisfy the service eligibility checks; the response returns the new link and the agent's current commercial configuration.
        
        Required scopes:
        - write: `partnership.all`.
        
        Runtime restrictions:
        - `email` must identify an existing registered user who has completed the required KYC.
        - The referral agent cannot be the same person as the partner creating the link.
        - `alias` must be unique within the partner's referral-agent links.
        
        Rules:
        - `alias` must not exceed 50 characters.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        - An additional limit of **5 requests per 60 seconds** applies to this operation. Both limits apply.
        
        Consistency and recovery notes:
        - The current Partnership API does not provide idempotent-write semantics. After a timeout or connection failure, read the affected resource or list before deciding whether to retry.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: createReferralAgentLink
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                alias:
                  description: Partner-visible alias for the referral agent. It must be unique within the partner's referral-agent links. Leading and trailing whitespace is removed; the result must
                    not be blank.
                  type: string
                  maxLength: 50
                  minLength: 1
                  pattern: "\\S"
                email:
                  description: Email of an existing registered user who will be set up as the referral agent.
                  type: string
                  format: email
              required:
              - alias
              - email
        required: true
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                "$ref": "#/components/schemas/ReferralAgentLinkDetails"
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/referral-agent-links/{agent_link_id}":
    get:
      tags:
      - Referral Agents
      summary: "Get referral-agent details"
      description: |
        Return one referral agent's configuration, including the dedicated link, agent account, master partner account, status, current reward-share percentage, and shared-report configuration.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: getReferralAgentLink
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: agent_link_id
        required: true
        in: path
        description: "Referral-agent link identifier returned when the referral agent is created or listed."
        schema:
          type: integer
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                "$ref": "#/components/schemas/ReferralAgentLinkDetails"
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
    patch:
      tags:
      - Referral Agents
      summary: "Rename referral-agent link"
      description: |
        Rename a referral-agent link. This operation changes only the alias and returns the link identifier with the saved alias; it does not change reward-share terms or shared-report configuration.
        
        Required scopes:
        - write: `partnership.all`.
        
        Runtime restrictions:
        - The referral-agent link must belong to the partner associated with the API key.
        - The link can be renamed when its status is `ACTIVE`, `ARCHIVED`, or `COMMISSION_RESTRICTED`.
        - The new alias must be unique within the partner's referral-agent links.
        
        Rules:
        - `alias` must contain 1 to 50 characters.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The current Partnership API does not provide idempotent-write semantics. After a timeout or connection failure, read the affected resource or list before deciding whether to retry.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: updateReferralAgentLink
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: agent_link_id
        required: true
        in: path
        description: "Referral-agent link identifier returned when the referral agent is created or listed."
        schema:
          type: integer
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                alias:
                  description: >-
                    New partner-visible alias for the referral agent. It must be unique within the partner's referral-agent links. Leading and trailing whitespace is removed; the result must not be
                    blank.
                  type: string
                  minLength: 1
                  maxLength: 50
                  pattern: "\\S"
              required:
              - alias
        required: true
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                "$ref": "#/components/schemas/ReferralAgentLinkUpdateResult"
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/referral-agent-links/{agent_link_id}/archive":
    post:
      tags:
      - Referral Agents
      summary: "Archive referral-agent link"
      description: |
        Archive an active referral-agent link. Archiving deactivates the associated rebate group. When an active reward-share agreement exists, it ends on the following day and is replaced with a zero-reward-share agreement.
        
        Required scopes:
        - write: `partnership.all`.
        
        Runtime restrictions:
        - The referral-agent link must belong to the partner associated with the API key.
        - Only a link with status `ACTIVE` can be archived.
        
        Rules:
        - Archiving deactivates the rebate group associated with the referral-agent link.
        - A current reward-share agreement, when present, ends on the following day; a subsequent agreement has zero reward share.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        - An additional limit of **60 requests per 60 seconds** applies to this operation. Both limits apply.
        
        Consistency and recovery notes:
        - The operation is not idempotent. After a timeout or connection failure, retrieve the link and confirm its status before retrying; a successfully archived link is no longer eligible for this operation.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: archiveReferralAgentLink
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: agent_link_id
        required: true
        in: path
        description: "Referral-agent link identifier returned when the referral agent is created or listed."
        schema:
          type: integer
      responses:
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
        '204':
          description: Referral-agent link archived successfully.
  "/v1/partnership/autorebates":
    get:
      tags:
      - Rebates
      summary: "Get rebate batches list"
      description: |
        List generated rebate batches by period and processing status. Each row summarizes client counts, reward amounts, rebate amounts, and the associated rebate group.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listRebates
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: date_from
        required: false
        in: query
        description: Filter by rebate period end date (period_end_date), on or after this date. Use YYYY-MM-DD.
        schema:
          type: string
          format: date
          example: '2026-10-01'
      - name: date_to
        required: false
        in: query
        description: Filter by rebate period end date (period_end_date), on or before this date. Use YYYY-MM-DD.
        schema:
          type: string
          format: date
          example: '2026-10-19'
      - name: group_id
        required: false
        in: query
        description: Filter by rebate group IDs. Send one ID or multiple IDs separated by commas.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: integer
          example: [1, 2]
      - name: status
        required: false
        in: query
        description: Filter by rebate batch status. Send one status or multiple statuses separated by commas.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
          example: [PROCESSING, PROCESSED]
      - name: rebate_period
        required: false
        in: query
        description: Filter by rebate period (DAILY, WEEKLY or MONTHLY). Send one value or multiple values separated by commas.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
          example: [DAILY, WEEKLY]
      - name: ordering
        required: false
        in: query
        description: >-
          Sort by one field. Prefix the field with - for descending order. Supported field names: period_end_date, date, clients_count, clients_approved_count, reward_usd, topay_rebate_usd,
          status, group_name
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - clients_count
                      - clients_approved_count
                      - clients_rejected_count
                      - reward_usd
                      - topay_rebate_usd
                      - status
                      - rejected_rebate_usd
                      - error_rebate_usd
                      - processed_rebate_usd
                      - group_id
                      - group_name
                      - clients_pending_count
                      - pending_reward_usd
                      - clients_accounts_count
                      - period_start_date
                      - period_end_date
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: rebate id
                        clients_count:
                          type: integer
                          example: 1
                          description: Number of clients included in the rebate batch.
                        clients_approved_count:
                          type: integer
                          example: 1
                          description: Number of approved client payments in the rebate batch.
                        clients_rejected_count:
                          type: integer
                          example: 1
                          description: Number of rejected client payments in the rebate batch.
                        reward_usd:
                          type: number
                          example: 123.45
                          description: reward amount in usd
                        topay_rebate_usd:
                          type: number
                          example: 123.45
                          description: to pay rebate usd
                        status:
                          type: string
                          description: >-
                            Rebate batch status. PENDING: awaiting approval; APPROVED: approved for processing; PROCESSING: a non-final
                            processing state; ERROR: one or more rebate rows encountered a processing error; PROCESSED_PARTIAL: both processed
                            amounts and amounts with errors are present; PROCESSED: processing is complete with no remaining pending,
                            approved, processing, or error amounts; REJECTED: the batch was rejected. These values do not define a required
                            transition sequence. Do not wait for PROCESSING before checking individual rows and payments. ERROR does not
                            imply that the processed amount is zero. PROCESSED does not by itself mean every row was paid: check rejected
                            amounts and individual row statuses. Completion is determined from amounts, not solely from row counts. ERROR
                            is not necessarily permanent; read again to reconcile later processing results. This status is a string without
                            a closed enum. Preserve unrecognized values and do not interpret them as a successful or final outcome.
                        rejected_rebate_usd:
                          type: number
                          example: 123.45
                          description: rejected rebate usd
                        error_rebate_usd:
                          type: number
                          example: 123.45
                          description: error rebate usd
                        processed_rebate_usd:
                          type: number
                          example: 123.45
                          description: processed rebate usd
                        group_id:
                          type:
                          - integer
                          - 'null'
                          example: 1
                          description: rebate's group id
                          examples:
                          - 1
                          - 
                        group_name:
                          type:
                          - string
                          - 'null'
                          description: rebate's group name
                          examples:
                          - 
                        clients_pending_count:
                          type: integer
                          example: 1
                          description: total number of pending rebates
                        pending_reward_usd:
                          type: number
                          example: 123.45
                          description: pending reward to pay in usd
                        clients_accounts_count:
                          type: integer
                          example: 1
                          description: Number of client trading accounts included in the rebate batch.
                        period_start_date:
                          type: [string, 'null']
                          format: date
                          example: '2026-07-01'
                          description: Start date of the rebate period, in YYYY-MM-DD format.
                        period_end_date:
                          type: [string, 'null']
                          format: date
                          example: '2026-07-31'
                          description: End date of the rebate period, in YYYY-MM-DD format.
                        rebate_period:
                          type: string
                          description: Rebate period type for this batch.
                      examples:
                      - id: 1
                        clients_count: 1
                        clients_accounts_count: 1
                        clients_approved_count: 0
                        clients_rejected_count: 0
                        reward_usd: 10
                        topay_rebate_usd: 2
                        status: PENDING
                        rejected_rebate_usd: 0
                        error_rebate_usd: 0
                        processed_rebate_usd: 0
                        group_id: 1
                        group_name: Example group
                        clients_pending_count: 1
                        pending_reward_usd: 10
                        period_start_date: '2026-07-01'
                        period_end_date: '2026-07-31'
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - clients_pending_count
                    - topay_rebate_usd
                    - pending_rebate_usd
                    - pending_reward_usd
                    - reward_usd
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: total number of rebates
                      clients_pending_count:
                        type: [integer, 'null']
                        example: 1
                        description: total number of pending rebates
                      topay_rebate_usd:
                        type: number
                        example: 123.45
                        description: total rebate to pay in usd
                      pending_rebate_usd:
                        type: number
                        example: 123.45
                        description: pending rebate to pay in usd
                      pending_reward_usd:
                        type: number
                        example: 123.45
                        description: pending reward to pay in usd
                      reward_usd:
                        type: number
                        example: 123.45
                        description: total reward in usd
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/autorebates/clients":
    get:
      tags:
      - Rebates
      summary: "Get rebate client accounts list"
      description: |
        List client trading accounts available for rebate settings, including their assigned group, rebate percentage, accumulated reward, paid rebate, and destination account. Use filters to locate clients before inspecting a group or reviewing their rebate configuration.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listRebateClients
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: client_account_type
        required: false
        in: query
        description: Return only rows for the specified client trading account types.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_account
        required: false
        in: query
        description: Return only rows for the specified partner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_code
        required: false
        in: query
        description: Return only rows attributed through the specified partner link codes.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: group_id
        required: false
        in: query
        description: Return only rows belonging to the specified rebate groups.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: integer
      - name: country
        required: false
        in: query
        description: Return only rows associated with the specified client countries.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_account
        required: false
        in: query
        description: Return only rows for the specified client trading account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_uid
        required: false
        in: query
        description: Return only rows for the specified referred-client identifiers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: date_from
        required: false
        in: query
        description: Client registration date from, in YYYY-MM-DD format.
        schema:
          type: string
          format: date
      - name: date_to
        required: false
        in: query
        description: Client registration date to, in YYYY-MM-DD format.
        schema:
          type: string
          format: date
      - name: ordering
        required: false
        in: query
        description: >-
          Sort by one field. Prefix the field with - for descending order. Supported field names: partner_uid, group_title, group_type, clients_count, created, is_default, group_name, client_account_type,
          destination_client_account, partner_account, partner_code, client_account, client_uid, reg_date, rebate_percent, volume_lots, volume_usd, reward_usd, processed_rebate_usd, country,
          rebate_size
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - client_uid
                      - partner_account
                      - client_account
                      - group_id
                      - volume_lots
                      - volume_usd
                      - reward
                      - reward_usd
                      - processed_rebate
                      - processed_rebate_usd
                      - rebate_percent
                      - rebate_group_percent
                      - group_title
                      - client_account_type
                      - country
                      - partner_currency
                      - partner_code
                      - reg_date
                      - destination_client_account
                      - rebate_size
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: id client
                        client_uid:
                          type: [string, 'null']
                          description: Referred client identifier.
                        partner_account:
                          type: string
                          description: partner account number
                        client_account:
                          type: string
                          description: client account number
                        group_id:
                          type:
                          - integer
                          - 'null'
                          example: 1
                          description: rebates group id
                          examples:
                          - 1
                          - 
                        volume_lots:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: volume traded by client in lots
                          examples:
                          - 123.45
                          - 
                        volume_usd:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: volume usd
                          examples:
                          - 123.45
                          - 
                        reward:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: reward in partner account currency
                          examples:
                          - 123.45
                          - 
                        reward_usd:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: reward in usd
                          examples:
                          - 123.45
                          - 
                        processed_rebate:
                          type: number
                          example: 123.45
                          description: rebate paid amount in partner account currency
                        processed_rebate_usd:
                          type: number
                          example: 123.45
                          description: rebate paid in usd
                        rebate_percent:
                          type: number
                          example: 123.45
                          description: rebate percentage
                        rebate_group_percent:
                          type:
                          - integer
                          - 'null'
                          example: 1
                          description: group percentage
                          examples:
                          - 1
                          - 
                        group_title:
                          type:
                          - string
                          - 'null'
                          description: Group name
                          examples:
                          - 
                        client_account_type:
                          type: string
                          description: client account type
                        country:
                          type: string
                          description: ISO2 Country code
                        partner_currency:
                          type: string
                          description: ISO 4217 partner account currecny code. Example:"USD"
                        partner_code:
                          type:
                          - string
                          - 'null'
                          description: partner code
                          examples:
                          - 
                        reg_date:
                          type: string
                          description: 'format: "YYYY-MM-DD"'
                          format: date
                        destination_client_account:
                          type:
                          - string
                          - 'null'
                          description: destination client account number
                          examples:
                          - 
                        rebate_size:
                          type:
                          - object
                          - 'null'
                          required:
                          - min
                          - max
                          properties:
                            min:
                              type: number
                              example: 123.45
                              description: Minimum allowed value.
                            max:
                              type: number
                              example: 123.45
                              description: Maximum allowed value.
                          description: Allowed rebate percentage range for this client or group.
                          examples:
                          - 
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - group_title
                    - assign_clients_count
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: number of clients in the group
                      group_title:
                        type: [string, 'null']
                        description: group title
                      assign_clients_count:
                        type: integer
                        example: 1
                        description: Clients with assigned rebates
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
    patch:
      tags:
        - Rebates
      summary: Set rebate percentage for client accounts
      description: >
        Apply the same rebate percentage to multiple client trading accounts. This removes each account from its
        rebate group. Check the updated rebate settings and group membership afterward.


        Required scopes:

        - write: `partnership.all`.


        Rate limits:

        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all
        of the partner's API keys and all Partnership API operations.


        Consistency and recovery notes:

        - This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule,
        client settings, or rebate rows before deciding whether to send the write again.


        Possible errors:

        - `Throttled`

        - `ServiceTransportError`

        - `Error`

        - `AuthenticationFailed`

        - `PermissionDenied`

        - `ValidationError`

      operationId: updateRebateClients
      x-public-error-codes:
        - Throttled
        - ServiceTransportError
        - Error
        - AuthenticationFailed
        - PermissionDenied
        - ValidationError
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required:
                - client_account
                - rebate_percent
              properties:
                client_account:
                  type: array
                  items:
                    type: integer
                  description: Client trading account numbers.
                rebate_percent:
                  description: Rebate percentage applied to every listed account.
                  type: number
                  minimum: 0
                  maximum: 100
                  multipleOf: 0.1
      responses:
        '200':
          description: Client settings updated.
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/AuthorizationFailed'
        '403':
          $ref: '#/components/responses/Forbidden'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalServerError'
        '502':
          $ref: '#/components/responses/BadGateway'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'
  "/v1/partnership/autorebates/clients/{client_account}":
    patch:
      tags:
        - Rebates
      summary: Update rebate settings for a client account
      description: >
        Change the rebate percentage or the account that receives rebates for a single client trading account. If you
        change `rebate_percent`, also send the current `destination_client_account` (or null if no separate payout
        account is set). Omitting it clears the saved destination. A null `rebate_percent` leaves the percentage
        unchanged. A destination account must belong to the same client and be linked to your partnership.


        Required scopes:

        - write: `partnership.all`.


        Rate limits:

        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all
        of the partner's API keys and all Partnership API operations.


        Consistency and recovery notes:

        - This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule,
        client settings, or rebate rows before deciding whether to send the write again.


        Possible errors:

        - `Throttled`

        - `ServiceTransportError`

        - `Error`

        - `AuthenticationFailed`

        - `PermissionDenied`

        - `ValidationError`

        - `NotFound`
      operationId: updateRebateClient
      x-public-error-codes:
        - Throttled
        - ServiceTransportError
        - Error
        - AuthenticationFailed
        - PermissionDenied
        - ValidationError
        - NotFound
      parameters:
        - name: client_account
          in: path
          required: true
          description: Client trading account number returned by the rebate client accounts list.
          schema:
            type: integer
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              minProperties: 1
              properties:
                rebate_percent:
                  description: Rebate percentage for this client account.
                  type:
                    - number
                    - 'null'
                  minimum: 0
                  maximum: 100
                  multipleOf: 0.1
                destination_client_account:
                  type:
                    - integer
                    - 'null'
                  description: Trading account that receives the rebate, or null to clear the setting.
      responses:
        '200':
          description: Client settings updated.
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/AuthorizationFailed'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalServerError'
        '502':
          $ref: '#/components/responses/BadGateway'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'
  "/v1/partnership/autorebates/groups":
    get:
      tags:
      - Rebates
      summary: "Get rebate groups list"
      description: |
        List rebate groups and their current percentage, period, linked code, client count, and active/default attributes. Use the group identifier to read its clients and rules.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listRebateGroups
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: group_type
        required: false
        in: query
        description: 'Return only rebate groups of the specified types: `MANUAL` or `AUTO`.'
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: group_id
        required: false
        in: query
        description: Return only rows belonging to the specified rebate groups.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: integer
      - name: rebate_period
        required: false
        in: query
        description: 'Return only rebate groups using the specified calculation periods: `DAILY`, `WEEKLY`, or `MONTHLY`.'
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: link_code
        required: false
        in: query
        description: Return only rows attributed through the specified partner or referral-agent link codes.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: ordering
        required: false
        in: query
        description: 'Sort by one field. Prefix the field with - for descending order. Supported field names: group_title, clients_count, created, rebate_percent, group_type, rebate_period,
          link_code'
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - partner_uid
                      - group_title
                      - group_type
                      - clients_count
                      - rebate_percent
                      - created
                      - is_default
                      - rebate_size
                      - rebate_period
                      - rebate_period_value
                      - rebate_period_start
                      - rebate_period_end
                      - link_code
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: group id
                        partner_uid:
                          type: string
                          description: Stable partner identifier.
                        group_title:
                          type: string
                          description: group title
                        group_type:
                          type: string
                          description: group type
                        clients_count:
                          type:
                          - integer
                          - 'null'
                          example: 1
                          description: number of clients in group
                          examples:
                          - 1
                          - 
                        rebate_percent:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: group rebate percentage
                          examples:
                          - 123.45
                          - 
                        created:
                          type: string
                          example: '2026-07-30T10:30:00Z'
                          format: date-time
                          description: Date and time when the record was created.
                        is_default:
                          type: boolean
                          example: true
                          description: is default group
                        rebate_size:
                          type: object
                          required:
                          - min
                          - max
                          properties:
                            min:
                              type: number
                              example: 123.45
                              description: Minimum allowed value.
                            max:
                              type: number
                              example: 123.45
                              description: Maximum allowed value.
                          description: Allowed rebate percentage range for this client or group.
                        rebate_period:
                          type: string
                          description: rebate period type
                        rebate_period_value:
                          type:
                          - integer
                          - 'null'
                          example: 1
                          description: start day for period
                          examples:
                          - 1
                          - 
                        rebate_period_start:
                          type:
                          - string
                          - 'null'
                          description: current rebate payment period start date
                          examples:
                          - 
                        rebate_period_end:
                          type:
                          - string
                          - 'null'
                          description: current rebate payment period end date
                          examples:
                          - 
                        link_code:
                          type:
                          - string
                          - 'null'
                          description: link code related to group
                          examples:
                          - 
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - clients
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: Total number of matching records.
                      clients:
                        type: integer
                        example: 1
                        description: Number of clients associated with the record.
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
    post:
      tags:
        - Rebates
      summary: Create rebate group
      description: >
        Create a group to manage rebates for client trading accounts. A new group uses `MANUAL` and 0% by default.
        The group name must be unique among your rebate groups. The response returns the group ID and its settings.


        Required scopes:

        - write: `partnership.all`.


        Rate limits:

        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all
        of the partner's API keys and all Partnership API operations.


        Consistency and recovery notes:

        - This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule,
        client settings, or rebate rows before deciding whether to send the write again.


        Possible errors:

        - `Throttled`

        - `ServiceTransportError`

        - `Error`

        - `AuthenticationFailed`

        - `PermissionDenied`

        - `ValidationError`

      operationId: createRebateGroup
      x-public-error-codes:
        - Throttled
        - ServiceTransportError
        - Error
        - AuthenticationFailed
        - PermissionDenied
        - ValidationError
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required:
                - group_title
              properties:
                group_title:
                  type: string
                  minLength: 1
                  maxLength: 256
                  description: Name of the group. It cannot be blank.
                rebate_percent:
                  description: Rebate percentage for the group. Defaults to 0 when omitted.
                  type: number
                  minimum: 0
                  maximum: 100
                  multipleOf: 0.1
                group_type:
                  type: string
                  enum:
                    - MANUAL
                    - AUTO
                  description: Group type. Defaults to MANUAL when omitted.
                is_default:
                  type: boolean
                  description: Whether this is the default group. Setting true replaces the previous default group. Defaults to false when omitted.
      responses:
        '200':
          description: Group created.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/RebateGroup'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/AuthorizationFailed'
        '403':
          $ref: '#/components/responses/Forbidden'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalServerError'
        '502':
          $ref: '#/components/responses/BadGateway'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'
  "/v1/partnership/autorebates/groups/{group_id}":
    get:
      tags:
      - Rebates
      summary: "Get rebate group details"
      description: |
        Return one rebate group and its current configuration. The response includes the group type, rebate percentage or allowed range, schedule, linked code, and client count.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: getRebateGroup
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: group_id
        required: true
        in: path
        description: "Rebate group identifier returned by the rebate group list."
        schema:
          type: integer
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - id
                - partner_uid
                - group_title
                - group_type
                - clients_count
                - rebate_percent
                - created
                - is_default
                - rebate_size
                - rebate_period
                - rebate_period_value
                - rebate_period_start
                - rebate_period_end
                - link_code
                properties:
                  id:
                    type: integer
                    example: 1
                    description: group id
                  partner_uid:
                    type: string
                    description: Stable partner identifier.
                  group_title:
                    type: string
                    description: group title
                  group_type:
                    type: string
                    description: group type
                  clients_count:
                    type:
                    - integer
                    - 'null'
                    example: 1
                    description: number of clients in group
                    examples:
                    - 1
                    - 
                  rebate_percent:
                    type:
                    - number
                    - 'null'
                    example: 123.45
                    description: group rebate percentage
                    examples:
                    - 123.45
                    - 
                  created:
                    type: string
                    example: '2026-07-30T10:30:00Z'
                    format: date-time
                    description: Date and time when the record was created.
                  is_default:
                    type: boolean
                    example: true
                    description: is default group
                  rebate_size:
                    type: object
                    required:
                    - min
                    - max
                    properties:
                      min:
                        type: number
                        example: 123.45
                        description: Minimum allowed value.
                      max:
                        type: number
                        example: 123.45
                        description: Maximum allowed value.
                    description: Allowed rebate percentage range for this client or group.
                  rebate_period:
                    type: string
                    description: rebate period type
                  rebate_period_value:
                    type:
                    - integer
                    - 'null'
                    example: 1
                    description: start day for period
                    examples:
                    - 1
                    - 
                  rebate_period_start:
                    type:
                    - string
                    - 'null'
                    description: current rebate payment period start date
                    examples:
                    - 
                  rebate_period_end:
                    type:
                    - string
                    - 'null'
                    description: current rebate payment period end date
                    examples:
                    - 
                  link_code:
                    type:
                    - string
                    - 'null'
                    description: link code related to group
                    examples:
                    - 
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
    patch:
      tags:
        - Rebates
      summary: Update rebate group
      description: >
        Update a group's name, rebate percentage, rebate period, default status, or partner link. Always include the
        intended `rebate_percent`, even when changing another setting. For `WEEKLY` or `MONTHLY`, send
        `rebate_period_value` with `rebate_period`: 1–7 for a weekday or 1–31 for a day of the month. A partner link
        code must belong to you and cannot be used by another group. Setting a positive percentage, making the group
        default, or changing its period switches it to `MANUAL`. Some changes need separate approval; check `need_approve` in
        the response. You cannot switch a group to `AUTO` or change an archived group with this operation.


        Required scopes:

        - write: `partnership.all`.


        Rate limits:

        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all
        of the partner's API keys and all Partnership API operations.


        Consistency and recovery notes:

        - This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule,
        client settings, or rebate rows before deciding whether to send the write again.


        Possible errors:

        - `Throttled`

        - `ServiceTransportError`

        - `Error`

        - `AuthenticationFailed`

        - `PermissionDenied`

        - `ValidationError`

        - `NotFound`
      operationId: updateRebateGroup
      x-public-error-codes:
        - Throttled
        - ServiceTransportError
        - Error
        - AuthenticationFailed
        - PermissionDenied
        - ValidationError
        - NotFound
      parameters:
        - name: group_id
          in: path
          required: true
          description: Rebate group identifier returned by the rebate group list.
          schema:
            type: integer
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required:
                - rebate_percent
              properties:
                group_title:
                  type: string
                  minLength: 1
                  maxLength: 256
                  description: New group name.
                rebate_percent:
                  description: New group rebate percentage.
                  type: number
                  minimum: 0
                  maximum: 100
                  multipleOf: 0.1
                group_type:
                  type: string
                  enum:
                    - MANUAL
                  description: You can switch a group to MANUAL. Switching to AUTO is not available through this operation.
                is_default:
                  type: boolean
                  description: Whether this is the default rebate group. Setting true replaces the previous default group.
                rebate_period:
                  type: string
                  enum:
                    - DAILY
                    - WEEKLY
                    - MONTHLY
                  description: Frequency of the rebate period.
                rebate_period_value:
                  type:
                    - integer
                    - 'null'
                  description: 'Period day: 1–7 for WEEKLY, 1–31 for MONTHLY; null for DAILY.'
                link_code:
                  type:
                    - string
                    - 'null'
                  minLength: 3
                  maxLength: 12
                  description: Partner link code for this group, or null to clear it.
      responses:
        '200':
          description: Updated group and approval requirement.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/RebateGroupUpdate'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/AuthorizationFailed'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalServerError'
        '502':
          $ref: '#/components/responses/BadGateway'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'
    delete:
      tags:
        - Rebates
      summary: Delete rebate group
      description: >
        Deactivate an empty rebate group. This operation does not remove its client accounts: remove them from the
        group first. If any accounts remain, the request returns HTTP 400 and the group stays active. When deletion
        succeeds, the group's rules are also deactivated.


        Required scopes:

        - write: `partnership.all`.


        Rate limits:

        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all
        of the partner's API keys and all Partnership API operations.


        Consistency and recovery notes:

        - This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule,
        client settings, or rebate rows before deciding whether to send the write again.


        Possible errors:

        - `Throttled`

        - `ServiceTransportError`

        - `Error`

        - `AuthenticationFailed`

        - `PermissionDenied`

        - `ValidationError`

        - `NotFound`
      operationId: deleteRebateGroup
      x-public-error-codes:
        - Throttled
        - ServiceTransportError
        - Error
        - AuthenticationFailed
        - PermissionDenied
        - ValidationError
        - NotFound
      parameters:
        - name: group_id
          in: path
          required: true
          description: Rebate group identifier returned by the rebate group list.
          schema:
            type: integer
      responses:
        '200':
          description: Group deleted.
          content:
            application/json:
              schema:
                type: object
                required:
                  - status
                properties:
                  status:
                    type: string
                    const: OK
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/AuthorizationFailed'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalServerError'
        '502':
          $ref: '#/components/responses/BadGateway'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'
  "/v1/partnership/autorebates/groups/{group_id}/clients":
    get:
      tags:
      - Rebates
      summary: "Get rebate group client accounts list"
      description: |
        List the client trading accounts assigned to a rebate group. Rows include the effective rebate percentage, reward and processed-rebate amounts, destination account, and account attributes.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: listRebateGroupClients
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: group_id
        required: true
        in: path
        description: Return only rows belonging to the specified rebate groups.
        schema:
          type: integer
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: client_account_type
        required: false
        in: query
        description: Return only rows for the specified client trading account types.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_account
        required: false
        in: query
        description: Return only rows for the specified partner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: group_id
        required: false
        in: query
        description: Filter by `group_id`.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: integer
      - name: client_account
        required: false
        in: query
        description: Return only rows for the specified client trading account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: destination_client_account
        required: false
        in: query
        description: Return only rows for the specified rebate destination account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_uid
        required: false
        in: query
        description: Return only rows for the specified referred-client identifiers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: date_from
        required: false
        in: query
        description: Client registration date from, in YYYY-MM-DD format.
        schema:
          type: string
          format: date
      - name: date_to
        required: false
        in: query
        description: Client registration date to, in YYYY-MM-DD format.
        schema:
          type: string
          format: date
      - name: ordering
        required: false
        in: query
        description: >-
          Sort by one field. Prefix the field with - for descending order. Supported field names: partner_uid, group_title, group_type, clients_count, created, is_default, group_name, client_account_type,
          destination_client_account, partner_account, partner_code, client_account, client_uid, reg_date, rebate_percent, volume_lots, volume_usd, reward_usd, processed_rebate_usd, country,
          rebate_size
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - client_uid
                      - partner_account
                      - client_account
                      - group_id
                      - volume_lots
                      - volume_usd
                      - reward
                      - reward_usd
                      - processed_rebate
                      - processed_rebate_usd
                      - rebate_percent
                      - rebate_group_percent
                      - group_title
                      - client_account_type
                      - country
                      - partner_currency
                      - partner_code
                      - reg_date
                      - destination_client_account
                      - rebate_size
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: id client
                        client_uid:
                          type: [string, 'null']
                          description: Referred client identifier.
                        partner_account:
                          type: string
                          description: partner account number
                        client_account:
                          type: string
                          description: client account number
                        group_id:
                          type:
                          - integer
                          - 'null'
                          example: 1
                          description: rebates group id
                          examples:
                          - 1
                          - 
                        volume_lots:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: volume traded by client in lots
                          examples:
                          - 123.45
                          - 
                        volume_usd:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: volume usd
                          examples:
                          - 123.45
                          - 
                        reward:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: reward in partner account currency
                          examples:
                          - 123.45
                          - 
                        reward_usd:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: reward in usd
                          examples:
                          - 123.45
                          - 
                        processed_rebate:
                          type: number
                          example: 123.45
                          description: rebate paid amount in partner account currency
                        processed_rebate_usd:
                          type: number
                          example: 123.45
                          description: rebate paid in usd
                        rebate_percent:
                          type: number
                          example: 123.45
                          description: rebate percentage
                        rebate_group_percent:
                          type:
                          - integer
                          - 'null'
                          example: 1
                          description: group percentage
                          examples:
                          - 1
                          - 
                        group_title:
                          type:
                          - string
                          - 'null'
                          description: Group name
                          examples:
                          - 
                        client_account_type:
                          type: string
                          description: client account type
                        country:
                          type: string
                          description: ISO2 Country code
                        partner_currency:
                          type: string
                          description: ISO 4217 partner account currecny code. Example:"USD"
                        partner_code:
                          type:
                          - string
                          - 'null'
                          description: partner code
                          examples:
                          - 
                        reg_date:
                          type: string
                          description: 'format: "YYYY-MM-DD"'
                          format: date
                        destination_client_account:
                          type:
                          - string
                          - 'null'
                          description: destination client account number
                          examples:
                          - 
                        rebate_size:
                          type:
                          - object
                          - 'null'
                          required:
                          - min
                          - max
                          properties:
                            min:
                              type: number
                              example: 123.45
                              description: Minimum allowed value.
                            max:
                              type: number
                              example: 123.45
                              description: Maximum allowed value.
                          description: Allowed rebate percentage range for this client or group.
                          examples:
                          - 
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - group_title
                    - assign_clients_count
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: number of clients in the group
                      group_title:
                        type: [string, 'null']
                        description: group title
                      assign_clients_count:
                        type: integer
                        example: 1
                        description: Clients with assigned rebates
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
    post:
      tags:
        - Rebates
      summary: Add clients to rebate group
      description: >
        Add client trading accounts linked to your partnership to a rebate group. While an account belongs to the
        group, the group's rules determine its rebate percentage instead of its individual setting. The individual
        percentage resets to 0. Adding accounts to an `AUTO` group can switch it to `MANUAL`.


        Required scopes:

        - write: `partnership.all`.


        Rate limits:

        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all
        of the partner's API keys and all Partnership API operations.


        Consistency and recovery notes:

        - This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule,
        client settings, or rebate rows before deciding whether to send the write again.


        Possible errors:

        - `Throttled`

        - `ServiceTransportError`

        - `Error`

        - `AuthenticationFailed`

        - `PermissionDenied`

        - `ValidationError`

        - `NotFound`
      operationId: addRebateGroupClients
      x-public-error-codes:
        - Throttled
        - ServiceTransportError
        - Error
        - AuthenticationFailed
        - PermissionDenied
        - ValidationError
        - NotFound
      parameters:
        - name: group_id
          in: path
          required: true
          description: Rebate group identifier returned by the rebate group list.
          schema:
            type: integer
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required:
                - client_account
              properties:
                client_account:
                  type: array
                  items:
                    type: integer
                  description: Client trading account numbers.
      responses:
        '200':
          description: Client accounts added to the group.
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/AuthorizationFailed'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalServerError'
        '502':
          $ref: '#/components/responses/BadGateway'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'
    delete:
      tags:
        - Rebates
      summary: Remove clients from rebate group
      description: >
        Remove client trading accounts from a rebate group. Every existing account in the request must belong to
        this group. If one belongs to another group or no group, the request returns HTTP 400 and no accounts are
        removed. Each removed account's individual rebate percentage resets to 0.


        Required scopes:

        - write: `partnership.all`.


        Rate limits:

        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all
        of the partner's API keys and all Partnership API operations.


        Consistency and recovery notes:

        - This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule,
        client settings, or rebate rows before deciding whether to send the write again.


        Possible errors:

        - `Throttled`

        - `ServiceTransportError`

        - `Error`

        - `AuthenticationFailed`

        - `PermissionDenied`

        - `ValidationError`

        - `NotFound`
      operationId: removeRebateGroupClients
      x-public-error-codes:
        - Throttled
        - ServiceTransportError
        - Error
        - AuthenticationFailed
        - PermissionDenied
        - ValidationError
        - NotFound
      parameters:
        - name: group_id
          in: path
          required: true
          description: Rebate group identifier returned by the rebate group list.
          schema:
            type: integer
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required:
                - client_account
              properties:
                client_account:
                  type: array
                  items:
                    type: integer
                  description: Client trading account numbers.
      responses:
        '200':
          description: Client accounts removed from the group.
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/AuthorizationFailed'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalServerError'
        '502':
          $ref: '#/components/responses/BadGateway'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'
  "/v1/partnership/autorebates/groups/{group_id}/rules":
    get:
      tags:
      - Rebates
      summary: "Get rebate group rules"
      description: |
        List the rules configured for a rebate group. Each rule describes its account types, reward-volume boundaries, rebate size, and evaluation priority.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Non-default active rules are evaluated in ascending `priority` order. The first rule whose account-type and reward-volume conditions match is applied.
        - If no non-default rule matches, the default rule is applied.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: listRebateGroupRules
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: group_id
        required: true
        in: path
        description: "Rebate group identifier returned by the rebate group list."
        schema:
          type: integer
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - totals
                - data
                properties:
                  totals:
                    type: object
                    required:
                    - count
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: Number of rules
                    description: Aggregate values for the complete filtered result.
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - group_id
                      - name
                      - is_default
                      - is_active
                      - priority
                      - rebate_size
                      - account_types
                      - min_reward_tv_usd
                      - max_reward_tv_usd
                      - min_reward_tv_lots
                      - max_reward_tv_lots
                      - created
                      - updated
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: rule id
                        group_id:
                          type: integer
                          example: 1
                          description: group id
                        name:
                          type: string
                          description: rule name
                        is_default:
                          type: boolean
                          example: true
                          description: Whether this is the fallback rule applied when no non-default rule matches.
                        is_active:
                          type: boolean
                          example: true
                          description: is active rule
                        priority:
                          type:
                          - integer
                          - 'null'
                          example: 1
                          description: Evaluation order for a non-default rule. Lower values are evaluated first.
                          examples:
                          - 1
                          - 
                        rebate_size:
                          type: number
                          example: 123.45
                          description: rebate size
                        account_types:
                          type: [array, 'null']
                          items:
                            type: string
                          description: account types
                        min_reward_tv_usd:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: min reward tv usd
                          examples:
                          - 123.45
                          - 
                        max_reward_tv_usd:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: max reward tv usd
                          examples:
                          - 123.45
                          - 
                        min_reward_tv_lots:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: min reward tv lots
                          examples:
                          - 123.45
                          - 
                        max_reward_tv_lots:
                          type:
                          - number
                          - 'null'
                          example: 123.45
                          description: max reward tv lots
                          examples:
                          - 123.45
                          - 
                        created:
                          type: string
                          example: '2026-07-30T10:30:00Z'
                          format: date-time
                          description: Date and time when the record was created.
                        updated:
                          type: string
                          example: '2026-07-30T10:30:00Z'
                          format: date-time
                          description: Date and time when the record was last updated.
                    description: Rows returned for this page.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
    post:
      tags:
        - Rebates
      summary: Create rebate group rule
      description: >
        Add a rule that determines which rebate percentage applies to eligible client accounts. The new rule is
        active immediately at 0%, has no matching conditions, and comes after existing active rules. It can apply to
        accounts not matched by an earlier rule. Use the returned rule ID to set the intended percentage and
        qualifying account types or reward volumes with the update operation. If the group's active-rule limit has
        been reached, creation returns HTTP 400. Adding a rule to an `AUTO` group can switch it to `MANUAL`.


        Required scopes:

        - write: `partnership.all`.


        Rate limits:

        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all
        of the partner's API keys and all Partnership API operations.


        Consistency and recovery notes:

        - This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule,
        client settings, or rebate rows before deciding whether to send the write again.


        Possible errors:

        - `Throttled`

        - `ServiceTransportError`

        - `Error`

        - `AuthenticationFailed`

        - `PermissionDenied`

        - `ValidationError`

        - `NotFound`
      operationId: createRebateGroupRule
      x-public-error-codes:
        - Throttled
        - ServiceTransportError
        - Error
        - AuthenticationFailed
        - PermissionDenied
        - ValidationError
        - NotFound
      parameters:
        - name: group_id
          in: path
          required: true
          description: Rebate group identifier returned by the rebate group list.
          schema:
            type: integer
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required:
                - name
              properties:
                name:
                  type: string
                  minLength: 1
                  maxLength: 100
                  description: Name of the rebate rule.
      responses:
        '200':
          description: Rule created.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/RebateRule'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/AuthorizationFailed'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalServerError'
        '502':
          $ref: '#/components/responses/BadGateway'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'
  "/v1/partnership/autorebates/groups/rules/{rule_id}":
    patch:
      tags:
        - Rebates
      summary: Update rebate group rule
      description: >
        Change a rule's name, rebate percentage, eligible account types, reward-volume conditions, or priority.
        Non-default rules run in ascending priority order; moving one rule adjusts the others. Use either USD or
        lot-based volume conditions, with a valid minimum-to-maximum range. You cannot add matching conditions to
        the default rule or change its priority. Changing a rule's percentage, account types, conditions, or priority
        can switch an `AUTO` group to `MANUAL`.


        Required scopes:

        - write: `partnership.all`.


        Rate limits:

        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all
        of the partner's API keys and all Partnership API operations.


        Consistency and recovery notes:

        - This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule,
        client settings, or rebate rows before deciding whether to send the write again.


        Possible errors:

        - `Throttled`

        - `ServiceTransportError`

        - `Error`

        - `AuthenticationFailed`

        - `PermissionDenied`

        - `ValidationError`

        - `NotFound`
      operationId: updateRebateGroupRule
      x-public-error-codes:
        - Throttled
        - ServiceTransportError
        - Error
        - AuthenticationFailed
        - PermissionDenied
        - ValidationError
        - NotFound
      parameters:
        - name: rule_id
          in: path
          required: true
          description: Rebate rule identifier returned by the group rules list.
          schema:
            type: integer
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              minProperties: 1
              properties:
                name:
                  type: string
                  minLength: 1
                  maxLength: 100
                  description: New rule name.
                rebate_size:
                  description: Rebate percentage applied when the rule matches.
                  type: number
                  minimum: 0
                  maximum: 100
                  multipleOf: 0.1
                account_types:
                  type: array
                  items:
                    type: string
                  description: Client trading account types to match.
                min_reward_tv_usd:
                  type:
                    - number
                    - 'null'
                  description: Minimum eligible reward volume in USD.
                max_reward_tv_usd:
                  type:
                    - number
                    - 'null'
                  description: Maximum eligible reward volume in USD.
                min_reward_tv_lots:
                  type:
                    - number
                    - 'null'
                  description: Minimum eligible reward volume in lots.
                max_reward_tv_lots:
                  type:
                    - number
                    - 'null'
                  description: Maximum eligible reward volume in lots.
                priority:
                  type: integer
                  description: Evaluation order among non-default rules; lower values are evaluated first.
      responses:
        '200':
          description: Updated rule.
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/RebateRule'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/AuthorizationFailed'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalServerError'
        '502':
          $ref: '#/components/responses/BadGateway'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'
    delete:
      tags:
        - Rebates
      summary: Delete rebate group rule
      description: >
        Deactivate a rebate group rule. Later active rules move up in priority. Check the remaining rules afterward.


        Required scopes:

        - write: `partnership.all`.


        Rate limits:

        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all
        of the partner's API keys and all Partnership API operations.


        Consistency and recovery notes:

        - This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule,
        client settings, or rebate rows before deciding whether to send the write again.


        Possible errors:

        - `Throttled`

        - `ServiceTransportError`

        - `Error`

        - `AuthenticationFailed`

        - `PermissionDenied`

        - `ValidationError`

        - `NotFound`
      operationId: deleteRebateGroupRule
      x-public-error-codes:
        - Throttled
        - ServiceTransportError
        - Error
        - AuthenticationFailed
        - PermissionDenied
        - ValidationError
        - NotFound
      parameters:
        - name: rule_id
          in: path
          required: true
          description: Rebate rule identifier returned by the group rules list.
          schema:
            type: integer
      responses:
        '204':
          description: Rule deleted.
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/AuthorizationFailed'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalServerError'
        '502':
          $ref: '#/components/responses/BadGateway'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'
  "/v1/partnership/autorebates/history":
    get:
      tags:
      - Rebates
      summary: "Get rebate history"
      description: |
        List rebate rows and their processing history. Use status, error, amount, source account, destination account, reward date, and processing date to reconcile individual client rebates.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        
        This is not a status-transition log.
      operationId: listRebateHistory
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: ordering
        required: false
        in: query
        description: >-
          Sort by one field. Prefix the field with - for descending order. Supported field names: partner_account, client_account, volume_lots, reward, reward_usd, rebate, rebate_usd, rebate_percent,
          status, error_code, destination_client_account, group_id, group_title, processed_date, reward_date
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - partner_account
                      - client_account
                      - client_account_type
                      - rebate_group_title
                      - volume_lots
                      - reward
                      - reward_usd
                      - rebate
                      - rebate_usd
                      - rebate_percent
                      - status
                      - error_code
                      - destination_client_account
                      - processed_date
                      - reward_date
                      - group_id
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: Record identifier.
                        partner_account:
                          type: string
                          description: partner account number
                        client_account:
                          type: string
                          description: client account number
                        client_account_type:
                          type:
                          - string
                          - 'null'
                          description: client account type
                          examples:
                          - 
                        rebate_group_title:
                          type:
                          - string
                          - 'null'
                          description: rebate group title
                          examples:
                          - 
                        volume_lots:
                          type: number
                          example: 123.45
                          description: volume traded by client in lots
                        reward:
                          type: number
                          example: 123.45
                          description: reward amount in partner account currency
                        reward_usd:
                          type: number
                          example: 123.45
                          description: reward amount in usd
                        rebate:
                          type: number
                          example: 123.45
                          description: rebate amount in partner account currency
                        rebate_usd:
                          type: number
                          example: 123.45
                          description: rebate amount in usd
                        rebate_percent:
                          type: number
                          example: 123.45
                          description: rebate percentage
                        status:
                          type: string
                          description: >-
                            Rebate row status. PROCESSING: approved or undergoing payment processing; PROCESSED: processed successfully; REJECTED: rejected
                            without a successful payment; ERROR: processing failed. This row list excludes PENDING rows and returns APPROVED as PROCESSING.
                            ERROR is not necessarily permanent; read again to reconcile later processing results. This status is a string without a closed enum.
                            Preserve unrecognized values and do not interpret them as a successful or final outcome.
                        error_code:
                          type:
                          - string
                          - 'null'
                          description: >-
                            Processing diagnostic code associated with this rebate result, separate from the HTTP error code. Read it together with status; the code alone does not confirm
                            a payout or authorize retrying a payment. For an unresolved processing error, provide the rebate or payment identifier and the returned code to support.
                          examples:
                          - 
                        destination_client_account:
                          type:
                          - string
                          - 'null'
                          description: Destination client account
                          examples:
                          - 
                        processed_date:
                          type:
                          - string
                          - 'null'
                          example: '2026-07-30'
                          description: Date of the processing result, in YYYY-MM-DD format. Use status to determine the outcome.
                          format: date
                          examples:
                          - '2026-07-30'
                          - 
                        reward_date:
                          type: string
                          example: '2026-07-30'
                          description: Date associated with the rebate reward, in YYYY-MM-DD format.
                          format: date
                        group_id:
                          type:
                          - integer
                          - 'null'
                          example: 1
                          description: group id
                          examples:
                          - 1
                          - 
                      title: RebateRow
                      description: A calculated rebate row for one client trading account.
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - id
                    - date
                    - clients_count
                    - clients_approved_count
                    - clients_rejected_count
                    - reward_usd
                    - topay_rebate_usd
                    - status
                    - rejected_rebate_usd
                    - error_rebate_usd
                    - processed_rebate_usd
                    - group_id
                    - group_name
                    - clients_pending_count
                    - pending_reward_usd
                    properties:
                      id:
                        type:
                        - integer
                        - 'null'
                        example: 1
                        description: rebate id
                        examples:
                        - 1
                        - 
                      date:
                        type:
                        - string
                        - 'null'
                        description: 'format: "YYYY-MM-DD"'
                        format: date
                        examples:
                        - 
                      clients_count:
                        type: integer
                        example: 1
                        description: number of clients in daily rebate
                      clients_approved_count:
                        type: [integer, 'null']
                        example: 1
                        description: number of approved wires to the clients in partner's rebate per day
                      clients_rejected_count:
                        type: [integer, 'null']
                        example: 1
                        description: number of rejected wires to the clients in partner's rebate per day
                      reward_usd:
                        type: number
                        example: 123.45
                        description: reward amount in usd
                      topay_rebate_usd:
                        type: number
                        example: 123.45
                        description: to pay rebate usd
                      status:
                        type:
                        - string
                        - 'null'
                        description: >-
                          Rebate batch status. PENDING: awaiting approval; APPROVED: approved for processing; PROCESSING: a non-final processing
                          state; ERROR: one or more rebate rows encountered a processing error; PROCESSED_PARTIAL: both processed amounts
                          and amounts with errors are present; PROCESSED: processing is complete with no remaining pending, approved, processing,
                          or error amounts; REJECTED: the batch was rejected. These values do not define a required transition sequence.
                          Do not wait for PROCESSING before checking individual rows and payments. ERROR does not imply that the processed
                          amount is zero. PROCESSED does not by itself mean every row was paid: check rejected amounts and individual row
                          statuses. Completion is determined from amounts, not solely from row counts. ERROR is not necessarily permanent;
                          read again to reconcile later processing results. This status is a string without a closed enum. Preserve unrecognized
                          values and do not interpret them as a successful or final outcome.
                        examples:
                        - 
                      rejected_rebate_usd:
                        type: [number, 'null']
                        example: 123.45
                        description: rejected rebate usd
                      error_rebate_usd:
                        type: [number, 'null']
                        example: 123.45
                        description: error rebate usd
                      processed_rebate_usd:
                        type: [number, 'null']
                        example: 123.45
                        description: processed rebate usd
                      group_id:
                        type:
                        - integer
                        - 'null'
                        example: 1
                        description: rebate's group id
                        examples:
                        - 1
                        - 
                      group_name:
                        type:
                        - string
                        - 'null'
                        description: rebate's group name
                        examples:
                        - 
                      clients_pending_count:
                        type: [integer, 'null']
                        example: 1
                        description: total number of pending rebates
                      pending_reward_usd:
                        type: number
                        example: 123.45
                        description: pending reward to pay in usd
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/autorebates/payments":
    get:
      tags:
      - Rebates
      summary: "Get rebate payments list"
      description: |
        List rebate-payment aggregates. Each payment summarizes its included rebate rows and shows the related accounts, reward and rebate amounts, status, processing date, and public payment error code when present.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listRebatePayments
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: ordering
        required: false
        in: query
        description: >-
          Sort by one field. Prefix the field with - for descending order. Supported field names: client_account, partner_account, reward, reward_usd, rebate, rebate_usd, status, error_code,
          destination_client_account, processed_date
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - partner_account
                      - status
                      - client_account
                      - client_account_type
                      - destination_client_account
                      - reward
                      - reward_usd
                      - volume_lots
                      - rebate
                      - rebate_usd
                      - processed_date
                      - error_code
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: Record identifier.
                        partner_account:
                          type: string
                          description: partner account number
                        status:
                          type: string
                          description: >-
                            Rebate payment status. PROCESSING: awaiting or undergoing payment processing; PROCESSED: payment processed successfully; REJECTED:
                            payment rejected without a successful payout; ERROR: payment processing failed. This payment list returns PENDING as PROCESSING.
                            ERROR is not necessarily permanent; read again to reconcile later processing results. This status is a string without a closed enum.
                            Preserve unrecognized values and do not interpret them as a successful or final outcome.
                        client_account:
                          type: string
                          description: client account number
                        client_account_type:
                          type:
                          - string
                          - 'null'
                          description: client account type
                          examples:
                          - 
                        destination_client_account:
                          type:
                          - string
                          - 'null'
                          description: Destination client account
                          examples:
                          - 
                        reward:
                          type: number
                          example: 123.45
                          description: reward amount in partner account currency
                        reward_usd:
                          type: number
                          example: 123.45
                          description: reward amount in usd
                        volume_lots:
                          type: number
                          example: 123.45
                          description: lots volume
                        rebate:
                          type: number
                          example: 123.45
                          description: rebate amount in partner account currency
                        rebate_usd:
                          type: number
                          example: 123.45
                          description: rebate amount in usd
                        processed_date:
                          type: [string, 'null']
                          example: '2026-07-30'
                          description: Date of the processing result, in YYYY-MM-DD format. Use status to determine the outcome.
                          format: date
                        error_code:
                          type:
                          - string
                          - 'null'
                          description: >-
                            Processing diagnostic code associated with this rebate result, separate from the HTTP error code. Read it together
                            with status; the code alone does not confirm a payout or authorize retrying a payment. For an unresolved processing
                            error, provide the rebate or payment identifier and the returned code to support.
                          examples:
                          - 
                      title: RebatePayment
                      description: A rebate payment that aggregates its included client-account rebate rows.
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - reward
                    - reward_usd
                    - volume_lots
                    - processed_rebate
                    - processed_rebate_usd
                    - rejected_rebate_usd
                    - error_rebate_usd
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: total number of rebate payments
                      reward:
                        type: number
                        example: 123.45
                        description: reward amount in partner account currency
                      reward_usd:
                        type: number
                        example: 123.45
                        description: reward amount in usd
                      volume_lots:
                        type: number
                        example: 123.45
                        description: lots volume
                      processed_rebate:
                        type: number
                        example: 123.45
                        description: processed rebate amount in partner account currency
                      processed_rebate_usd:
                        type: number
                        example: 123.45
                        description: processed rebate amount in usd
                      rejected_rebate_usd:
                        type: number
                        example: 123.45
                        description: rejected rebate usd
                      error_rebate_usd:
                        type: number
                        example: 123.45
                        description: error rebate usd
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/autorebates/payments/{payment_id}/rebate-rows":
    get:
      tags:
      - Rebates
      summary: "Get rebate payment rows"
      description: |
        List the rebate rows included in one rebate payment. Use this breakdown to reconcile the payment total with its client-account calculations and processing results.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: listRebatePaymentRebateRows
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: payment_id
        required: true
        in: path
        description: Rebate-payment aggregate identifier returned by the rebate payments report.
        schema:
          type: integer
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: ordering
        required: false
        in: query
        description: >-
          Sort by one field. Prefix the field with - for descending order. Supported field names: partner_account, client_account, volume_lots, reward, reward_usd, rebate, rebate_usd, rebate_percent,
          status, error_code, destination_client_account, group_id, group_title, processed_date, reward_date
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - partner_account
                      - client_account
                      - client_account_type
                      - rebate_group_title
                      - volume_lots
                      - reward
                      - reward_usd
                      - rebate
                      - rebate_usd
                      - rebate_percent
                      - status
                      - error_code
                      - destination_client_account
                      - processed_date
                      - reward_date
                      - group_id
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: Record identifier.
                        partner_account:
                          type: string
                          description: partner account number
                        client_account:
                          type: string
                          description: client account number
                        client_account_type:
                          type:
                          - string
                          - 'null'
                          description: client account type
                          examples:
                          - 
                        rebate_group_title:
                          type:
                          - string
                          - 'null'
                          description: rebate group title
                          examples:
                          - 
                        volume_lots:
                          type: number
                          example: 123.45
                          description: volume traded by client in lots
                        reward:
                          type: number
                          example: 123.45
                          description: reward amount in partner account currency
                        reward_usd:
                          type: number
                          example: 123.45
                          description: reward amount in usd
                        rebate:
                          type: number
                          example: 123.45
                          description: rebate amount in partner account currency
                        rebate_usd:
                          type: number
                          example: 123.45
                          description: rebate amount in usd
                        rebate_percent:
                          type: number
                          example: 123.45
                          description: rebate percentage
                        status:
                          type: string
                          description: >-
                            Rebate row status. PROCESSING: approved or undergoing payment processing; PROCESSED: processed successfully; REJECTED: rejected
                            without a successful payment; ERROR: processing failed. This row list excludes PENDING rows and returns APPROVED as PROCESSING.
                            ERROR is not necessarily permanent; read again to reconcile later processing results. This status is a string without a closed enum.
                            Preserve unrecognized values and do not interpret them as a successful or final outcome.
                        error_code:
                          type:
                          - string
                          - 'null'
                          description: >-
                            Processing diagnostic code associated with this rebate result, separate from the HTTP error code. Read it together with status; the code alone does not confirm a payout or authorize
                            retrying a payment. For an unresolved processing error, provide the rebate or payment identifier and the returned code to support.
                          examples:
                          - 
                        destination_client_account:
                          type:
                          - string
                          - 'null'
                          description: Destination client account
                          examples:
                          - 
                        processed_date:
                          type:
                          - string
                          - 'null'
                          example: '2026-07-30'
                          description: Date of the processing result, in YYYY-MM-DD format. Use status to determine the outcome.
                          format: date
                          examples:
                          - '2026-07-30'
                          - 
                        reward_date:
                          type: string
                          example: '2026-07-30'
                          description: Date associated with the rebate reward, in YYYY-MM-DD format.
                          format: date
                        group_id:
                          type:
                          - integer
                          - 'null'
                          example: 1
                          description: group id
                          examples:
                          - 1
                          - 
                      title: RebateRow
                      description: A rebate row included in the selected payment.
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - status
                    - error_code
                    - partner_account
                    - client_account
                    - destination_client_account
                    - processed_date
                    - volume_lots
                    - reward_usd
                    - topay_rebate_usd
                    - rejected_rebate_usd
                    - error_rebate_usd
                    - processed_rebate_usd
                    - total_rebate_usd
                    - clients_count
                    properties:
                      status:
                        type:
                        - string
                        - 'null'
                        description: >-
                          Rebate payment status. PENDING: awaiting payment processing; PROCESSING: payment processing is in progress; PROCESSED: payment
                          processed successfully; REJECTED: payment rejected without a successful payout; ERROR: payment processing failed. This totals.status
                          describes the payment, not the individual rows in data. It preserves PENDING; the payment list returns that state as PROCESSING. ERROR
                          is not necessarily permanent; read again to reconcile later processing results. This status is a string without a closed enum.
                          Preserve unrecognized values and do not interpret them as a successful or final outcome.
                        examples:
                        - 
                      error_code:
                        type:
                        - string
                        - 'null'
                        description: >-
                          Processing diagnostic code associated with this rebate result, separate from the HTTP error code. Read it together with status; the code alone does not confirm a payout or authorize
                          retrying a payment. For an unresolved processing error, provide the rebate or payment identifier and the returned code to support.
                        examples:
                        - 
                      partner_account:
                        type:
                        - string
                        - 'null'
                        description: partner account number
                        examples:
                        - 
                      client_account:
                        type:
                        - string
                        - 'null'
                        description: client account number
                        examples:
                        - 
                      destination_client_account:
                        type:
                        - string
                        - 'null'
                        description: destination client account number
                        examples:
                        - 
                      processed_date:
                        type:
                        - string
                        - 'null'
                        example: '2026-07-30'
                        description: Date of the processing result, in YYYY-MM-DD format. Use status to determine the outcome.
                        format: date
                        examples:
                        - '2026-07-30'
                        - 
                      volume_lots:
                        type: number
                        example: 123.45
                        description: volume traded by client in lots
                      reward_usd:
                        type: number
                        example: 123.45
                        description: reward amount in usd
                      topay_rebate_usd:
                        type: number
                        example: 123.45
                        description: to pay rebate usd
                      rejected_rebate_usd:
                        type: number
                        example: 123.45
                        description: rejected rebate usd
                      error_rebate_usd:
                        type: number
                        example: 123.45
                        description: error rebate usd
                      processed_rebate_usd:
                        type: number
                        example: 123.45
                        description: processed rebate usd
                      total_rebate_usd:
                        type: number
                        example: 123.45
                        description: total rebate usd
                      clients_count:
                        type: integer
                        example: 1
                        description: number of rebate rows
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/autorebates/{rebate_id}/aggregates":
    get:
      tags:
      - Rebates
      summary: "Get grouped rebate batch totals"
      description: |
        Aggregate the rows of one generated rebate batch by client and account attributes. The response groups source row identifiers and totals their reward, volume, and rebate amounts for reconciliation.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: listRebateAggregates
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: rebate_id
        required: true
        in: path
        description: Identifier of a rebate batch or calculation period returned by the rebate list or history report.
        schema:
          type: integer
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: client_account
        required: false
        in: query
        description: filter, client accounts
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: status
        required: false
        in: query
        description: filter, status list of rebates rows
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: ordering
        required: false
        in: query
        description: >-
          Sort by one field. Prefix the field with - for descending order. Supported field names: client_account, partner_account, reward, reward_usd, rebate, rebate_usd, status, destination_client_account,
          volume_lots, rebate_percent
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - rebate_rows_ids
                      - partner_account
                      - client_account
                      - client_account_type
                      - destination_client_account
                      - volume_lots
                      - rebate_percent
                      - reward
                      - reward_usd
                      - rebate
                      - rebate_usd
                      - status
                      - error_code
                      properties:
                        rebate_rows_ids:
                          type: array
                          items:
                            type: integer
                            example: 1
                          description: rebate rows ids
                        partner_account:
                          type: string
                          description: partner account number
                        client_account:
                          type: string
                          description: client account number
                        client_account_type:
                          type:
                          - string
                          - 'null'
                          description: client account type
                          examples:
                          - 
                        destination_client_account:
                          type:
                          - string
                          - 'null'
                          description: Destination client account
                          examples:
                          - 
                        volume_lots:
                          type: number
                          example: 123.45
                          description: volume traded by client in lots
                        rebate_percent:
                          type: number
                          example: 123.45
                          description: rebate percentage
                        reward:
                          type: number
                          example: 123.45
                          description: reward amount in partner account currency
                        reward_usd:
                          type: number
                          example: 123.45
                          description: reward amount in usd
                        rebate:
                          type: number
                          example: 123.45
                          description: rebate amount in partner account currency
                        rebate_usd:
                          type: number
                          example: 123.45
                          description: rebate amount in usd
                        status:
                          type: string
                          description: >-
                            Aggregated rebate-row status. PENDING: awaiting approval; APPROVED: approved for processing; PROCESSING: payment processing is in
                            progress; PROCESSED: processed successfully; REJECTED: rejected without a successful payment; ERROR: processing failed. Rows are
                            grouped by status as well as account fields. The same client account can have separate aggregate rows with different statuses.
                            APPROVED is preserved in this response. The status describes the rows in this group, not an overall outcome for the client account.
                            ERROR is not necessarily permanent; read again to reconcile later processing results. This status is a string without a closed enum.
                            Preserve unrecognized values and do not interpret them as a successful or final outcome.
                        error_code:
                          type:
                          - string
                          - 'null'
                          description: >-
                            Processing diagnostic code associated with this rebate result, separate from the HTTP error code. Read it together
                            with status; the code alone does not confirm a payout or authorize retrying a payment. For an unresolved processing
                            error, provide the rebate or payment identifier and the returned code to support.
                          examples:
                          - 
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - id
                    - date
                    - clients_count
                    - clients_approved_count
                    - clients_rejected_count
                    - reward_usd
                    - topay_rebate_usd
                    - status
                    - rejected_rebate_usd
                    - error_rebate_usd
                    - processed_rebate_usd
                    - group_id
                    - group_name
                    - clients_pending_count
                    - pending_reward_usd
                    properties:
                      id:
                        type: [integer, 'null']
                        example: 1
                        description: rebate id
                      date:
                        type: [string, 'null']
                        description: 'format: "YYYY-MM-DD"'
                        format: date
                      clients_count:
                        type: integer
                        example: 1
                        description: number of clients in daily rebate
                      clients_approved_count:
                        type: [integer, 'null']
                        example: 1
                        description: number of approved wires to the clients in partner's rebate per day
                      clients_rejected_count:
                        type: [integer, 'null']
                        example: 1
                        description: number of rejected wires to the clients in partner's rebate per day
                      reward_usd:
                        type: [number, 'null']
                        example: 123.45
                        description: reward amount in usd
                      topay_rebate_usd:
                        type: [number, 'null']
                        example: 123.45
                        description: to pay rebate usd
                      status:
                        type:
                        - string
                        - 'null'
                        description: >-
                          Rebate batch status. PENDING: awaiting approval; APPROVED: approved for processing; PROCESSING: a non-final processing
                          state; ERROR: one or more rebate rows encountered a processing error; PROCESSED_PARTIAL: both processed amounts
                          and amounts with errors are present; PROCESSED: processing is complete with no remaining pending, approved, processing,
                          or error amounts; REJECTED: the batch was rejected. These values do not define a required transition sequence.
                          Do not wait for PROCESSING before checking individual rows and payments. ERROR does not imply that the processed
                          amount is zero. PROCESSED does not by itself mean every row was paid: check rejected amounts and individual row
                          statuses. Completion is determined from amounts, not solely from row counts. ERROR is not necessarily permanent;
                          read again to reconcile later processing results. This status is a string without a closed enum. Preserve unrecognized
                          values and do not interpret them as a successful or final outcome.
                        examples:
                        - 
                      rejected_rebate_usd:
                        type: [number, 'null']
                        example: 123.45
                        description: rejected rebate usd
                      error_rebate_usd:
                        type: [number, 'null']
                        example: 123.45
                        description: error rebate usd
                      processed_rebate_usd:
                        type: [number, 'null']
                        example: 123.45
                        description: processed rebate usd
                      group_id:
                        type: [integer, 'null']
                        example: 1
                        description: rebate's group id
                      group_name:
                        type: [string, 'null']
                        description: rebate's group name
                      clients_pending_count:
                        type: [integer, 'null']
                        example: 1
                        description: total number of pending rebates
                      pending_reward_usd:
                        type: [number, 'null']
                        example: 123.45
                        description: pending reward to pay in usd
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/autorebates/{rebate_id}/clients":
    get:
      tags:
      - Rebates
      summary: "Get rebate batch account rows"
      description: |
        List the client-account rebate rows belonging to one generated rebate batch. Rows expose calculation inputs, amounts, status, destination account, and processing error information.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The operation is safe to retry. For a missing or inaccessible resource, verify the identifier and the current resource list before retrying.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: listRebateClientsByRebate
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: rebate_id
        required: true
        in: path
        description: Identifier of a rebate batch or calculation period returned by the rebate list or history report.
        schema:
          type: integer
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: ordering
        required: false
        in: query
        description: >-
          Sort by one field. Prefix the field with - for descending order. Supported field names: partner_account, client_account, volume_lots, reward, reward_usd, rebate, rebate_usd, rebate_percent,
          status, error_code, destination_client_account, group_id, group_title, processed_date, reward_date
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - partner_account
                      - client_account
                      - client_account_type
                      - rebate_group_title
                      - volume_lots
                      - reward
                      - reward_usd
                      - rebate
                      - rebate_usd
                      - rebate_percent
                      - status
                      - error_code
                      - destination_client_account
                      - processed_date
                      - reward_date
                      - group_id
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: Record identifier.
                        partner_account:
                          type: string
                          description: partner account number
                        client_account:
                          type: string
                          description: client account number
                        client_account_type:
                          type:
                          - string
                          - 'null'
                          description: client account type
                          examples:
                          - 
                        rebate_group_title:
                          type:
                          - string
                          - 'null'
                          description: rebate group title
                          examples:
                          - 
                        volume_lots:
                          type: number
                          example: 123.45
                          description: volume traded by client in lots
                        reward:
                          type: number
                          example: 123.45
                          description: reward amount in partner account currency
                        reward_usd:
                          type: number
                          example: 123.45
                          description: reward amount in usd
                        rebate:
                          type: number
                          example: 123.45
                          description: rebate amount in partner account currency
                        rebate_usd:
                          type: number
                          example: 123.45
                          description: rebate amount in usd
                        rebate_percent:
                          type: number
                          example: 123.45
                          description: rebate percentage
                        status:
                          type: string
                          description: >-
                            Rebate row status. PENDING: awaiting approval; PROCESSING: approved or undergoing payment processing; PROCESSED: processed
                            successfully; REJECTED: rejected without a successful payment; ERROR: processing failed. This row list returns APPROVED as
                            PROCESSING. ERROR is not necessarily permanent; read again to reconcile later processing results. This status is a string without a
                            closed enum. Preserve unrecognized values and do not interpret them as a successful or final outcome.
                        error_code:
                          type:
                          - string
                          - 'null'
                          description: >-
                            Processing diagnostic code associated with this rebate result, separate from the HTTP error code. Read it together with status; the code alone does not confirm a payout or authorize
                            retrying a payment. For an unresolved processing error, provide the rebate or payment identifier and the returned code to support.
                          examples:
                          - 
                        destination_client_account:
                          type:
                          - string
                          - 'null'
                          description: Destination client account
                          examples:
                          - 
                        processed_date:
                          type:
                          - string
                          - 'null'
                          example: '2026-07-30'
                          description: Date of the processing result, in YYYY-MM-DD format. Use status to determine the outcome.
                          format: date
                          examples:
                          - '2026-07-30'
                          - 
                        reward_date:
                          type: string
                          example: '2026-07-30'
                          description: Date associated with the rebate reward, in YYYY-MM-DD format.
                          format: date
                        group_id:
                          type:
                          - integer
                          - 'null'
                          example: 1
                          description: group id
                          examples:
                          - 1
                          - 
                      title: RebateRow
                      description: A calculated client-account row in the selected rebate batch.
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - id
                    - date
                    - clients_count
                    - clients_approved_count
                    - clients_rejected_count
                    - reward_usd
                    - topay_rebate_usd
                    - status
                    - rejected_rebate_usd
                    - error_rebate_usd
                    - processed_rebate_usd
                    - group_id
                    - group_name
                    - clients_pending_count
                    - pending_reward_usd
                    properties:
                      id:
                        type: integer
                        example: 1
                        description: rebate id
                      date:
                        type: string
                        description: 'format: "YYYY-MM-DD"'
                        format: date
                      clients_count:
                        type: integer
                        example: 1
                        description: number of clients in daily rebate
                      clients_approved_count:
                        type: integer
                        example: 1
                        description: number of approved wires to the clients in partner's rebate per day
                      clients_rejected_count:
                        type: integer
                        example: 1
                        description: number of rejected wires to the clients in partner's rebate per day
                      reward_usd:
                        type: number
                        example: 123.45
                        description: reward amount in usd
                      topay_rebate_usd:
                        type: number
                        example: 123.45
                        description: to pay rebate usd
                      status:
                        type: string
                        description: >-
                          Rebate batch status. PENDING: awaiting approval; APPROVED: approved for processing; PROCESSING: a non-final processing state; ERROR:
                          one or more rebate rows encountered a processing error; PROCESSED_PARTIAL: both processed amounts and amounts with errors are present;
                          PROCESSED: processing is complete with no remaining pending, approved, processing, or error amounts; REJECTED: the batch was rejected.
                          These values do not define a required transition sequence. Do not wait for PROCESSING before checking individual rows and payments.
                          ERROR does not imply that the processed amount is zero. PROCESSED does not by itself mean every row was paid: check rejected amounts
                          and individual row statuses. Completion is determined from amounts, not solely from row counts. ERROR is not necessarily permanent;
                          read again to reconcile later processing results. This status is a string without a closed enum. Preserve unrecognized values and do
                          not interpret them as a successful or final outcome.
                      rejected_rebate_usd:
                        type: number
                        example: 123.45
                        description: rejected rebate usd
                      error_rebate_usd:
                        type: number
                        example: 123.45
                        description: error rebate usd
                      processed_rebate_usd:
                        type: number
                        example: 123.45
                        description: processed rebate usd
                      group_id:
                        type: [integer, 'null']
                        example: 1
                        description: rebate's group id
                      group_name:
                        type: [string, 'null']
                        description: rebate's group name
                      clients_pending_count:
                        type: integer
                        example: 1
                        description: total number of pending rebates
                      pending_reward_usd:
                        type: number
                        example: 123.45
                        description: pending reward to pay in usd
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
    patch:
      tags:
        - Rebates
      summary: Update rebate row destinations
      description: >
        Choose another trading account of the same client to receive selected pending rebates instead of the default
        account. This choice also applies to future rebates earned on the original trading account. Identify one row
        with `rebate_row_id` or several with `rebate_row_ids`; rows in the same request must belong to the same client.
        The rows are changed one at a time. If one change fails, earlier rows may already have changed, so check
        each selected row afterward.


        Required scopes:

        - write: `partnership.all`.


        Rate limits:

        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all
        of the partner's API keys and all Partnership API operations.


        Consistency and recovery notes:

        - This API does not guarantee idempotent writes. If the response is lost, read the affected group, rule,
        client settings, or rebate rows before deciding whether to send the write again.


        Possible errors:

        - `Throttled`

        - `ServiceTransportError`

        - `Error`

        - `AuthenticationFailed`

        - `PermissionDenied`

        - `ValidationError`

        - `NotFound`
      operationId: updateRebateRowDestinations
      x-public-error-codes:
        - Throttled
        - ServiceTransportError
        - Error
        - AuthenticationFailed
        - PermissionDenied
        - ValidationError
        - NotFound
      parameters:
        - name: rebate_id
          in: path
          required: true
          description: Generated rebate batch identifier returned by the batch list.
          schema:
            type: integer
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required:
                - destination_client_account
              properties:
                rebate_row_id:
                  type: integer
                  description: Identifier of one rebate row. Use this or rebate_row_ids.
                rebate_row_ids:
                  type: array
                  items:
                    type: integer
                  description: Identifiers of multiple rebate rows. Use this or rebate_row_id.
                destination_client_account:
                  type: integer
                  description: Trading account that will receive the selected rebate rows.
              anyOf:
                - required:
                    - rebate_row_id
                - required:
                    - rebate_row_ids
      responses:
        '200':
          description: Rebate row destinations updated.
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/AuthorizationFailed'
        '403':
          $ref: '#/components/responses/Forbidden'
        '404':
          $ref: '#/components/responses/NotFound'
        '429':
          $ref: '#/components/responses/TooManyRequests'
        '500':
          $ref: '#/components/responses/InternalServerError'
        '502':
          $ref: '#/components/responses/BadGateway'
        '503':
          $ref: '#/components/responses/ServiceUnavailable'
        '504':
          $ref: '#/components/responses/GatewayTimeout'
  "/v1/partnership/reports/clients":
    get:
      tags:
      - Reports
      summary: "Get clients report"
      description: |
        Return client-level partner reporting data, including registration, activity, reward, rebate, KYC, deposit, balance, and contact-sharing attributes. This report does not return a list of the client’s trading accounts; use the Client accounts report for account-level rows.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        - Keep the same filter set and ordering while retrieving additional pages.
        - When `trade_fn_from` or `trade_fn_to` is used, the report returns only clients with a positive reward.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listReportClients
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: partner_account
        required: false
        in: query
        description: Return only rows for the specified partner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_uid
        required: false
        in: query
        description: Return only rows for the specified referred-client identifiers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: short_client_uid
        required: false
        in: query
        description: Return only rows for the specified short client identifiers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_country
        required: false
        in: query
        description: Return only rows associated with the specified client countries.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: reg_date_from
        required: false
        in: query
        description: Earliest client registration date to include.
        schema:
          type: string
          format: date
      - name: reg_date_to
        required: false
        in: query
        description: Latest client registration date to include.
        schema:
          type: string
          format: date
      - name: trade_fn_from
        required: false
        in: query
        description: Earliest client last-trade date to include.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: trade_fn_to
        required: false
        in: query
        description: Latest client last-trade date to include.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: client_status
        required: false
        in: query
        description: Return clients matching one or more partner-attribution states.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_contact_sharing_status
        required: false
        in: query
        description: Return clients matching one or more contact-sharing states shown to the partner.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: contact_sharing_progress_status
        required: false
        in: query
        description: Return clients matching one or more identity-verification, first-deposit, or first-trade milestones.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: last_client_contact_sharing_dt_from
        required: false
        in: query
        description: Earliest client contact-sharing date to include.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: last_client_contact_sharing_dt_to
        required: false
        in: query
        description: Latest client contact-sharing date to include.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: ordering
        required: false
        in: query
        description: >-
          Comma-separated sort fields without spaces. Prefix a field with `-` for descending order; fields without the prefix use ascending order. Supported field names: partner_account, client_uid,
          reg_date, client_country, volume_mln_usd, reward_usd, trade_fn, client_status, rebate_amount_usd, last_client_contact_sharing_dt, client_balance, client_equity, deposit_amount, ftd_amount,
          last_week_failed_deposit_count
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - partner_account
                      - client_uid
                      - reg_date
                      - client_country
                      - volume_lots
                      - volume_mln_usd
                      - reward_usd
                      - trade_fn
                      - client_contact_sharing_status
                      - client_status
                      - last_partner_contact_sharing_dt
                      - comment
                      - rebate_amount_usd
                      - kyc_passed
                      - ftd_received
                      - ftt_made
                      - last_client_contact_sharing_dt
                      - client_balance
                      - client_equity
                      - deposit_amount
                      - ftd_amount
                      - last_week_failed_deposit_count
                      properties:
                        partner_account:
                          type: string
                          description: Partner account
                        client_uid:
                          type: string
                          description: Stable referred-client identifier.
                        reg_date:
                          type: string
                          example: '2026-07-30'
                          description: Client registration date, in YYYY-MM-DD format.
                          format: date
                        client_country:
                          type: string
                          description: Client country
                        volume_lots:
                          type: number
                          example: 123.45
                          description: Trading volume in lots
                        volume_mln_usd:
                          type: number
                          example: 123.45
                          description: Trading volume in USD
                        reward_usd:
                          type: string
                          example: '123.45'
                          description: Reward received from client in USD. Returned as a decimal string.
                        trade_fn:
                          type:
                          - string
                          - 'null'
                          example: '2026-07-30'
                          description: Date of the last reward, in YYYY-MM-DD format.
                          format: date
                          examples:
                          - '2026-07-30'
                          - 
                        client_contact_sharing_status:
                          type: string
                          description: Client contact sharing status
                        client_status:
                          type: string
                          description: Client status
                        last_partner_contact_sharing_dt:
                          type:
                          - string
                          - 'null'
                          example: '2026-07-30T10:30:00Z'
                          description: Date of the last partner's contact sharing
                          format: date-time
                          examples:
                          - '2026-07-30T10:30:00Z'
                          - 
                        comment:
                          type:
                          - string
                          - 'null'
                          description: Partner comment associated with the client account.
                          examples:
                          - 
                        rebate_amount_usd:
                          type: number
                          example: 123.45
                          description: Amount of rebate paid to client in USD
                        kyc_passed:
                          type: boolean
                          example: true
                          description: Flag that client is passed KYC
                        ftd_received:
                          type: boolean
                          example: true
                          description: Flag that we received a client's first time deposit
                        ftt_made:
                          type: boolean
                          example: true
                          description: Flag that client is made first time trade
                        last_client_contact_sharing_dt:
                          type:
                          - string
                          - 'null'
                          example: '2026-07-30T10:30:00Z'
                          description: Date of the last clients's contact sharing
                          format: date-time
                          examples:
                          - '2026-07-30T10:30:00Z'
                          - 
                        client_balance:
                          type: integer
                          example: 1
                          description: 'Client balance range ID (1: 0-10, 2: 10-50, 3: 50-250, 4: 250-1000, 5: 1000-5000, 6: >5000)'
                        client_equity:
                          type: integer
                          example: 1
                          description: 'Client equity range ID (1: 0-10, 2: 10-50, 3: 50-250, 4: 250-1000, 5: 1000-5000, 6: >5000)'
                        deposit_amount:
                          type: integer
                          example: 1
                          description: 'Client deposit range ID (1: 0-10, 2: 10-50, 3: 50-250, 4: 250-1000, 5: 1000-5000, 6: >5000)'
                        ftd_amount:
                          type: integer
                          example: 1
                          description: 'Client FTD range ID (1: 0-10, 2: 10-50, 3: 50-250, 4: 250-1000, 5: 1000-5000, 6: >5000)'
                        last_week_failed_deposit_count:
                          type: integer
                          example: 1
                          description: Client failed deposit range ID
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - volume_lots
                    - volume_mln_usd
                    - reward_usd
                    - server_dt
                    - available_for_request
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: Number of clients
                      volume_lots:
                        type: number
                        example: 123.45
                        description: Total trading volume in lots
                      volume_mln_usd:
                        type: number
                        example: 123.45
                        description: Total trading volume in USD
                      reward_usd:
                        type: string
                        example: '123.45'
                        description: Total reward received from client in USD. Returned as a decimal string.
                      server_dt:
                        type:
                        - string
                        - 'null'
                        example: '2026-07-30T10:30:00Z'
                        description: Server datetime
                        format: date-time
                        examples:
                        - '2026-07-30T10:30:00Z'
                        - 
                      available_for_request:
                        type: integer
                        example: 1
                        description: Number of clients available for request contacts
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/rewards":
    get:
      tags:
      - Reports
      summary: "Get reward history"
      description: |
        Return first-level credited reward rows with client, account, link, volume, currency, and reward attributes. Use the filters and totals to reconcile partner rewards for a reporting period.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        - Keep the same filter set and ordering while retrieving additional pages.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listRewardReports
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: aggregate_by
        required: true
        in: query
        description: Select the dimension used to aggregate the returned rows.
        schema:
          type: string
          enum:
          - year
          - quarter
          - month
          - week
          - day
          - hour
          - minute
          - second
          - raw
      - name: client_account
        required: false
        in: query
        description: Return only rows for the specified client trading account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_account_type
        required: false
        in: query
        description: Return only rows for the specified client trading account types.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_uid
        required: false
        in: query
        description: Return only rows for the specified referred-client identifiers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: country
        required: false
        in: query
        description: Return only rows associated with the specified client countries.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: platform
        required: false
        in: query
        description: Return only rows for the specified client or acquisition platforms.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: currency
        required: false
        in: query
        description: Return only rows denominated in the specified currencies.
        schema:
          type: string
      - name: link_code
        required: false
        in: query
        description: Return only rows attributed through the specified partner or referral-agent link codes.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_account
        required: false
        in: query
        description: Return only rows for the specified partner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_account_name
        required: false
        in: query
        description: Return only rows whose partner-visible account name matches the supplied value.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: reward_date_from
        required: false
        in: query
        description: Earliest partner reward date to include.
        schema:
          type: string
          format: date
      - name: reward_date_to
        required: false
        in: query
        description: Latest partner reward date to include.
        schema:
          type: string
          format: date
      - name: subpartner_account
        required: false
        in: query
        description: Return only rows for the specified subpartner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: ordering
        required: false
        in: query
        description: >-
          ordering, Comma-separated list without spaces. Supported field names: client_account, client_account_type, client_uid, country, platform, currency, link_code, orders_count, partner_account,
          partner_account_name, reward, reward_date, reward_usd, subpartner_account, volume_lots, volume_mln_usd
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - client_account
                      - client_account_type
                      - client_uid
                      - country
                      - platform
                      - currency
                      - link_code
                      - orders_count
                      - partner_account
                      - partner_account_name
                      - reward
                      - reward_date
                      - reward_usd
                      - subpartner_account
                      - volume_lots
                      - volume_mln_usd
                      properties:
                        client_account:
                          type: [string, 'null']
                          description: client account number
                        client_account_type:
                          type: [string, 'null']
                          description: client account type
                        client_uid:
                          type:
                          - string
                          - 'null'
                          description: First eight characters of the client identifier, or null when unavailable.
                          examples:
                          - 
                        country:
                          type: [string, 'null']
                          description: Client country
                        platform:
                          type: [string, 'null']
                          description: Client platform
                        currency:
                          type: string
                          description: partner account currency
                        link_code:
                          type: [string, 'null']
                          description: Link code
                        orders_count:
                          type: integer
                          example: 1
                          description: number of orders closed by client
                        partner_account:
                          type: string
                          description: partner account number
                        partner_account_name:
                          type: [string, 'null']
                          description: partner account name
                        reward:
                          type: string
                          example: '123.45'
                          description: reward in partner account currency. Returned as a decimal string.
                        reward_date:
                          type: string
                          example: '2026-07-30T10:30:00Z'
                          description: the date of reward credit
                          format: date-time
                        reward_usd:
                          type: string
                          example: '123.45'
                          description: reward in usd. Returned as a decimal string.
                        subpartner_account:
                          type:
                          - string
                          - 'null'
                          description: subpartner account number
                          examples:
                          - 
                        volume_lots:
                          type: number
                          example: 123.45
                          description: volume traded by client in lots
                        volume_mln_usd:
                          type: number
                          example: 123.45
                          description: volume traded by client in mln usd
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - volume_mln_usd
                    - volume_lots
                    - reward
                    - reward_usd
                    - orders_count
                    - currency
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: total total number of rows
                      volume_mln_usd:
                        type: number
                        example: 123.45
                        description: total volume traded by clients in mln usd
                      volume_lots:
                        type: number
                        example: 123.45
                        description: total volume traded by clients in lot
                      reward:
                        type: string
                        example: '123.45'
                        description: total reward received from clients in partner account currency. Returned as a decimal string.
                      reward_usd:
                        type: string
                        example: '123.45'
                        description: total reward received from clients in usd. Returned as a decimal string.
                      orders_count:
                        type: integer
                        example: 1
                        description: total number of clients orders
                      currency:
                        type: array
                        description: Currencies represented in the result totals.
                        items:
                          type: string
                        example:
                        - USD
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/rewards/secondlevel":
    get:
      tags:
      - Reports
      summary: "Get second-level reward history"
      description: |
        Return credited second-level reward rows attributed through subpartners. The report includes subpartner, client, account, volume, currency, and reward attributes for the selected period.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Runtime restrictions:
        - Second-level reward data is returned only when second-level rewards are available to the partner. Otherwise, the report can return an empty result set.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        - Keep the same filter set and ordering while retrieving additional pages.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listSecondLevelRewardReports
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: aggregate_by
        required: true
        in: query
        description: Select the dimension used to aggregate the returned rows.
        schema:
          type: string
          enum:
          - year
          - quarter
          - month
          - week
          - day
          - hour
          - minute
          - second
          - raw
      - name: client_account
        required: false
        in: query
        description: Return only rows for the specified client trading account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_account_type
        required: false
        in: query
        description: Return only rows for the specified client trading account types.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_uid
        required: false
        in: query
        description: Return only rows for the specified referred-client identifiers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: country
        required: false
        in: query
        description: Return only rows associated with the specified client countries.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: platform
        required: false
        in: query
        description: Return only rows for the specified client or acquisition platforms.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: currency
        required: false
        in: query
        description: Return only rows denominated in the specified currencies.
        schema:
          type: string
      - name: link_code
        required: false
        in: query
        description: Return only rows attributed through the specified partner or referral-agent link codes.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_account
        required: false
        in: query
        description: Return only rows for the specified partner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_account_name
        required: false
        in: query
        description: Return only rows whose partner-visible account name matches the supplied value.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: reward_date_from
        required: false
        in: query
        description: Earliest partner reward date to include.
        schema:
          type: string
          format: date
      - name: reward_date_to
        required: false
        in: query
        description: Latest partner reward date to include.
        schema:
          type: string
          format: date
      - name: subpartner_account
        required: false
        in: query
        description: Return only rows for the specified subpartner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: ordering
        required: false
        in: query
        description: >-
          ordering, Comma-separated list without spaces. Supported field names: client_account, client_account_type, client_uid, country, platform, currency, link_code, orders_count, partner_account,
          partner_account_name, reward, reward_date, reward_usd, subpartner_account, volume_lots, volume_mln_usd
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - client_account
                      - client_account_type
                      - client_uid
                      - country
                      - platform
                      - currency
                      - link_code
                      - orders_count
                      - partner_account
                      - partner_account_name
                      - reward
                      - reward_date
                      - reward_usd
                      - subpartner_account
                      - volume_lots
                      - volume_mln_usd
                      properties:
                        client_account:
                          type: [string, 'null']
                          description: client account number
                        client_account_type:
                          type: [string, 'null']
                          description: client account type
                        client_uid:
                          type:
                          - string
                          - 'null'
                          description: First eight characters of the client identifier, or null when unavailable.
                          examples:
                          - 
                        country:
                          type: [string, 'null']
                          description: Client country
                        platform:
                          type: [string, 'null']
                          description: Client platform
                        currency:
                          type: string
                          description: partner account currency
                        link_code:
                          type: [string, 'null']
                          description: Link code
                        orders_count:
                          type: integer
                          example: 1
                          description: number of orders closed by client
                        partner_account:
                          type: string
                          description: partner account number
                        partner_account_name:
                          type: [string, 'null']
                          description: partner account name
                        reward:
                          type: string
                          example: '123.45'
                          description: reward in partner account currency. Returned as a decimal string.
                        reward_date:
                          type: string
                          example: '2026-07-30T10:30:00Z'
                          description: the date of reward credit
                          format: date-time
                        reward_usd:
                          type: string
                          example: '123.45'
                          description: reward in usd. Returned as a decimal string.
                        subpartner_account:
                          type: [string, 'null']
                          description: subpartner account number
                        volume_lots:
                          type: number
                          example: 123.45
                          description: volume traded by client in lots
                        volume_mln_usd:
                          type: number
                          example: 123.45
                          description: volume traded by client in mln usd
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - volume_mln_usd
                    - volume_lots
                    - reward
                    - reward_usd
                    - orders_count
                    - currency
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: total total number of rows
                      volume_mln_usd:
                        type: number
                        example: 123.45
                        description: total volume traded by clients in mln usd
                      volume_lots:
                        type: number
                        example: 123.45
                        description: total volume traded by clients in lot
                      reward:
                        type: string
                        example: '123.45'
                        description: total reward received from clients in partner account currency. Returned as a decimal string.
                      reward_usd:
                        type: string
                        example: '123.45'
                        description: total reward received from clients in usd. Returned as a decimal string.
                      orders_count:
                        type: integer
                        example: 1
                        description: total number of clients orders
                      currency:
                        type: array
                        description: Currencies represented in the result totals.
                        items:
                          type: string
                        example:
                        - USD
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/clients/accounts":
    get:
      tags:
      - Reports
      summary: "Get client accounts report"
      description: |
        Return one row per referred client trading account, including the partner link code through which the client was attributed, account type, platform, activity dates, volume, reward, and partner comment. Use this endpoint when account-level detail is required.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        - Keep the same filter set and ordering while retrieving additional pages.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listReportClientAccounts
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 10
          example: 10
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: partner_account_name
        required: false
        in: query
        description: Return only rows whose partner-visible account name matches the supplied value.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_account
        required: false
        in: query
        description: Return only rows for the specified partner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_code
        required: false
        in: query
        description: Return only rows attributed through the specified partner link codes.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_country
        required: false
        in: query
        description: Return only rows associated with the specified client countries.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: platform
        required: false
        in: query
        description: Return only rows for the specified client or acquisition platforms.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_uid
        required: false
        in: query
        description: Return only rows for the specified short referred-client identifiers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_account
        required: false
        in: query
        description: Return only rows for the specified client trading account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_account_type
        required: false
        in: query
        description: Return only rows for the specified client trading account types.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_account_created_from
        required: false
        in: query
        description: Earliest client trading-account creation date to include.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: client_account_created_to
        required: false
        in: query
        description: Latest client trading-account creation date to include.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: client_account_last_trade_from
        required: false
        in: query
        description: Earliest last-trade date to include for a client trading account.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: client_account_last_trade_to
        required: false
        in: query
        description: Latest last-trade date to include for a client trading account.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: comment
        required: false
        in: query
        description: Return only rows whose saved partner comment contains the supplied text.
        schema:
          type: string
      - name: ordering
        required: false
        in: query
        description: >-
          ordering, Comma-separated list without spaces. Supported field names: partner_account_name, partner_account, partner_code, client_uid, client_country, platform, client_account, client_account_type,
          client_account_created, client_account_last_trade, volume_lots, volume_mln_usd, reward, reward_usd, comment
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - partner_account
                      - partner_account_name
                      - partner_account_currency
                      - partner_code
                      - client_uid
                      - client_account
                      - client_account_type
                      - client_country
                      - platform
                      - client_account_created
                      - client_account_last_trade
                      - volume_lots
                      - volume_mln_usd
                      - reward
                      - reward_usd
                      - comment
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: Record identifier.
                        partner_account:
                          type: string
                          description: Partner account number.
                        partner_account_name:
                          type: string
                          description: Partner-visible account name.
                        partner_account_currency:
                          type: string
                          description: Currency of the partner account.
                        partner_code:
                          type: [string, 'null']
                          description: Partner link code through which the referred client was attributed to the partner.
                        client_uid:
                          type:
                          - string
                          - 'null'
                          description: First eight characters of the client identifier, or null when unavailable.
                          examples:
                          - 
                        client_account:
                          type: string
                          description: Client trading account number.
                        client_account_type:
                          type: [string, 'null']
                          description: Client trading account type.
                        client_country:
                          type: string
                          description: Client country code.
                        platform:
                          type:
                          - string
                          - 'null'
                          description: Trading or acquisition platform associated with the record.
                          examples:
                          - 
                        client_account_created:
                          type: string
                          format: date
                          description: Date and time when the client trading account was created.
                          example: '2026-07-30'
                        client_account_last_trade:
                          type:
                          - string
                          - 'null'
                          description: Date and time of the latest recorded trade on the client account.
                          format: date
                          example: '2026-07-30'
                          examples:
                          - '2026-07-30'
                          - 
                        volume_lots:
                          type: string
                          example: '123.4500000'
                          description: Trading volume in lots. Returned as a decimal string.
                        volume_mln_usd:
                          type: string
                          example: '123.4500'
                          description: Trading volume in millions of USD. Returned as a decimal string.
                        reward:
                          type: string
                          example: '123.45'
                          description: Reward amount in the partner account currency. Returned as a decimal string.
                        reward_usd:
                          type: string
                          example: '123.45'
                          description: Reward amount in USD. Returned as a decimal string.
                        comment:
                          type: [string, 'null']
                          description: Partner comment associated with the client account.
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - clients_count
                    - volume_mln_usd
                    - volume_lots
                    - reward
                    - reward_usd
                    - partner_account_currency
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: Total number of matching records.
                      clients_count:
                        type: integer
                        example: 1
                        description: Number of clients represented by the record.
                      volume_mln_usd:
                        type: string
                        example: '123.4500'
                        description: Trading volume in millions of USD. Returned as a decimal string.
                      volume_lots:
                        type: string
                        example: '123.4500000'
                        description: Trading volume in lots. Returned as a decimal string.
                      reward:
                        type: string
                        example: '123.45'
                        description: Reward amount in the partner account currency. Returned as a decimal string.
                      reward_usd:
                        type: string
                        example: '123.45'
                        description: Reward amount in USD. Returned as a decimal string.
                      partner_account_currency:
                        type: array
                        items:
                          type: string
                        description: Currency of the partner account.
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/clients/accounts/second-level":
    get:
      tags:
      - Reports
      summary: "Get second-level client accounts report"
      description: |
        Return client trading accounts attributed through subpartners, including subpartner, client, platform, activity, volume, reward, and comment fields. Use it to analyze second-level account activity.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Runtime restrictions:
        - Second-level client-account data is returned only when second-level rewards are available to the partner. Otherwise, the report can return an empty result set.
        
        Rules:
        - Returned `client_account` values are masked and cannot be used as trading-account identifiers in another operation.
        - Use `limit` and `offset` together to paginate the result set.
        - Keep the same filter set and ordering while retrieving additional pages.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listSecondLevelReportClientAccounts
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 10
          example: 10
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: partner_account_name
        required: false
        in: query
        description: Return only rows whose partner-visible account name matches the supplied value.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_account
        required: false
        in: query
        description: Return only rows for the specified partner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: subpartner_uid
        required: false
        in: query
        description: Return only rows for the specified subpartner identifiers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: subpartner_account
        required: false
        in: query
        description: Return only rows for the specified subpartner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_uid
        required: false
        in: query
        description: Return only rows for the specified referred-client identifiers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_country
        required: false
        in: query
        description: Return only rows associated with the specified client countries.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: platform
        required: false
        in: query
        description: Return only rows for the specified client or acquisition platforms.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: client_account_created_from
        required: false
        in: query
        description: Earliest client trading-account creation date to include.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: client_account_created_to
        required: false
        in: query
        description: Latest client trading-account creation date to include.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: client_account_last_trade_from
        required: false
        in: query
        description: Earliest last-trade date to include for a client trading account.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: client_account_last_trade_to
        required: false
        in: query
        description: Latest last-trade date to include for a client trading account.
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: ordering
        required: false
        in: query
        description: >-
          ordering, Comma-separated list without spaces. Supported field names: partner_account_name, partner_account, subpartner_uid, subpartner_account, client_uid, client_country, platform,
          client_account, client_account_last_trade, client_account_created, volume_lots, volume_mln_usd, reward, reward_usd, comment
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - partner_account
                      - partner_account_name
                      - partner_account_currency
                      - subpartner_uid
                      - subpartner_account
                      - client_uid
                      - client_account
                      - client_country
                      - platform
                      - client_account_created
                      - client_account_last_trade
                      - volume_lots
                      - volume_mln_usd
                      - reward
                      - reward_usd
                      - comment
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: Record identifier.
                        partner_account:
                          type: string
                          description: Partner account number.
                        partner_account_name:
                          type: string
                          description: Partner-visible account name.
                        partner_account_currency:
                          type: string
                          description: Currency of the partner account.
                        subpartner_uid:
                          type:
                          - string
                          - 'null'
                          description: First eight characters of the subpartner identifier, or null when unavailable.
                          examples:
                          - 
                        subpartner_account:
                          type: [string, 'null']
                          description: Subpartner account number.
                        client_uid:
                          type:
                          - string
                          - 'null'
                          description: First eight characters of the client identifier, or null when unavailable.
                          examples:
                          - 
                        client_account:
                          type:
                          - string
                          - 'null'
                          description: Masked client trading-account number, for example 1****6, or null when unavailable. Do not use the masked value as an account identifier in another request.
                          examples:
                          - 
                        client_country:
                          type: string
                          description: Client country code.
                        platform:
                          type: [string, 'null']
                          description: Trading or acquisition platform associated with the record.
                        client_account_created:
                          type: string
                          format: date
                          description: Date and time when the client trading account was created.
                          example: '2026-07-30'
                        client_account_last_trade:
                          type: [string, 'null']
                          description: Date and time of the latest recorded trade on the client account.
                          format: date
                          example: '2026-07-30'
                        volume_lots:
                          type: string
                          example: '123.4500000'
                          description: Trading volume in lots. Returned as a decimal string.
                        volume_mln_usd:
                          type: string
                          example: '123.4500'
                          description: Trading volume in millions of USD. Returned as a decimal string.
                        reward:
                          type: string
                          example: '123.45'
                          description: Reward amount in the partner account currency. Returned as a decimal string.
                        reward_usd:
                          type: string
                          example: '123.45'
                          description: Reward amount in USD. Returned as a decimal string.
                        comment:
                          type: [string, 'null']
                          description: Partner comment associated with the client account.
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - clients_count
                    - volume_mln_usd
                    - volume_lots
                    - reward
                    - reward_usd
                    - partner_account_currency
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: Total number of matching records.
                      clients_count:
                        type: integer
                        example: 1
                        description: Number of clients represented by the record.
                      volume_mln_usd:
                        type: string
                        example: '123.4500'
                        description: Trading volume in millions of USD. Returned as a decimal string.
                      volume_lots:
                        type: string
                        example: '123.4500000'
                        description: Trading volume in lots. Returned as a decimal string.
                      reward:
                        type: string
                        example: '123.45'
                        description: Reward amount in the partner account currency. Returned as a decimal string.
                      reward_usd:
                        type: string
                        example: '123.45'
                        description: Reward amount in USD. Returned as a decimal string.
                      partner_account_currency:
                        type: array
                        items:
                          type: string
                        description: Currency of the partner account.
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/clients/comment":
    post:
      tags:
      - Reports
      summary: "Set client account comment"
      description: |
        Create or replace the partner comment associated with a client trading account and comment type. After an unknown write outcome, read the Client accounts report before retrying.
        
        Required scopes:
        - write: `partnership.all`.
        
        Runtime restrictions:
        - The `partner_account` and `client_account` pair must identify a client-account record visible to the partner associated with the API key. Otherwise, the operation returns `NotFound`.
        
        Rules:
        - `comment` can contain up to 700 characters. An empty string replaces the current comment with an empty value.
        - `comment_type` must be `CLIENT` or `SUBPARTNER`; when omitted, it defaults to `CLIENT`.
        - A comment is unique for the `partner_account`, `client_account`, and `comment_type` combination. A subsequent request for the same combination replaces the existing comment.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - The current Partnership API does not provide idempotent-write semantics. After a timeout or connection failure, read the affected resource or list before deciding whether to retry.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: createReportClientComment
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                partner_account:
                  description: Partner account associated with the visible client-account record.
                  type: string
                client_account:
                  description: Client trading account associated with the visible partner account.
                  type: string
                comment:
                  description: Partner comment. Use an empty string to clear the current value.
                  type: string
                  maxLength: 700
                comment_type:
                  description: Type of account relationship to annotate.
                  type: string
                  enum:
                  - CLIENT
                  - SUBPARTNER
                  default: CLIENT
              required:
              - partner_account
              - client_account
              - comment
        required: true
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - status
                properties:
                  status:
                    type: string
                    description: OK when the comment has been saved.
                    enum:
                    - OK
                    example: OK
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/clients/registrations/byday":
    get:
      tags:
      - Reports
      summary: "Get daily client registration counts"
      description: |
        Return referred-client registration counts grouped by day for the requested date range. Use totals for the complete period rather than deriving totals from individual pages.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - The period from `reg_date_from` to `reg_date_to` must not exceed 366 days.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listDailyClientRegistrations
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: reg_date_from
        required: true
        in: query
        description: "Earliest registration date to include."
        schema:
          type: string
          format: date
      - name: reg_date_to
        required: true
        in: query
        description: "Latest registration date to include."
        schema:
          type: string
          format: date
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - amount
                      - reg_date
                      properties:
                        amount:
                          type: integer
                          example: 1
                          description: number of clients for period
                        reg_date:
                          type: string
                          description: Client Personal Area registration date
                          format: date
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - amount
                    properties:
                      amount:
                        type: integer
                        example: 1
                        description: number of clients for period
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/clients/subpartners":
    get:
      tags:
      - Reports
      summary: "Get subpartners report"
      description: |
        Return subpartner rows with registration, status, account, referred-client count, second-level volume, reward activity, and comments. Use it to monitor the master partner’s second-level network.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        - Keep the same filter set and ordering while retrieving additional pages.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listSubpartnerReports
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: partner_account
        required: false
        in: query
        description: Return only rows for the specified partner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_account_name
        required: false
        in: query
        description: Return only rows whose partner-visible account name matches the supplied value.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: reg_date
        required: false
        in: query
        description: Return only rows for the specified registration date.
        schema:
          type: string
          format: date
      - name: reg_date_from
        required: false
        in: query
        description: Earliest registration date to include.
        schema:
          type: string
          format: date
      - name: reg_date_to
        required: false
        in: query
        description: Latest registration date to include.
        schema:
          type: string
          format: date
      - name: last_subclient_reward_dt_from
        required: false
        in: query
        description: filter, last subclient reward date from
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: last_subclient_reward_dt_to
        required: false
        in: query
        description: filter, last subclient reward date to
        schema:
          type: string
          format: date
          example: '2026-07-30'
      - name: subpartner_uid
        required: false
        in: query
        description: Return only rows for the specified subpartner identifiers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: subpartner_account
        required: false
        in: query
        description: Return only rows for the specified subpartner account numbers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: subpartner_status
        required: false
        in: query
        description: Return only subpartners in the specified statuses.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: comment
        required: false
        in: query
        description: Return only rows whose saved partner comment contains the supplied text.
        schema:
          type: string
      - name: ordering
        required: false
        in: query
        description: >-
          ordering, Comma-separated list without spaces. Supported field names: partner_account, partner_account_name, subpartner_account, reg_date, subclients_count, subclients_volume_lots,
          subclients_volume_mln_usd, subclient_commission_usd, pk, comment, last_subclient_reward_dt, subpartner_uid, subpartner_tier
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - partner_account
                      - reg_date
                      - subclients_count
                      - subclients_volume_lots
                      - subclients_volume_mln_usd
                      - last_subclient_reward_dt
                      - partner_account_name
                      - subpartner_uid
                      - subpartner_account
                      - subpartner_tier
                      - subpartner_tier_order
                      - subclient_commission_usd
                      - comment
                      properties:
                        partner_account:
                          type: string
                          description: partner account number
                        reg_date:
                          type: string
                          description: client registration date
                          format: date
                        subclients_count:
                          type: integer
                          example: 1
                          description: number of subclients
                        subclients_volume_lots:
                          type: number
                          example: 123.45
                          description: volume traded by subclients in lots
                        subclients_volume_mln_usd:
                          type: number
                          example: 123.45
                          description: volume traded by subclients in usd
                        last_subclient_reward_dt:
                          type:
                          - string
                          - 'null'
                          example: '2026-07-30T10:30:00Z'
                          description: last subclient reward date
                          format: date-time
                          examples:
                          - '2026-07-30T10:30:00Z'
                          - 
                        partner_account_name:
                          type:
                          - string
                          - 'null'
                          description: partner account name
                          examples:
                          - 
                        subpartner_uid:
                          type: string
                          description: subpartner uid
                        subpartner_account:
                          type: string
                          description: subpartner account number
                        subpartner_tier:
                          type: string
                          description: subpartner tier name
                        subpartner_tier_order:
                          type: integer
                          example: 1
                          description: subpartner tier sorting order
                        subclient_commission_usd:
                          type: number
                          example: 123.45
                          description: total subclients commission USD
                        comment:
                          type:
                          - string
                          - 'null'
                          description: subpartner comment
                          examples:
                          - 
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count_subpartners
                    - count_subpartners_account
                    - subclients_count
                    - subclients_volume_lots
                    - subclients_volume_mln_usd
                    properties:
                      count_subpartners:
                        type: integer
                        example: 1
                        description: Number of matching subpartners.
                      count_subpartners_account:
                        type: integer
                        example: 1
                        description: Number of matching subpartner accounts.
                      subclients_count:
                        type: [integer, 'null']
                        example: 1
                        description: Number of clients attributed through subpartners.
                      subclients_volume_lots:
                        type: [number, 'null']
                        example: 123.45
                        description: Trading volume of subpartner clients in lots.
                      subclients_volume_mln_usd:
                        type: [number, 'null']
                        example: 123.45
                        description: Trading volume of subpartner clients in millions of USD.
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/conversion":
    get:
      tags:
      - Reports
      summary: "Get performance statistics (conversion)"
      description: |
        Analyze how referred clients progress from a link click through registration, deposit, trading, and reward. Group the funnel by one dimension, such as date, campaign, link, country, or referrer, then use filters to narrow the selected population.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - When `group_by` is `day`, both `date_from` and `date_to` are required and the period must not exceed 180 days.
        - `ordering` is required. Supply at least one supported sort field, for example `-day` when `group_by=day`. A missing or empty value returns HTTP 400.
        - Use `limit` and `offset` together to paginate the result set.
        - Keep the same filter set and ordering while retrieving additional pages.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listConversionReports
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: date_from
        required: false
        in: query
        description: Start date of the report period.
        schema:
          type: string
          format: date
      - name: date_to
        required: false
        in: query
        description: End date of the report period.
        schema:
          type: string
          format: date
      - name: country
        required: false
        in: query
        description: Return only rows associated with the specified client countries.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: campaign_code
        required: false
        in: query
        description: Return only rows associated with the specified campaign identifiers.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: campaign_title
        required: false
        in: query
        description: Return only rows associated with the specified campaign title.
        schema:
          type: string
      - name: tags
        required: false
        in: query
        description: Filter by tags. Repeat the parameter for multiple tags, for example tags=spring&tags=email.
        style: form
        explode: true
        schema:
          type: array
          maxItems: 4
          items:
            type: string
            minLength: 1
            maxLength: 16
            pattern: "^[\\d\\w_]+$"
      - name: referrer_domain
        required: false
        in: query
        description: Return only rows attributed to the specified referring domain.
        schema:
          type: string
      - name: group_by
        required: true
        in: query
        description: Single dimension used to group the conversion rows.
        schema:
          type: string
          enum:
          - day
          - week
          - month
          - year
          - country
          - link
          - campaign
          - referrer
          - referrer_domain
      - name: ordering
        required: true
        in: query
        description: >-
          Required sort specification for this report. Provide at least one field as a comma-separated list without spaces. Supported field names: day, week, month, year, impression_count, deposit_usd, roi, click_count,
          volume_mln_usd, volume_lots, epc, spend, cpr, cpc, trade_starting_count, deposit_count, ctr, reward_usd, conversion, campaign_created, registration_count, link, country, click_url,
          campaign_code, referrer, referrer_domain
        schema:
          type: string
          minLength: 1
          example: -day
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - group_fields
                      properties:
                        group_fields:
                          type: array
                          description: Grouping value for this row. The object key is the requested `group_by` value.
                          items:
                            type: object
                            additionalProperties: true
                      additionalProperties: true
                      description: Conversion metrics for one grouping. The metric fields returned depend on `group_by`.
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - click_count
                    - registration_count
                    - deposit_count
                    - deposit_usd
                    - trade_starting_count
                    - volume_mln_usd
                    - reward_usd
                    - volume_lots
                    - conversion
                    - impression_count
                    - spend
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: total records number
                      click_count:
                        type: integer
                        example: 1
                        description: total clicks number
                      registration_count:
                        type: integer
                        example: 1
                        description: total registrations number
                      deposit_count:
                        type: integer
                        example: 1
                        description: total deposits number
                      deposit_usd:
                        type: integer
                        example: 1
                        description: total deposits amount in usd
                      trade_starting_count:
                        type: integer
                        example: 1
                        description: total number of clients started trading
                      volume_mln_usd:
                        type: number
                        example: 123.45
                        description: total volume traded in mln usd
                      reward_usd:
                        type: number
                        example: 123.45
                        description: total reward in usd
                      volume_lots:
                        type: number
                        example: 123.45
                        description: Trading volume in lots.
                      conversion:
                        type: number
                        example: 123.45
                        description: Conversion rate for the returned grouping.
                      impression_count:
                        type: integer
                        example: 1
                        description: number of impressions
                      spend:
                        type: number
                        example: 123.45
                        description: spend amount in usd
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/conversion/campaign/{campaign_code}":
    get:
      tags:
      - Reports
      summary: "Get performance statistics (campaign)"
      description: |
        Return acquisition and conversion performance for one campaign. Use the campaign code from the Campaigns API and optional date, country, tag, and referrer filters to narrow the result.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Runtime restrictions:
        - Metrics are evaluated in the partner context associated with the API key and restricted to the `campaign_code` in the path. If no matching conversion events exist, the report returns an empty result set.
        
        Rules:
        - The campaign is selected only by the required `campaign_code` path parameter.
        - You can provide at most four `tags`. Each tag must contain one to 16 letters, digits, or underscores.
        - `campaign_title`, when supplied, can contain up to 100 characters.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: getCampaignConversionReport
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: campaign_code
        required: true
        in: path
        description: Stable campaign identifier returned by the campaign list and used to restrict the campaign-specific Performance statistics report to that campaign.
        schema:
          type: string
      - name: date_from
        required: false
        in: query
        description: Start date of the report period.
        schema:
          type: string
          format: date
      - name: date_to
        required: false
        in: query
        description: End date of the report period.
        schema:
          type: string
          format: date
      - name: country
        required: false
        in: query
        description: Return only rows associated with the specified client countries.
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: campaign_title
        required: false
        in: query
        description: Return only rows associated with the specified campaign title.
        schema:
          type: string
          maxLength: 100
      - name: tags
        required: false
        in: query
        description: Filter by tags. Repeat the parameter for multiple tags, for example tags=spring&tags=email.
        style: form
        explode: true
        schema:
          type: array
          maxItems: 4
          items:
            type: string
            minLength: 1
            maxLength: 16
            pattern: "^[\\d\\w_]+$"
      - name: referrer_domain
        required: false
        in: query
        description: Return only rows attributed to the specified referring domain.
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - click_count
                      - registration_count
                      - deposit_count
                      - deposit_usd
                      - trade_starting_count
                      - volume_mln_usd
                      - reward_usd
                      - volume_lots
                      - conversion
                      - impression_count
                      - spend
                      - ctr
                      - roi
                      - cpc
                      - cpr
                      - epc
                      - partner_link
                      - campaign
                      properties:
                        click_count:
                          type: integer
                          example: 1
                          description: number of clicks
                        registration_count:
                          type: integer
                          example: 1
                          description: number of registrations
                        deposit_count:
                          type: integer
                          example: 1
                          description: number of deposits
                        deposit_usd:
                          type: integer
                          example: 1
                          description: commutative deposit amount in usd
                        trade_starting_count:
                          type: integer
                          example: 1
                          description: number of clients started trading
                        volume_mln_usd:
                          type: number
                          example: 123.45
                          description: volume traded by client in mln usd
                        reward_usd:
                          type: number
                          example: 123.45
                          description: reward amount in usd
                        volume_lots:
                          type: number
                          example: 123.45
                          description: Trading volume in lots.
                        conversion:
                          type: number
                          example: 123.45
                          description: Conversion rate for the returned grouping.
                        impression_count:
                          type: integer
                          example: 1
                          description: number of impressions
                        spend:
                          type: number
                          example: 123.45
                          description: spend amount in usd
                        ctr:
                          type: number
                          example: 123.45
                          description: CTR
                        roi:
                          type: number
                          example: 123.45
                          description: ROI
                        cpc:
                          type: number
                          example: 123.45
                          description: CPC
                        cpr:
                          type: number
                          example: 123.45
                          description: CPR
                        epc:
                          type: number
                          example: 123.45
                          description: EPC
                        partner_link:
                          type: string
                          description: agent link
                        campaign:
                          type: string
                          description: campaign code
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - click_count
                    - registration_count
                    - deposit_count
                    - deposit_usd
                    - trade_starting_count
                    - volume_mln_usd
                    - reward_usd
                    - volume_lots
                    - conversion
                    - impression_count
                    - spend
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: total records number
                      click_count:
                        type: integer
                        example: 1
                        description: total clicks number
                      registration_count:
                        type: integer
                        example: 1
                        description: total registrations number
                      deposit_count:
                        type: integer
                        example: 1
                        description: total deposits number
                      deposit_usd:
                        type: integer
                        example: 1
                        description: total deposits amount in usd
                      trade_starting_count:
                        type: integer
                        example: 1
                        description: total number of clients started trading
                      volume_mln_usd:
                        type: number
                        example: 123.45
                        description: total volume traded in mln usd
                      reward_usd:
                        type: number
                        example: 123.45
                        description: total reward in usd
                      volume_lots:
                        type: number
                        example: 123.45
                        description: Trading volume in lots.
                      conversion:
                        type: number
                        example: 123.45
                        description: Conversion rate for the returned grouping.
                      impression_count:
                        type: integer
                        example: 1
                        description: number of impressions
                      spend:
                        type: number
                        example: 123.45
                        description: spend amount in usd
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/ib/performance":
    get:
      tags:
      - Reports
      summary: "Get performance statistics (IB)"
      description: |
        Return IB acquisition and trading performance grouped by one or two requested dimensions, such as date and campaign. The report combines link activity, registrations, trading volume, clients, and reward-related measures for revenue-share analysis.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Provide no more than two `group_by` dimensions.
        - Use `limit` and `offset` together to paginate the result set.
        - Keep the same filter set and ordering while retrieving additional pages.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: getIbPerformanceReport
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: group_by
        required: true
        in: query
        description: 'One or two grouping dimensions. Possible values: day, week, month, year, country, campaign_title, partner_code, referrer_domain, track1, track2, track3, track4, track5, utm_source, utm_medium, utm_campaign, utm_term, utm_content'
        style: form
        explode: false
        schema:
          type: array
          minItems: 1
          maxItems: 2
          items:
            type: string
            enum:
            - day
            - week
            - month
            - year
            - country
            - campaign_title
            - partner_code
            - referrer_domain
            - track1
            - track2
            - track3
            - track4
            - track5
            - utm_source
            - utm_medium
            - utm_campaign
            - utm_term
            - utm_content
      - name: link_clicked_from
        required: false
        in: query
        description: "Earliest partner-link click date to include."
        schema:
          type: string
          format: date
      - name: link_clicked_to
        required: false
        in: query
        description: "Latest partner-link click date to include."
        schema:
          type: string
          format: date
      - name: country
        required: false
        in: query
        description: "Return only rows associated with the specified client countries."
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: partner_code
        required: false
        in: query
        description: "Return only rows attributed through the specified partner link codes."
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: campaign_title
        required: false
        in: query
        description: "Return only rows associated with the specified campaign title."
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: ordering
        required: false
        in: query
        description: 'ordering, Comma-separated list without spaces. Supported field names: day, week, month, year, country, campaign_title, partner_code, referrer_domain, track1, track2, track3, track4, track5, utm_source, utm_medium, utm_campaign, utm_term, utm_content, click_count, registration_count, kyc_passed, first_deposit_count, trade_starting_trial_count, trade_starting_real_count, volume_mln_usd, reward_usd, volume_lots'
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - group_fields
                      - click_count
                      - registration_count
                      - kyc_passed
                      - first_deposit_count
                      - trade_starting_trial_count
                      - trade_starting_real_count
                      - volume_mln_usd
                      - volume_lots
                      - reward_usd
                      properties:
                        group_fields:
                          type: array
                          items:
                            type: object
                            additionalProperties: true
                          description: Grouping values for this row, in the requested grouping order. Each object uses a requested group_by dimension as its key.
                          example:
                          - day: '2026-07-30'
                          - country: CY
                        click_count:
                          type: integer
                          example: 1
                          description: number of clicks
                        registration_count:
                          type: integer
                          example: 1
                          description: number of registrations
                        kyc_passed:
                          type: integer
                          example: 1
                          description: number of kyc events passed
                        first_deposit_count:
                          type: integer
                          example: 1
                          description: number of first deposits
                        trade_starting_trial_count:
                          type: integer
                          example: 1
                          description: number of clients started trading using trial (demo) accounts
                        trade_starting_real_count:
                          type: integer
                          example: 1
                          description: number of clients started trading
                        volume_mln_usd:
                          type: number
                          example: 123.45
                          description: volume traded by client in mln usd
                        volume_lots:
                          type: number
                          example: 123.45
                          description: volume traded by client in lots
                        reward_usd:
                          type: number
                          example: 123.45
                          description: reward amount in usd
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - click_count
                    - registration_count
                    - kyc_passed
                    - first_deposit_count
                    - deposit_usd
                    - trade_starting_real_count
                    - trade_starting_trial_count
                    - volume_mln_usd
                    - volume_lots
                    - reward_usd
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: total records number
                      click_count:
                        type: integer
                        example: 1
                        description: total clicks number
                      registration_count:
                        type: integer
                        example: 1
                        description: total registrations number
                      kyc_passed:
                        type: integer
                        example: 1
                        description: number of kyc events passed
                      first_deposit_count:
                        type: integer
                        example: 1
                        description: total of first deposits
                      deposit_usd:
                        type: integer
                        example: 1
                        description: total deposits amount in usd
                      trade_starting_real_count:
                        type: integer
                        example: 1
                        description: total number of clients started trading
                      trade_starting_trial_count:
                        type: integer
                        example: 1
                        description: number of clients started trading using demo accounts
                      volume_mln_usd:
                        type: number
                        example: 123.45
                        description: total volume traded in mln usd
                      volume_lots:
                        type: number
                        example: 123.45
                        description: Trading volume in lots.
                      reward_usd:
                        type: number
                        example: 123.45
                        description: total reward in usd
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/orders":
    get:
      tags:
      - Reports
      summary: "Get client transactions"
      description: |
        Return closed client-order rows used in partner reward reporting for the requested reward-date range. The `order_id` filter accepts only the numeric order number, while each response row returns `order_id` as `<server_code>:<order_number>`; extract the part after `:` before filtering by a returned value.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        - Keep the same filter set and ordering while retrieving additional pages.
        - `date_to` must be no more than 32 days after `date_from`.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listOrderReports
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: client_account
        required: false
        in: query
        description: filter, client account number
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: date_from
        required: true
        in: query
        description: filter, reward date from
        schema:
          type: string
          format: date
      - name: date_to
        required: true
        in: query
        description: filter, reward date to
        schema:
          type: string
          format: date
      - name: order_id
        required: false
        in: query
        description: Raw numeric trading order number to filter by.
        schema:
          type: integer
        example: 160918854
      - name: ordering
        required: false
        in: query
        description: 'ordering, Comma-separated list without spaces. Supported field names: symbol, open_spread, volume_lots, volume_mln_usd, date, close_date, open_date, client_account, reward, reward_usd'
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - order_id
                      - symbol
                      - formula_code
                      - volume_lots
                      - volume_mln_usd
                      - reward_usd
                      - reward
                      - currency
                      - open_spread
                      - close_spread
                      - open_date
                      - close_date
                      - client_account_type
                      - avg_spread
                      - date
                      - partner_account
                      - client_account
                      properties:
                        symbol:
                          type: string
                          description: client order symbol
                        formula_code:
                          type: string
                          description: 'partner reward formula code, can be one of the following: formula_forex, formula_classic, formula_classic_v2 (formula for orders with closing date starting from 22.12.17), formula_cfd, formula_ecn, null (if impossible to determine the formula - old orders)'
                        volume_lots:
                          type: number
                          example: 123.45
                          description: volume traded by client in lots
                        volume_mln_usd:
                          type: number
                          example: 123.45
                          description: volume traded by client in mln usd
                        reward_usd:
                          type: number
                          example: 123.45
                          description: reward amount in usd
                        reward:
                          type: number
                          example: 123.45
                          description: reward amount in partner account currency
                        currency:
                          type: string
                          description: partner account currency
                        open_spread:
                          type: [number, 'null']
                          example: 123.45
                          description: spread of opening
                        close_spread:
                          type: [number, 'null']
                          example: 123.45
                          description: spread of closing
                        open_date:
                          type: [string, 'null']
                          example: '2026-07-30T10:30:00Z'
                          description: client order opening date
                          format: date-time
                        close_date:
                          type: string
                          example: '2026-07-30T10:30:00Z'
                          description: client order closing date
                          format: date-time
                        client_account_type:
                          type: string
                          description: client account type
                        avg_spread:
                          type: [number, 'null']
                          example: 123.45
                          description: average spread
                        date:
                          type: string
                          description: date of the reward credit
                          format: date
                        partner_account:
                          type: string
                          description: partner account number
                        client_account:
                          type: string
                          description: client account number
                        order_id:
                          type: string
                          pattern: "^[^:]+:[0-9]+$"
                          example: real_account:160918854
                          description: Composite order identifier returned by this report in `<server_code>:<order_number>` format. To use this value in the `order_id` query filter, send only the numeric part
                            after `:`.
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - client_account_type
                    - count
                    - reward_usd
                    - volume_lots
                    - volume_mln_usd
                    - currency
                    properties:
                      client_account_type:
                        type: array
                        description: Client trading-account types represented in the result totals.
                        items:
                          type: string
                        example:
                        - standard
                      count:
                        type: integer
                        example: 1
                        description: amount of transactions on specific date
                      reward_usd:
                        type: number
                        example: 123.45
                        description: total amount of reward in usd on specific date
                      volume_lots:
                        type: number
                        example: 123.45
                        description: total amount of client lots on specific date
                      volume_mln_usd:
                        type: number
                        example: 123.45
                        description: Trading volume in millions of USD.
                      currency:
                        type: array
                        description: Currencies represented in the result totals.
                        items:
                          type: string
                        example:
                        - USD
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/orders/pending":
    get:
      tags:
      - Reports
      summary: "Get transactions pending payment"
      description: |
        Return aggregated client orders that are still pending reward processing, grouped by client account and account type. Counts and volume totals describe pending report input, not credited reward.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rules:
        - The report includes pending orders created since the start of the current UTC day.
        - Use `limit` and `offset` together to paginate the result set.
        - Keep the same filter set and ordering while retrieving additional pages.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: listPendingOrderReports
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      parameters:
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 100
          example: 100
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: client_account
        required: false
        in: query
        description: "Return only rows for the specified client trading account numbers."
        style: form
        explode: false
        schema:
          type: array
          items:
            type: string
      - name: ordering
        required: false
        in: query
        description: 'ordering, Comma-separated list without spaces. Supported field names: client_account, count_orders, volume_lots, volume_mln_usd'
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - client_account
                      - client_account_type
                      - count_orders
                      - volume_lots
                      - volume_mln_usd
                      - currency
                      properties:
                        client_account:
                          type: string
                          description: Client trading account number.
                        client_account_type:
                          type: string
                          description: Client trading account type.
                        count_orders:
                          type: integer
                          example: 1
                          description: Number of orders included in the aggregate.
                        volume_lots:
                          type: number
                          example: 123.45
                          description: volume traded by specific client in lots
                        volume_mln_usd:
                          type: number
                          example: 123.45
                          description: volume traded by specific client in mln usd
                        currency:
                          type: string
                          description: partner account currency
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - count_orders
                    - volume_lots
                    - volume_mln_usd
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: number of client accounts
                      count_orders:
                        type: integer
                        example: 1
                        description: number of client orders
                      volume_lots:
                        type: number
                        example: 123.45
                        description: volume or orders in lots on specific date
                      volume_mln_usd:
                        type: number
                        example: 123.45
                        description: volume in mln usd on specific date
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/progress-reward":
    get:
      tags:
      - Reports
      summary: "Get progress rewards list"
      description: |
        List progress-reward compensation records, including the qualification period, tier movement, compensation amount, and commission percentages by account category. Use the compensation identifier to request its order-level calculation details.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Runtime restrictions:
        - The partner associated with the API key must be known to the progress-reward service. Otherwise, the operation returns `NotFound`.
        
        Rules:
        - The response includes compensation records with a recorded payment status update, including rejected payments. The presence of a record or payment_date does not confirm a successful payout.
        - Records are returned in descending payment-date order. This operation does not support pagination or filters.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: listProgressRewardReports
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - compensation_id
                      - payment_date
                      - compensation_period_start
                      - compensation_period_end
                      - old_tier_group_id
                      - new_tier_group_id
                      - compensation_amount
                      - commission_percentage
                      properties:
                        compensation_id:
                          type: integer
                          example: 1
                          description: Progress-reward compensation identifier.
                        payment_date:
                          type: string
                          example: '2026-07-30T10:30:00Z'
                          format: date-time
                          description: Timestamp of the payment status update associated with this compensation record. It does not by itself confirm a successful payout.
                        compensation_period_start:
                          type: string
                          example: '2026-07-30T10:30:00Z'
                          format: date-time
                          description: Start date of the progress-reward compensation period.
                        compensation_period_end:
                          type: string
                          example: '2026-07-30T10:30:00Z'
                          format: date-time
                          description: End date of the progress-reward compensation period.
                        old_tier_group_id:
                          type: integer
                          example: 1
                          description: Tier group identifier before qualification.
                        new_tier_group_id:
                          type: integer
                          example: 1
                          description: Tier group identifier after qualification.
                        compensation_amount:
                          type: number
                          example: 123.45
                          description: Progress-reward compensation amount.
                        commission_percentage:
                          type: object
                          description: Commission percentages by account category. Each category contains the percentages for the old and new tiers.
                          additionalProperties:
                            type: object
                            required:
                            - old_tier
                            - new_tier
                            properties:
                              old_tier:
                                type: number
                                description: Commission percentage for the old tier.
                              new_tier:
                                type: number
                                description: Commission percentage for the new tier.
                          example:
                            pro:
                              old_tier: 17
                              new_tier: 18
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - ab_test_enabled
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: Total number of matching records.
                      ab_test_enabled:
                        type: boolean
                        example: true
                        description: Whether the progress-reward experiment is enabled for the partner.
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/reports/progress-reward/{compensation_id}/detailed":
    get:
      tags:
      - Reports
      summary: "Get progress reward calculation details"
      description: |
        Return order-level calculation rows for one progress-reward compensation record. Rows show the original and adjusted reward rates and the resulting progress-reward amount.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Runtime restrictions:
        - `compensation_id` must have reward-order rows associated with the partner represented by the API key. Otherwise, the operation returns `NotFound`.
        
        Rules:
        - Use `limit` and `offset` together to paginate the result set.
        - Keep the same filter set and ordering while retrieving additional pages.
        - Only one sort field is applied. Supported fields are `progress_reward_amount_usd` and `reward_date`; prefix the field with `-` for descending order.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - This read operation can be retried. Results may change as report data is updated. Keep the same filters and ordering when reading additional pages, where pagination is supported.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
        - `NotFound`
      operationId: getProgressRewardDetails
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      - NotFound
      parameters:
      - name: compensation_id
        required: true
        in: path
        description: "Progress-reward compensation identifier returned by the progress reward report."
        schema:
          type: integer
      - name: limit
        required: false
        in: query
        description: Maximum number of items to return.
        schema:
          type: integer
          default: 20
          example: 20
          minimum: 0
          maximum: 1000
      - name: offset
        required: false
        in: query
        description: Number of items to skip before returning results.
        schema:
          type: integer
          default: 0
          example: 0
          minimum: 0
      - name: ordering
        required: false
        in: query
        description: 'Optional single sort field: progress_reward_amount_usd or reward_date. Prefix the field with - for descending order.'
        schema:
          type: string
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                type: object
                required:
                - data
                - totals
                properties:
                  data:
                    type: array
                    items:
                      type: object
                      required:
                      - id
                      - client_account
                      - reward_date
                      - account_type
                      - order_id
                      - progress_reward_amount_usd
                      - initial_reward_usd
                      - initial_reward_size
                      - old_reward_size
                      - new_reward_size
                      properties:
                        id:
                          type: integer
                          example: 1
                          description: Record identifier.
                        client_account:
                          type: string
                          description: Client trading account number.
                        reward_date:
                          type: string
                          example: '2026-07-30T10:30:00Z'
                          format: date-time
                          description: Date associated with the reward calculation.
                        account_type:
                          type: string
                          description: Trading account type.
                        order_id:
                          type: integer
                          example: 1
                          description: Trading order identifier.
                        progress_reward_amount_usd:
                          type: number
                          example: 123.45
                          description: Additional progress-reward amount in USD.
                        initial_reward_usd:
                          type: number
                          example: 123.45
                          description: Original reward amount in USD before progress compensation.
                        initial_reward_size:
                          type: number
                          example: 123.45
                          description: Original reward rate used for the order.
                        old_reward_size:
                          type: number
                          example: 123.45
                          description: Reward rate before the tier change.
                        new_reward_size:
                          type: number
                          example: 123.45
                          description: Reward rate after the tier change.
                    description: Rows returned for this page.
                  totals:
                    type: object
                    required:
                    - count
                    - progress_reward_amount_usd
                    - progress_reward_period_start
                    - progress_reward_period_end
                    properties:
                      count:
                        type: integer
                        example: 1
                        description: Total number of matching records.
                      progress_reward_amount_usd:
                        type: number
                        example: 123.45
                        description: Additional progress-reward amount in USD.
                      progress_reward_period_start:
                        type: string
                        example: '2026-07-30T10:30:00Z'
                        format: date-time
                        description: Start date of the progress-reward period.
                      progress_reward_period_end:
                        type: string
                        example: '2026-07-30T10:30:00Z'
                        format: date-time
                        description: End date of the progress-reward period.
                    description: Aggregate values for the complete filtered result.
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '404':
          "$ref": "#/components/responses/NotFound"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
  "/v1/partnership/partner/summary":
    get:
      tags:
      - Partner
      summary: "Get partner summary"
      description: |
        Return the partner profile summary, including identity, entity, country, accounts, reward and equity totals, client count, permissions, reward schemas, and default link. Use it as the starting point for partner-level integrations.
        
        Required scopes:
        - read: `partnership.all:read` or `partnership.all`.
        
        Rate limits:
        - This operation counts toward the shared limit of **600 requests per 60 seconds per partner**, across all of the partner's API keys and all Partnership API operations.
        
        Consistency and recovery notes:
        - For temporary errors, retry the request with backoff and fresh authentication headers. Honor `Retry-After` when returned. For authentication or access errors, correct the cause before retrying. See [Troubleshooting](/partnership/guides/troubleshooting) for code-specific actions.
        
        Possible errors:
        - `Throttled`
        - `ServiceTransportError`
        - `Error`
        - `AuthenticationFailed`
        - `PermissionDenied`
        - `ValidationError`
      operationId: getPartnerSummary
      x-public-error-codes:
      - Throttled
      - ServiceTransportError
      - Error
      - AuthenticationFailed
      - PermissionDenied
      - ValidationError
      responses:
        '200':
          description: Successful response.
          content:
            application/json:
              schema:
                "$ref": "#/components/schemas/PartnerSummary"
        '400':
          "$ref": "#/components/responses/BadRequest"
        '401':
          "$ref": "#/components/responses/AuthorizationFailed"
        '403':
          "$ref": "#/components/responses/Forbidden"
        '429':
          "$ref": "#/components/responses/TooManyRequests"
        '504':
          "$ref": "#/components/responses/GatewayTimeout"
        '500':
          "$ref": "#/components/responses/InternalServerError"
        '502':
          "$ref": "#/components/responses/BadGateway"
        '503':
          "$ref": "#/components/responses/ServiceUnavailable"
components:
  securitySchemes:
    ExnApiKeyAuth:
      type: apiKey
      in: header
      name: EXN-API-KEY
      description: |
        API key identifier used by signed requests.

        This value must match the `api_key` field inside the signed `EXN-DATA` payload.
        An unknown, expired, revoked, or source-IP-restricted API key is returned as numeric code `1000` with `error_message: AUTH_INVALID_API_KEY`.
        A mismatch between this header and the `api_key` value in `EXN-DATA` is a malformed signed request and is returned as numeric code `3001` with `error_message: REQUEST_INVALID_PARAMETERS`.
    ExnTimestampAuth:
      type: apiKey
      in: header
      name: EXN-TIMESTAMP
      description: |
        Unix timestamp in milliseconds used by signed requests.

        This value must match the `timestamp` field inside the signed `EXN-DATA` payload.
        Clients should generate a fresh timestamp and signature for every request.
        Requests outside the accepted server time window are rejected.
    ExnDataAuth:
      type: apiKey
      in: header
      name: EXN-DATA
      description: |
        Base64url-encoded signed data payload, without `=` padding.

        The decoded payload is a JSON object with the following fields:
        - `api_key`: same value as `EXN-API-KEY`
        - `idempotency_key`: reserved signing field; use an empty string for the current Partnership API
        - `timestamp`: same value as `EXN-TIMESTAMP`
        - `sign_version`: same value as `EXN-SIGN-VERSION`
        - `method`: uppercase HTTP method, for example `POST`
        - `path`: request path with query string exactly as sent by the client
        - `body_hash`: SHA-256 hash of the request body, base64url-encoded without padding
    ExnSignatureAuth:
      type: apiKey
      in: header
      name: EXN-SIGN
      description: |
        Ed25519 signature for the decoded `EXN-DATA` payload, encoded as base64url without `=` padding.

        Invalid signatures are returned as numeric code `1001` with `error_message: AUTH_INVALID_SIGNATURE`.
    ExnSignVersionAuth:
      type: apiKey
      in: header
      name: EXN-SIGN-VERSION
      description: |
        Signature protocol version.

        The only supported value is `1`. This value must match the `sign_version` field inside `EXN-DATA`.
  responses:
    BadRequest:
      description: Bad request or validation error. The response uses either the numeric
        request-processing error response or the Partnership string-code error response.
      content:
        application/json:
          schema:
            "$ref": "#/components/schemas/BadRequestErrorResponse"
          examples:
            request_processing_invalid_parameters:
              value:
                code: 3001
                error_message: REQUEST_INVALID_PARAMETERS
                description: Exn-Api-Key header is required
            request_invalid_parameters:
              value:
                code: ValidationError
                message: Invalid input.
    AuthorizationFailed:
      description: Authentication failed. Authentication processing errors use numeric
        codes; a Partnership operation authentication error uses a string code.
      content:
        application/json:
          schema:
            "$ref": "#/components/schemas/AuthorizationFailedErrorResponse"
          examples:
            request_processing_invalid_signature:
              value:
                code: 1001
                error_message: AUTH_INVALID_SIGNATURE
                description: signature verification failed
            auth_invalid_api_key:
              value:
                code: AuthenticationFailed
                message: Authentication failed.
    Forbidden:
      description: Operation is not permitted for the authenticated API key, partner, or operation scope.
      content:
        application/json:
          schema:
            "$ref": "#/components/schemas/ForbiddenErrorResponse"
          examples:
            request_processing_forbidden:
              value:
                code: 1002
                error_message: AUTH_FORBIDDEN
                description: insufficient scope
            auth_permission_denied:
              value:
                code: PermissionDenied
                message: You do not have permission to perform this operation.
    NotFound:
      description: Requested resource was not found or is not visible to the authenticated
        partner.
      content:
        application/json:
          schema:
            "$ref": "#/components/schemas/NotFoundErrorResponse"
          examples:
            resource_not_found:
              value:
                code: NotFound
                message: The requested resource was not found.
    TooManyRequests:
      description: Rate limit exceeded.
      headers:
        Retry-After:
          description: Seconds to wait before retrying when the API provides a throttle
            wait time.
          schema:
            type: integer
            minimum: 0
      content:
        application/json:
          schema:
            "$ref": "#/components/schemas/TooManyRequestsErrorResponse"
          examples:
            request_processing_auth_rate_limit:
              value:
                code: 1003
                error_message: AUTH_RATE_LIMIT
                retry_after: '2026-09-22T12:00:00Z'
                description: rate limit exceeded. you can retry after the time in retry_after
            system_rate_limit:
              value:
                code: Throttled
                message: Too many requests.
    GatewayTimeout:
      description: A service required by the Partnership operation could not be reached
        or timed out.
      content:
        application/json:
          schema:
            "$ref": "#/components/schemas/GatewayTimeoutErrorResponse"
          examples:
            system_temporary_unavailable:
              value:
                code: ServiceTransportError
                message: The service is temporarily unavailable.
    InternalServerError:
      description: The API or a service required by the operation could not complete the
        request.
      content:
        application/json:
          schema:
            "$ref": "#/components/schemas/InternalServerErrorResponse"
          examples:
            request_processing_internal_error:
              value:
                code: 3
                error_message: SYSTEM_INTERNAL_ERROR
                description: internal server error. try again later or contact support
                  in your Personal Area
            dependency_error:
              value:
                code: Error
                message: The request could not be completed.
    BadGateway:
      description: The API could not complete the request to the Partnership service.
      content:
        application/json:
          schema:
            "$ref": "#/components/schemas/BadGatewayErrorResponse"
          examples:
            request_processing_service_failure:
              value:
                code: 1
                error_message: SYSTEM_BAD_GATEWAY
    ServiceUnavailable:
      description: A required service is temporarily unavailable or the request deadline
        was exceeded.
      content:
        application/json:
          schema:
            "$ref": "#/components/schemas/ServiceUnavailableErrorResponse"
          examples:
            request_processing_temporary_unavailable:
              value:
                code: 2
                error_message: SYSTEM_TEMPORARY_UNAVAILABLE
                description: service temporarily unavailable
    CampaignUpdateBadRequest:
      description: Invalid campaign or campaign-link request, including the conflicts
        and limits declared by the operation. The response uses the numeric request-processing
        or Partnership string-code envelope.
      content:
        application/json:
          schema:
            "$ref": "#/components/schemas/CampaignUpdateBadRequestErrorResponse"
          examples:
            request_processing_invalid_parameters:
              value:
                code: 3001
                error_message: REQUEST_INVALID_PARAMETERS
                description: Exn-Api-Key header is required
            request_invalid_parameters:
              value:
                code: ValidationError
                message: Invalid input.
            campaign_value_not_unique:
              value:
                code: NotUnique
                message: Not unique.
    CampaignCreateBadRequest:
      description: Invalid campaign or campaign-link request, including the conflicts
        and limits declared by the operation. The response uses the numeric request-processing
        or Partnership string-code envelope.
      content:
        application/json:
          schema:
            "$ref": "#/components/schemas/CampaignCreateBadRequestErrorResponse"
          examples:
            request_processing_invalid_parameters:
              value:
                code: 3001
                error_message: REQUEST_INVALID_PARAMETERS
                description: Exn-Api-Key header is required
            request_invalid_parameters:
              value:
                code: ValidationError
                message: Invalid input.
            campaign_value_not_unique:
              value:
                code: NotUnique
                message: Not unique.
            campaign_limit_reached:
              value:
                code: ManyItems
                message: Many items.
  schemas:
    ExdPartnerWallet:
      type: object
      required: [current_balance, income_balance, service_enabled, currency]
      properties:
        current_balance:
          allOf:
          - "$ref": "#/components/schemas/DecimalString"
          description: Current EXD balance in the partner wallet.
        income_balance:
          allOf:
          - "$ref": "#/components/schemas/DecimalString"
          description: Total incoming EXD credited to the partner wallet.
        service_enabled:
          type: boolean
          description: Whether EXD transfers are enabled for the partner.
          example: true
        currency:
          type: string
          enum: [EXD]
          description: Currency of both balance fields.
    ExdClientTransferRequest:
      type: object
      required: [operation_uid, partner_uid, client_uids, amount]
      properties:
        operation_uid:
          type: string
          format: uuid
          description: Unique identifier for this transfer. Reuse it only when retrying the same transfer.
          example: 7b2d42f3-d597-40bc-b102-50359bad543a
        partner_uid:
          type: string
          format: uuid
          description: UID of the partner associated with your API key.
          example: 123e4567-e89b-12d3-a456-426614174000
        client_uids:
          type: array
          minItems: 1
          maxItems: 100
          uniqueItems: true
          description: UIDs of eligible referred clients who will receive EXD.
          items:
            type: string
            format: uuid
          example: [123e4567-e89b-12d3-a456-426614174001, 123e4567-e89b-12d3-a456-426614174002]
        amount:
          type: [string, number]
          description: EXD amount per recipient. Send a decimal string or a JSON number greater than zero, with at most two decimal places.
          pattern: '^(?=.*[1-9])[0-9]+(\.[0-9]{1,2})?$'
          exclusiveMinimum: 0
          multipleOf: 0.01
          example: '10.00'
        currency:
          type: string
          enum: [EXD]
          default: EXD
          description: Currency of the transfer.
    ExdClientTransferOperation:
      type: object
      required: [idempotency_key, partner_uid, operation_type, total_amount, status, created, updated]
      properties:
        idempotency_key:
          type: string
          format: uuid
          description: The `operation_uid` from the request.
          example: 7b2d42f3-d597-40bc-b102-50359bad543a
        partner_uid:
          type: string
          format: uuid
          description: UID of the partner who initiated the transfer.
          example: 123e4567-e89b-12d3-a456-426614174000
        operation_type:
          type: string
          enum: [CLIENT]
          description: Transfer to referred clients.
        total_amount:
          type: string
          description: Total EXD amount requested across all recipients, including any transfers that later fail.
          example: '20.00'
        status:
          type: string
          enum: [PENDING, SUCCESS, PARTIAL_SUCCESS, ERROR]
          description: Current processing status of the transfer operation.
          example: PENDING
        created:
          type: string
          format: date-time
          description: When the operation was created.
          example: '2026-11-20T10:00:00Z'
        updated:
          type: string
          format: date-time
          description: When the operation was last updated.
          example: '2026-11-20T10:00:00Z'
    RebateGroup:
      type: object
      required:
        - id
        - partner_uid
        - group_title
        - group_type
        - clients_count
        - rebate_percent
        - created
        - is_default
        - rebate_size
        - rebate_period
        - rebate_period_value
        - rebate_period_start
        - rebate_period_end
        - link_code
      properties:
        id:
          type: integer
          example: 1
          description: group id
        partner_uid:
          type: string
          description: Stable partner identifier.
        group_title:
          type: string
          description: group title
        group_type:
          type: string
          description: group type
        clients_count:
          type:
            - integer
            - 'null'
          example: 1
          description: number of clients in group
          examples:
            - 1
            - null
        rebate_percent:
          type:
            - number
            - 'null'
          example: 123.45
          description: group rebate percentage
          examples:
            - 123.45
            - null
        created:
          type: string
          example: '2026-07-30T10:30:00Z'
          format: date-time
          description: Date and time when the record was created.
        is_default:
          type: boolean
          example: true
          description: is default group
        rebate_size:
          type: object
          required:
            - min
            - max
          properties:
            min:
              type: number
              example: 123.45
              description: Minimum allowed value.
            max:
              type: number
              example: 123.45
              description: Maximum allowed value.
          description: Allowed rebate percentage range for this client or group.
        rebate_period:
          type: string
          description: rebate period type
        rebate_period_value:
          type:
            - integer
            - 'null'
          example: 1
          description: start day for period
          examples:
            - 1
            - null
        rebate_period_start:
          type:
            - string
            - 'null'
          description: current rebate payment period start date
          examples:
            - null
        rebate_period_end:
          type:
            - string
            - 'null'
          description: current rebate payment period end date
          examples:
            - null
        link_code:
          type:
            - string
            - 'null'
          description: link code related to group
          examples:
            - null
    RebateGroupUpdate:
      type: object
      required:
        - id
        - partner_uid
        - group_title
        - group_type
        - clients_count
        - rebate_percent
        - created
        - is_default
        - rebate_size
        - rebate_period
        - rebate_period_value
        - rebate_period_start
        - rebate_period_end
        - link_code
        - need_approve
      properties:
        id:
          type: integer
          example: 1
          description: group id
        partner_uid:
          type: string
          description: Stable partner identifier.
        group_title:
          type: string
          description: group title
        group_type:
          type: string
          description: group type
        clients_count:
          type:
            - integer
            - 'null'
          example: 1
          description: number of clients in group
          examples:
            - 1
            - null
        rebate_percent:
          type:
            - number
            - 'null'
          example: 123.45
          description: group rebate percentage
          examples:
            - 123.45
            - null
        created:
          type: string
          example: '2026-07-30T10:30:00Z'
          format: date-time
          description: Date and time when the record was created.
        is_default:
          type: boolean
          example: true
          description: is default group
        rebate_size:
          type: object
          required:
            - min
            - max
          properties:
            min:
              type: number
              example: 123.45
              description: Minimum allowed value.
            max:
              type: number
              example: 123.45
              description: Maximum allowed value.
          description: Allowed rebate percentage range for this client or group.
        rebate_period:
          type: string
          description: rebate period type
        rebate_period_value:
          type:
            - integer
            - 'null'
          example: 1
          description: start day for period
          examples:
            - 1
            - null
        rebate_period_start:
          type:
            - string
            - 'null'
          description: current rebate payment period start date
          examples:
            - null
        rebate_period_end:
          type:
            - string
            - 'null'
          description: current rebate payment period end date
          examples:
            - null
        link_code:
          type:
            - string
            - 'null'
          description: link code related to group
          examples:
            - null
        need_approve:
          type: boolean
          description: Whether the group change needs separate approval.
    RebateRule:
      type: object
      required:
        - id
        - group_id
        - name
        - is_default
        - is_active
        - priority
        - rebate_size
        - account_types
        - min_reward_tv_usd
        - max_reward_tv_usd
        - min_reward_tv_lots
        - max_reward_tv_lots
        - created
        - updated
      properties:
        id:
          type: integer
          example: 1
          description: rule id
        group_id:
          type: integer
          example: 1
          description: group id
        name:
          type: string
          description: rule name
        is_default:
          type: boolean
          example: true
          description: Whether this is the fallback rule applied when no non-default rule matches.
        is_active:
          type: boolean
          example: true
          description: is active rule
        priority:
          type:
            - integer
            - 'null'
          example: 1
          description: Evaluation order for a non-default rule. Lower values are evaluated first.
          examples:
            - 1
            - null
        rebate_size:
          type: number
          example: 123.45
          description: rebate size
        account_types:
          type:
            - array
            - 'null'
          items:
            type: string
          description: account types
        min_reward_tv_usd:
          type:
            - number
            - 'null'
          example: 123.45
          description: min reward tv usd
          examples:
            - 123.45
            - null
        max_reward_tv_usd:
          type:
            - number
            - 'null'
          example: 123.45
          description: max reward tv usd
          examples:
            - 123.45
            - null
        min_reward_tv_lots:
          type:
            - number
            - 'null'
          example: 123.45
          description: min reward tv lots
          examples:
            - 123.45
            - null
        max_reward_tv_lots:
          type:
            - number
            - 'null'
          example: 123.45
          description: max reward tv lots
          examples:
            - 123.45
            - null
        created:
          type: string
          example: '2026-07-30T10:30:00Z'
          format: date-time
          description: Date and time when the record was created.
        updated:
          type: string
          example: '2026-07-30T10:30:00Z'
          format: date-time
          description: Date and time when the record was last updated.
    BadRequestErrorResponse:
      description: Error response for HTTP 400. Only the listed error codes are permitted.
      oneOf:
      - type: object
        description: Numeric error response. Use `code` and `error_message` to identify the error.
        additionalProperties: false
        required:
        - code
        - error_message
        properties:
          code:
            type: integer
            description: Numeric error code. Use it together with `error_message` and
              the HTTP status.
            enum:
            - 3001
          error_message:
            type: string
            description: Stable error name corresponding to the numeric code.
            enum:
            - REQUEST_INVALID_PARAMETERS
          retry_after:
            type: string
            format: date-time
            description: Time after which the request may be retried, when supplied for
              a rate-limit error.
          description:
            type: string
            description: Additional information about the error. Do not rely on its exact wording.
        title: Request validation error
      - type: object
        description: Partnership error response. Use `code` and the HTTP status to identify the error; `message` and `details` provide additional context.
        additionalProperties: false
        required:
        - code
        - message
        properties:
          code:
            type: string
            description: Partnership error code. Use it with the HTTP status to identify the error.
            enum:
            - ValidationError
          message:
            type: string
            description: Human-readable explanation of the error. Do not rely on its exact wording.
          details:
            description: Additional information about the error. For validation errors, structured details may identify the request field.
            oneOf:
            - type: array
              items:
                "$ref": "#/components/schemas/ErrorDetail"
            - type: object
              additionalProperties: true
            - type: string
        title: Partnership validation error
    AuthorizationFailedErrorResponse:
      description: Error response for HTTP 401. Only the listed error codes are permitted.
      oneOf:
      - type: object
        description: Numeric error response. Use `code` and `error_message` to identify the error.
        additionalProperties: false
        required:
        - code
        - error_message
        properties:
          code:
            type: integer
            description: Numeric error code. Use it together with `error_message` and
              the HTTP status.
            enum:
            - 1000
          error_message:
            type: string
            description: Stable error name corresponding to the numeric code.
            enum:
            - AUTH_INVALID_API_KEY
          retry_after:
            type: string
            format: date-time
            description: Time after which the request may be retried, when supplied for
              a rate-limit error.
          description:
            type: string
            description: Additional information about the error. Do not rely on its exact wording.
        title: API key error
      - type: object
        description: Numeric error response. Use `code` and `error_message` to identify the error.
        additionalProperties: false
        required:
        - code
        - error_message
        properties:
          code:
            type: integer
            description: Numeric error code. Use it together with `error_message` and
              the HTTP status.
            enum:
            - 1001
          error_message:
            type: string
            description: Stable error name corresponding to the numeric code.
            enum:
            - AUTH_INVALID_SIGNATURE
          retry_after:
            type: string
            format: date-time
            description: Time after which the request may be retried, when supplied for
              a rate-limit error.
          description:
            type: string
            description: Additional information about the error. Do not rely on its exact wording.
        title: Signature error
      - type: object
        description: Partnership error response. Use `code` and the HTTP status to identify the error; `message` and `details` provide additional context.
        additionalProperties: false
        required:
        - code
        - message
        properties:
          code:
            type: string
            description: Partnership error code. Use it with the HTTP status to identify the error.
            enum:
            - AuthenticationFailed
          message:
            type: string
            description: Human-readable explanation of the error. Do not rely on its exact wording.
          details:
            description: Additional information about the error. For validation errors, structured details may identify the request field.
            oneOf:
            - type: array
              items:
                "$ref": "#/components/schemas/ErrorDetail"
            - type: object
              additionalProperties: true
            - type: string
        title: Partnership authentication error
    ForbiddenErrorResponse:
      description: Error response for HTTP 403. Only the listed error codes are permitted.
      oneOf:
      - type: object
        description: Numeric error response. Use `code` and `error_message` to identify the error.
        additionalProperties: false
        required:
        - code
        - error_message
        properties:
          code:
            type: integer
            description: Numeric error code. Use it together with `error_message` and
              the HTTP status.
            enum:
            - 1002
          error_message:
            type: string
            description: Stable error name corresponding to the numeric code.
            enum:
            - AUTH_FORBIDDEN
          retry_after:
            type: string
            format: date-time
            description: Time after which the request may be retried, when supplied for
              a rate-limit error.
          description:
            type: string
            description: Additional information about the error. Do not rely on its exact wording.
        title: Access error
      - type: object
        description: Partnership error response. Use `code` and the HTTP status to identify the error; `message` and `details` provide additional context.
        additionalProperties: false
        required:
        - code
        - message
        properties:
          code:
            type: string
            description: Partnership error code. Use it with the HTTP status to identify the error.
            enum:
            - PermissionDenied
          message:
            type: string
            description: Human-readable explanation of the error. Do not rely on its exact wording.
          details:
            description: Additional information about the error. For validation errors, structured details may identify the request field.
            oneOf:
            - type: array
              items:
                "$ref": "#/components/schemas/ErrorDetail"
            - type: object
              additionalProperties: true
            - type: string
        title: Partnership access error
    NotFoundErrorResponse:
      type: object
      description: Error response for HTTP 404. Only the listed error codes are permitted.
        Partnership error response. Use `code` and the HTTP status to identify the error; `message` and `details` provide additional context.
      additionalProperties: false
      required:
      - code
      - message
      properties:
        code:
          type: string
          description: Partnership error code. Use it with the HTTP status to identify the error.
          enum:
          - NotFound
        message:
          type: string
          description: Human-readable explanation of the error. Do not rely on its exact wording.
        details:
          description: Additional information about the error. For validation errors, structured details may identify the request field.
          oneOf:
          - type: array
            items:
              "$ref": "#/components/schemas/ErrorDetail"
          - type: object
            additionalProperties: true
          - type: string
      title: Resource not found
    TooManyRequestsErrorResponse:
      description: Error response for HTTP 429. Only the listed error codes are permitted.
      oneOf:
      - type: object
        description: Numeric error response. Use `code` and `error_message` to identify the error.
        additionalProperties: false
        required:
        - code
        - error_message
        properties:
          code:
            type: integer
            description: Numeric error code. Use it together with `error_message` and
              the HTTP status.
            enum:
            - 1003
          error_message:
            type: string
            description: Stable error name corresponding to the numeric code.
            enum:
            - AUTH_RATE_LIMIT
          retry_after:
            type: string
            format: date-time
            description: Time after which the request may be retried, when supplied for
              a rate-limit error.
          description:
            type: string
            description: Additional information about the error. Do not rely on its exact wording.
        title: Authentication rate-limit error
      - type: object
        description: Partnership error response. Use `code` and the HTTP status to identify the error; `message` and `details` provide additional context.
        additionalProperties: false
        required:
        - code
        - message
        properties:
          code:
            type: string
            description: Partnership error code. Use it with the HTTP status to identify the error.
            enum:
            - Throttled
          message:
            type: string
            description: Human-readable explanation of the error. Do not rely on its exact wording.
          details:
            description: Additional information about the error. For validation errors, structured details may identify the request field.
            oneOf:
            - type: array
              items:
                "$ref": "#/components/schemas/ErrorDetail"
            - type: object
              additionalProperties: true
            - type: string
        title: Partnership rate-limit error
    GatewayTimeoutErrorResponse:
      type: object
      description: Error response for HTTP 504. Only the listed error codes are permitted.
        Partnership error response. Use `code` and the HTTP status to identify the error; `message` and `details` provide additional context.
      additionalProperties: false
      required:
      - code
      - message
      properties:
        code:
          type: string
          description: Partnership error code. Use it with the HTTP status to identify the error.
          enum:
          - ServiceTransportError
        message:
          type: string
          description: Human-readable explanation of the error. Do not rely on its exact wording.
        details:
          description: Additional information about the error. For validation errors, structured details may identify the request field.
          oneOf:
          - type: array
            items:
              "$ref": "#/components/schemas/ErrorDetail"
          - type: object
            additionalProperties: true
          - type: string
      title: Partnership timeout error
    InternalServerErrorResponse:
      description: Error response for HTTP 500. Only the listed error codes are permitted.
      oneOf:
      - type: object
        description: Numeric error response. Use `code` and `error_message` to identify the error.
        additionalProperties: false
        required:
        - code
        - error_message
        properties:
          code:
            type: integer
            description: Numeric error code. Use it together with `error_message` and
              the HTTP status.
            enum:
            - 3
          error_message:
            type: string
            description: Stable error name corresponding to the numeric code.
            enum:
            - SYSTEM_INTERNAL_ERROR
          retry_after:
            type: string
            format: date-time
            description: Time after which the request may be retried, when supplied for
              a rate-limit error.
          description:
            type: string
            description: Additional information about the error. Do not rely on its exact wording.
        title: 'Request-processing error: internal error'
      - type: object
        description: Partnership error response. Use `code` and the HTTP status to identify the error; `message` and `details` provide additional context.
        additionalProperties: false
        required:
        - code
        - message
        properties:
          code:
            type: string
            description: Partnership error code. Use it with the HTTP status to identify the error.
            enum:
            - Error
          message:
            type: string
            description: Human-readable explanation of the error. Do not rely on its exact wording.
          details:
            description: Additional information about the error. For validation errors, structured details may identify the request field.
            oneOf:
            - type: array
              items:
                "$ref": "#/components/schemas/ErrorDetail"
            - type: object
              additionalProperties: true
            - type: string
        title: Partnership service error
    BadGatewayErrorResponse:
      type: object
      description: Error response for HTTP 502. Only the listed error codes are permitted.
        Numeric error response. Use `code` and `error_message` to identify the error.
      additionalProperties: false
      required:
      - code
      - error_message
      properties:
        code:
          type: integer
          description: Numeric error code. Use it together with `error_message` and the
            HTTP status.
          enum:
          - 1
        error_message:
          type: string
          description: Stable error name corresponding to the numeric code.
          enum:
          - SYSTEM_BAD_GATEWAY
        retry_after:
          type: string
          format: date-time
          description: Time after which the request may be retried, when supplied for
            a rate-limit error.
        description:
          type: string
          description: Additional information about the error. Do not rely on its exact wording.
      title: 'Request-processing error: bad gateway'
    ServiceUnavailableErrorResponse:
      type: object
      description: Error response for HTTP 503. Only the listed error codes are permitted.
        Numeric error response. Use `code` and `error_message` to identify the error.
      additionalProperties: false
      required:
      - code
      - error_message
      properties:
        code:
          type: integer
          description: Numeric error code. Use it together with `error_message` and the
            HTTP status.
          enum:
          - 2
        error_message:
          type: string
          description: Stable error name corresponding to the numeric code.
          enum:
          - SYSTEM_TEMPORARY_UNAVAILABLE
        retry_after:
          type: string
          format: date-time
          description: Time after which the request may be retried, when supplied for
            a rate-limit error.
        description:
          type: string
          description: Additional information about the error. Do not rely on its exact wording.
      title: 'Request-processing error: service unavailable'
    CampaignUpdateBadRequestErrorResponse:
      description: Error response for HTTP 400. Only the listed error codes are permitted.
      oneOf:
      - type: object
        description: Numeric error response. Use `code` and `error_message` to identify the error.
        additionalProperties: false
        required:
        - code
        - error_message
        properties:
          code:
            type: integer
            description: Numeric error code. Use it together with `error_message` and
              the HTTP status.
            enum:
            - 3001
          error_message:
            type: string
            description: Stable error name corresponding to the numeric code.
            enum:
            - REQUEST_INVALID_PARAMETERS
          retry_after:
            type: string
            format: date-time
            description: Time after which the request may be retried, when supplied for
              a rate-limit error.
          description:
            type: string
            description: Additional information about the error. Do not rely on its exact wording.
        title: Request validation error
      - type: object
        description: Partnership error response. Use `code` and the HTTP status to identify the error; `message` and `details` provide additional context.
        additionalProperties: false
        required:
        - code
        - message
        properties:
          code:
            type: string
            description: Partnership error code. Use it with the HTTP status to identify the error.
            enum:
            - ValidationError
            - NotUnique
          message:
            type: string
            description: Human-readable explanation of the error. Do not rely on its exact wording.
          details:
            description: Additional information about the error. For validation errors, structured details may identify the request field.
            oneOf:
            - type: array
              items:
                "$ref": "#/components/schemas/ErrorDetail"
            - type: object
              additionalProperties: true
            - type: string
        title: Campaign validation error
    CampaignCreateBadRequestErrorResponse:
      description: Error response for HTTP 400. Only the listed error codes are permitted.
      oneOf:
      - type: object
        description: Numeric error response. Use `code` and `error_message` to identify the error.
        additionalProperties: false
        required:
        - code
        - error_message
        properties:
          code:
            type: integer
            description: Numeric error code. Use it together with `error_message` and
              the HTTP status.
            enum:
            - 3001
          error_message:
            type: string
            description: Stable error name corresponding to the numeric code.
            enum:
            - REQUEST_INVALID_PARAMETERS
          retry_after:
            type: string
            format: date-time
            description: Time after which the request may be retried, when supplied for
              a rate-limit error.
          description:
            type: string
            description: Additional information about the error. Do not rely on its exact wording.
        title: Request validation error
      - type: object
        description: Partnership error response. Use `code` and the HTTP status to identify the error; `message` and `details` provide additional context.
        additionalProperties: false
        required:
        - code
        - message
        properties:
          code:
            type: string
            description: Partnership error code. Use it with the HTTP status to identify the error.
            enum:
            - ValidationError
            - NotUnique
            - ManyItems
          message:
            type: string
            description: Human-readable explanation of the error. Do not rely on its exact wording.
          details:
            description: Additional information about the error. For validation errors, structured details may identify the request field.
            oneOf:
            - type: array
              items:
                "$ref": "#/components/schemas/ErrorDetail"
            - type: object
              additionalProperties: true
            - type: string
        title: Campaign validation error
    PartnershipErrorResponse:
      type: object
      description: Partnership error response. Use `code` and the HTTP status to identify the error; `message` and `details` provide additional context.
      additionalProperties: false
      required:
      - code
      - message
      properties:
        code:
          "$ref": "#/components/schemas/PublicApiErrorCode"
        message:
          type: string
          description: Human-readable explanation of the error. Do not rely on its exact wording.
        details:
          description: Additional information about the error. For validation errors, structured details may identify the request field.
          oneOf:
          - type: array
            items:
              "$ref": "#/components/schemas/ErrorDetail"
          - type: object
            additionalProperties: true
          - type: string
    RequestProcessingErrorResponse:
      type: object
      description: Numeric error response. Use `code` and `error_message` to identify the error.
      additionalProperties: false
      required:
      - code
      - error_message
      properties:
        code:
          type: integer
          description: Numeric error code. Use it together with `error_message` and the HTTP status.
        error_message:
          type: string
          description: Stable error name corresponding to the numeric code.
        retry_after:
          type: string
          format: date-time
          description: Time after which the request may be retried, when supplied for a rate-limit error.
        description:
          type: string
          description: Additional information about the error. Do not rely on its exact wording.
      allOf:
      - oneOf:
        - properties:
            code:
              const: 1
            error_message:
              const: SYSTEM_BAD_GATEWAY
          required:
          - code
          - error_message
        - properties:
            code:
              const: 2
            error_message:
              const: SYSTEM_TEMPORARY_UNAVAILABLE
          required:
          - code
          - error_message
        - properties:
            code:
              const: 3
            error_message:
              const: SYSTEM_INTERNAL_ERROR
          required:
          - code
          - error_message
        - properties:
            code:
              const: 1000
            error_message:
              const: AUTH_INVALID_API_KEY
          required:
          - code
          - error_message
        - properties:
            code:
              const: 1001
            error_message:
              const: AUTH_INVALID_SIGNATURE
          required:
          - code
          - error_message
        - properties:
            code:
              const: 1002
            error_message:
              const: AUTH_FORBIDDEN
          required:
          - code
          - error_message
        - properties:
            code:
              const: 1003
            error_message:
              const: AUTH_RATE_LIMIT
          required:
          - code
          - error_message
        - properties:
            code:
              const: 3001
            error_message:
              const: REQUEST_INVALID_PARAMETERS
          required:
          - code
          - error_message
    PublicApiErrorCode:
      type: string
      description: Partnership error code. Use it with the HTTP status to identify the error.
      enum:
      - ValidationError
      - NotUnique
      - ManyItems
      - AuthenticationFailed
      - PermissionDenied
      - NotFound
      - Throttled
      - Error
      - ServiceTransportError
    DecimalString:
      type: string
      description: Decimal numeric value represented as a string to avoid precision loss.
      pattern: "^[+-]?[0-9]+(?:\\.[0-9]+)?$"
      examples:
      - '123.45'
    PartnerLink:
      type: object
      additionalProperties: false
      properties:
        reward_schema:
          type: string
          example: revenue_share
          description: Reward schema of the link.
        link_code:
          type: string
          example: partner_code
          description: Partner link code.
        is_default:
          type: boolean
          example: true
          description: Whether this is the default partner link.
        is_blocked:
          type: boolean
          example: true
          description: Whether the link is blocked.
        is_custom:
          type: boolean
          example: true
          description: Whether the link was created as a custom partner code.
        partner_account:
          type:
          - string
          - 'null'
          example: '12345678'
          description: Partner account linked to the code, when available.
      required:
      - reward_schema
      - link_code
      - is_default
      - is_blocked
      - is_custom
    Money:
      type: object
      additionalProperties: false
      properties:
        amount:
          allOf:
          - "$ref": "#/components/schemas/DecimalString"
          description: Amount represented as a decimal string.
        currency:
          type: string
          example: USD
          description: ISO 4217 currency code.
      required:
      - amount
      - currency
    PartnerAccount:
      type: object
      additionalProperties: false
      properties:
        account:
          type: string
          example: '12345678'
          description: Partner account identifier.
        account_type:
          type: string
          example: partner
          description: Partner account type.
        account_platform:
          type: string
          example: MT
          description: Account platform.
        equity:
          "$ref": "#/components/schemas/Money"
        archived:
          type: boolean
          example: true
          description: Whether account is archived.
        is_hidden:
          type: boolean
          example: true
          description: Whether account is hidden.
        created:
          type: string
          format: date-time
          example: '2026-07-30T10:30:00Z'
          description: Account registration datetime.
      required:
      - account
      - account_type
      - equity
      - archived
      - is_hidden
      - created
    PartnerSummary:
      type: object
      additionalProperties: false
      properties:
        uid:
          type: string
          format: uuid
          example: 123e4567-e89b-12d3-a456-426614174000
          description: Partner UID.
        entity_id:
          type: string
          format: uuid
          example: 123e4567-e89b-12d3-a456-426614174000
          description: Partner entity UID.
        entity:
          type:
          - string
          - 'null'
          example: EXNESS_BVI
          description: Partner entity.
          examples:
          - EXNESS_BVI
          - 
        name:
          type: string
          example: Partner
          description: Partner name.
        country:
          type: string
          example: CY
          description: ISO 3166-1 alpha-2 country code.
        summary_reward:
          oneOf:
          - "$ref": "#/components/schemas/Money"
          - type: 'null'
          description: Total partner reward across the accounts included in the summary.
        cpa_reward_pending:
          "$ref": "#/components/schemas/Money"
        cpa_reward_rejected:
          "$ref": "#/components/schemas/Money"
        clients_count:
          type: integer
          example: 1
          description: Number of clients.
        summary_equity:
          "$ref": "#/components/schemas/Money"
        accounts:
          type: array
          items:
            "$ref": "#/components/schemas/PartnerAccount"
          description: Account numbers associated with the result.
        reg_date:
          type: string
          format: date-time
          example: '2026-07-30T10:30:00Z'
          description: Partner registration datetime.
        permissions:
          type: object
          additionalProperties:
            type: string
          description: Partner PA permissions snapshot.
        has_shared_report:
          type: boolean
          example: true
          description: Whether the partner has shared reports.
        fake_email:
          type:
          - string
          - 'null'
          example: masked@example.com
          description: Masked or placeholder email value when the actual contact is unavailable.
        is_blocked:
          type: boolean
          example: true
          description: Whether partner is blocked.
        reward_schemas:
          type: array
          items:
            type: string
            example: revenue_share
          description: Reward schemas available to the partner.
        default_link:
          type: string
          example: "/a/partner_code"
          description: Default partner link.
        kyc_grace_period_status:
          type:
          - string
          - 'null'
          example: APPROVED
          description: Current identity-verification grace-period status when applicable.
      required:
      - uid
      - entity
      - name
      - country
      - clients_count
      - accounts
      - reg_date
      - permissions
      - has_shared_report
      - is_blocked
      - reward_schemas
      - default_link
    IBCandidate:
      type: object
      additionalProperties: false
      properties:
        kyc_passed:
          type: boolean
          example: true
          description: Whether the partner passed the required identity verification.
        clients:
          type: boolean
          example: true
          description: Whether the client-count requirement for promotion to introducing broker is met.
        ready_for_promotion:
          type: boolean
          example: true
          description: Whether the partner currently meets the promotion readiness conditions.
        promoted:
          type: boolean
          example: true
          description: Whether the partner has already been promoted to IB status.
      required:
      - kyc_passed
      - clients
      - ready_for_promotion
      - promoted
    PartnerTierState:
      type: object
      additionalProperties: true
      description: The current partner tier state. The response may include additional fields; clients should tolerate unknown fields.
      properties:
        clients_count:
          type: integer
          example: 1
          description: Partner clients count by period.
        usd_volume:
          type: number
          example: 123.45
          description: Partner clients USD volume by period.
        subpartners_count:
          type: integer
          example: 1
          description: Subpartners count.
        subpartners_usd_volume:
          type: number
          example: 123.45
          description: Subpartners USD volume.
        registered_dt:
          type: string
          format: date-time
          example: '2026-07-30T10:30:00Z'
          description: Registration datetime.
        tier_id:
          type: integer
          example: 1
          description: Current tier id.
        tier_name:
          type: string
          example: Bronze
          description: Current tier name.
        tier_group:
          type: string
          example: Default
          description: Current tier group.
        tier_order:
          type: integer
          example: 1
          description: Current tier order.
        grace_period_start_dt:
          type:
          - string
          - 'null'
          format: date-time
          example: '2026-07-01T00:00:00Z'
          description: Grace period start dt.
        grace_period_finish_dt:
          type:
          - string
          - 'null'
          format: date-time
          example: '2026-08-01T00:00:00Z'
          description: Grace period finish dt.
        is_second_lvl:
          type: boolean
          example: true
          description: Whether second-level partnership rewards are enabled for the partner.
        ib_candidate:
          oneOf:
          - "$ref": "#/components/schemas/IBCandidate"
          - type: 'null'
          description: Ib candidate.
        commission:
          type: object
          additionalProperties:
            type: array
            items:
              type:
              - integer
              - 'null'
              example: 1
              examples:
              - 1
              - 
          description: Commission configuration associated with the tier.
        is_ib:
          type: boolean
          example: true
          description: Whether the partner or tier applies to the IB revenue-share program.
        qualification_tier:
          type:
          - object
          - 'null'
          additionalProperties: false
          properties:
            id:
              type: integer
              example: 1
              description: Record identifier.
            name:
              type: string
              example: Advanced
              description: Public name of the tier or instrument group.
            group:
              type: string
              example: Default
              description: Partner tier group name.
            order:
              type: integer
              example: 1
              description: Position within the ordered tier list.
          description: Tier for which the partner is currently qualifying, when applicable.
        last_grace_period_status:
          type:
          - string
          - 'null'
          example: APPROVED
          description: Last grace period status.
      required:
      - clients_count
      - usd_volume
      - subpartners_count
      - subpartners_usd_volume
      - registered_dt
      - tier_id
      - tier_name
      - tier_group
      - tier_order
      - is_second_lvl
    TierConditionsRow:
      type: object
      additionalProperties: false
      properties:
        id:
          type: integer
          example: 1
          description: Record identifier.
        name:
          type: string
          example: Bronze
          description: Public name of the tier or instrument group.
        group:
          type: string
          example: Default
          description: Partner tier group name.
        order:
          type: integer
          example: 1
          description: Position within the ordered tier list.
        commission:
          type: object
          additionalProperties: false
          properties:
            formula_forex:
              type: array
              minItems: 2
              maxItems: 2
              items:
                type:
                - integer
                - 'null'
                description: Commission percentage for the corresponding reward level; null when no value is available.
                examples:
                - 20
                - 
              examples:
              - - 20
                - 0
              - - 
                - 
              description: First-level and second-level commission percentages, in that order.
            formula_classic_v2:
              type: array
              minItems: 2
              maxItems: 2
              items:
                type:
                - integer
                - 'null'
                description: Commission percentage for the corresponding reward level; null when no value is available.
                examples:
                - 20
                - 
              examples:
              - - 20
                - 0
              - - 
                - 
              description: First-level and second-level commission percentages, in that order.
          required:
          - formula_forex
          - formula_classic_v2
          description: >-
            Commission percentages by reward formula. Each array contains the first-level value followed by the second-level
            value.
        conditions:
          type: array
          description: Qualification conditions associated with this tier.
          items:
            type: object
            additionalProperties: false
            properties:
              id:
                type: integer
                example: 1
                description: Tier qualification condition identifier.
              usd_volume:
                type: number
                example: 123.45
                description: Client trading-volume threshold for this qualification condition.
              subpartners_usd_volume:
                type: number
                example: 123.45
                description: Subpartner client trading-volume threshold for this qualification condition.
              clients_count:
                type: integer
                example: 1
                description: Client-count threshold for this qualification condition.
              subpartners_count:
                type: integer
                example: 1
                description: Subpartner-count threshold for this qualification condition.
              is_discretionary:
                type: boolean
                example: false
                description: Whether this qualification condition applies to discretionary tier assignment.
              is_ib:
                type: boolean
                example: true
                description: Whether this qualification condition requires IB partner status.
              is_second_level:
                type: boolean
                example: false
                description: Whether this qualification condition applies to a tier with second-level rewards.
            required:
            - id
            - usd_volume
            - subpartners_usd_volume
            - clients_count
            - subpartners_count
            - is_discretionary
            - is_ib
            - is_second_level
      required:
      - id
      - name
      - group
      - order
      - conditions
      examples:
      - id: 1
        name: Bronze
        group: Default
        order: 1
        commission:
          formula_forex:
          - 20
          - 0
          formula_classic_v2:
          - 
          - 
        conditions:
        - id: 1
          usd_volume: 123.45
          subpartners_usd_volume: 123.45
          clients_count: 1
          subpartners_count: 1
          is_discretionary: false
          is_ib: true
          is_second_level: false
    TierConditionsResponse:
      type: object
      additionalProperties: false
      properties:
        data:
          type: array
          items:
            "$ref": "#/components/schemas/TierConditionsRow"
          description: Rows returned for this page.
        meta:
          "$ref": "#/components/schemas/TierConditionsMeta"
      required:
      - data
      - meta
    TierConditionsMeta:
      type: object
      additionalProperties: false
      properties:
        count:
          type: integer
          example: 1
          description: Total number of tier rows returned by the service.
      required:
      - count
    CountTotals:
      type: object
      additionalProperties: false
      properties:
        count:
          type: integer
          example: 1
          description: Total count.
      required:
      - count
    FixPerLotTierReward:
      type: object
      additionalProperties: false
      properties:
        tier_id:
          type: integer
          example: 1
          description: Partner tier identifier.
        tier_name:
          type: string
          example: Bronze
          description: Partner tier name.
        first_level:
          type: number
          example: 123.45
          description: First-level reward per lot.
        second_level:
          type:
          - number
          - 'null'
          example: 123.45
          description: Second-level reward per lot.
      required:
      - tier_id
      - tier_name
      - first_level
    FixPerLotGroup:
      type: object
      additionalProperties: false
      properties:
        name:
          type: string
          example: Forex
          description: Public name of the tier or instrument group.
        symbols:
          type: array
          items:
            type: string
            example: EURUSD
          description: Trading instruments in this fixed-per-lot group.
        tiers:
          type: array
          items:
            "$ref": "#/components/schemas/FixPerLotTierReward"
          description: Per-tier fixed-per-lot reward values for the instrument group.
      required:
      - name
      - symbols
      - tiers
    FixPerLotMatrix:
      type: object
      additionalProperties: true
      properties:
        raw:
          type: array
          items:
            "$ref": "#/components/schemas/FixPerLotGroup"
          description: Fixed-per-lot reward matrix for client trading accounts of type `raw`.
        zero:
          type: array
          items:
            "$ref": "#/components/schemas/FixPerLotGroup"
          description: Fixed-per-lot reward matrix for client trading accounts of type `zero`.
      description: Fixed-per-lot reward matrices by client trading-account type and instrument group. Account-type keys can be absent; the response can be an empty object.
    ReferralAgentLinkListResponse:
      type: object
      additionalProperties: false
      required:
      - data
      - totals
      properties:
        data:
          type: array
          description: Referral-agent links returned for this page.
          items:
            "$ref": "#/components/schemas/ReferralAgentListItem"
        totals:
          "$ref": "#/components/schemas/CountTotals"
    PartnerCodeCreateResponse:
      "$ref": "#/components/schemas/PartnerLink"
    ReferralAgentListItem:
      type: object
      additionalProperties: false
      required:
      - id
      - uid
      - alias
      - account
      - partner_account
      - link_code
      - status
      - share_perc
      - clients
      - shared_reports
      - created
      properties:
        id:
          type: integer
          description: Referral-agent link identifier.
        uid:
          type: string
          format: uuid
          description: Referral agent user identifier.
        alias:
          type: string
          description: Partner-visible referral-agent alias.
        account:
          type: string
          description: Referral agent account number.
        partner_account:
          type: string
          description: Master partner account associated with the referral-agent link.
        link_code:
          type: string
          description: Code used in the referral-agent link.
        status:
          type: string
          enum:
          - ACTIVE
          - ARCHIVED
          - BLOCKED
          - COMMISSION_RESTRICTED
          description: Current referral-agent link status.
        share_perc:
          type: number
          description: Reward-share percentage from the applicable referral-agent agreement.
        clients:
          type: integer
          description: Number of clients currently attributed to the referral-agent link.
        shared_reports:
          type: array
          description: Report-category identifiers shared with the referral agent. This API version does not include operations to retrieve shared-report data.
          items:
            type: string
            enum:
            - REWARD_HISTORY
            - CLIENT_ACC_LIST
        agent_commission_usd:
          type:
          - number
          - 'null'
          description: Referral-agent reward total in USD when available.
        reward_usd:
          type:
          - number
          - 'null'
          description: Master partner reward total in USD for the attributed activity when available.
        created:
          type: string
          format: date-time
          description: Date and time when the referral-agent link was created.
    ReferralAgentLinkDetails:
      type: object
      additionalProperties: false
      required:
      - id
      - alias
      - link_code
      - account
      - partner_account
      - status
      - share_perc
      - shared_reports
      properties:
        id:
          type: integer
          description: Referral-agent link identifier.
        alias:
          type: string
          description: Partner-visible referral-agent alias.
        link_code:
          type: string
          description: Code used in the referral-agent link.
        email:
          type:
          - string
          - 'null'
          format: email
          description: Referral agent email when available.
        account:
          type: string
          description: Referral agent account number.
        partner_account:
          type: string
          description: Master partner account associated with the referral-agent link.
        status:
          type: string
          enum:
          - ACTIVE
          - ARCHIVED
          - BLOCKED
          - COMMISSION_RESTRICTED
          description: Current referral-agent link status.
        share_perc:
          type: number
          description: Reward-share percentage from the applicable referral-agent agreement.
        shared_reports:
          type: array
          description: Report-category identifiers shared with the referral agent. This API version does not include operations to retrieve shared-report data.
          items:
            type: string
            enum:
            - REWARD_HISTORY
            - CLIENT_ACC_LIST
    ReferralAgentLinkUpdateResult:
      type: object
      additionalProperties: false
      required:
      - id
      - alias
      properties:
        id:
          type: integer
          description: Referral-agent link identifier.
        alias:
          type: string
          description: Saved partner-visible referral-agent alias.
    ErrorDetail:
      type: object
      description: Additional information about a validation or request error.
      properties:
        field:
          type: string
          description: Request field associated with the detail, when applicable.
        code:
          type: string
          description: Field-level validation code, when applicable.
        message:
          type: string
          description: Explanation of this detail.
      additionalProperties: true
  requestBodies:
    PartnerCodeCreateRequest:
      content:
        application/json:
          schema:
            type: object
            required:
            - partner_code
            properties:
              partner_code:
                type: string
                minLength: 3
                maxLength: 10
                pattern: "^[a-z0-9_-]+$"
                description: Custom partner code. Must contain 3 to 10 lowercase Latin letters, digits, underscores, or hyphens; must not be numeric-only or start with `c_`. The service also checks uniqueness and prohibited terms.
              account:
                type: integer
                description: Optional partner account number to bind to the custom partner code.
          examples:
            create_partner_code:
              value:
                partner_code: new_code
                account: 12345678
      required: true
x-public-error-catalog:
- code: ValidationError
  http_status: 400
  meaning: Request validation failed, including bad-request or conflict conditions returned as validation errors.
  retry_behavior: Do not retry unchanged.
  client_action: Correct the request using the schema and safe validation details; read current state first when a write outcome is uncertain.
- code: NotUnique
  http_status: 400
  meaning: A campaign or campaign-link value conflicts with an existing value.
  retry_behavior: Do not retry unchanged.
  client_action: Choose a different unique value or read the existing campaign or link.
- code: ManyItems
  http_status: 400
  meaning: A campaign or campaign-link limit was reached.
  retry_behavior: Do not retry unchanged.
  client_action: "Review the existing campaigns or links and reuse an existing resource where possible. Do not retry the same create request until the limit has been resolved."
- code: AuthenticationFailed
  http_status: 401
  meaning: A Partnership service rejected the authenticated request after request authentication. API-key and request-signature failures use the numeric authentication errors.
  retry_behavior: Do not retry unchanged.
  client_action: Check the request authorization context. When the response uses the numeric envelope, follow the action for its error_message.
- code: PermissionDenied
  http_status: 403
  meaning: The authenticated identity cannot perform the operation or access the requested partner data.
  retry_behavior: Do not retry unchanged.
  client_action: Use credentials with the required Partnership permission and resource access.
- code: NotFound
  http_status: 404
  meaning: The resource does not exist or is not available to the partner.
  retry_behavior: Do not retry unchanged.
  client_action: Verify the identifier and current resource list.
- code: Throttled
  http_status: 429
  meaning: A Partnership operation rate limit was exceeded.
  retry_behavior: Retry after waiting; use backoff.
  client_action: Slow down the request rate and honor Retry-After when it is returned.
- code: Error
  http_status: 500
  meaning: A Partnership operation failed because a required service could not complete the request.
  retry_behavior: Retry only when safe.
  client_action: Retry reads with backoff; for an uncertain write, read current state before deciding whether to retry.
- code: ServiceTransportError
  http_status: 504
  meaning: A service required by the Partnership operation could not be reached or timed out.
  retry_behavior: Retry with exponential backoff.
  client_action: For an uncertain write, read the affected resource before sending another write.
x-request-processing-error-catalog:
- code: 1
  error_message: SYSTEM_BAD_GATEWAY
  http_status: 502
  meaning: The API could not complete the request to the Partnership service.
  retry_behavior: Retry with backoff.
  client_action: Retry reads; for an uncertain write, read current state before deciding whether to retry.
- code: 2
  error_message: SYSTEM_TEMPORARY_UNAVAILABLE
  http_status: 503
  meaning: A required service is temporarily unavailable or the request deadline was exceeded.
  retry_behavior: Retry with backoff.
  client_action: Retry reads; for an uncertain write, read current state before deciding whether to retry.
- code: 3
  error_message: SYSTEM_INTERNAL_ERROR
  http_status: 500
  meaning: The API encountered an unexpected internal error.
  retry_behavior: Retry only when safe.
  client_action: Retry reads with backoff; check current state before retrying a write.
- code: 1000
  error_message: AUTH_INVALID_API_KEY
  http_status: 401
  meaning: The API key is invalid, expired, revoked, or not allowed for the request source.
  retry_behavior: Do not retry unchanged.
  client_action: Check the API key, its state, and its allowed source IP.
- code: 1001
  error_message: AUTH_INVALID_SIGNATURE
  http_status: 401
  meaning: The request signature or signed timestamp is invalid.
  retry_behavior: Do not retry unchanged.
  client_action: Rebuild the signature from the exact request and a fresh timestamp.
- code: 1002
  error_message: AUTH_FORBIDDEN
  http_status: 403
  meaning: The API key does not have a required operation scope.
  retry_behavior: Do not retry unchanged.
  client_action: Use an API key with the required Partnership scope.
- code: 1003
  error_message: AUTH_RATE_LIMIT
  http_status: 429
  meaning: The authentication rate limit was exceeded.
  retry_behavior: Retry after waiting; use backoff.
  client_action: Honor Retry-After and reduce request rate.
- code: 3001
  error_message: REQUEST_INVALID_PARAMETERS
  http_status: 400
  meaning: Required headers or signed request data are malformed or inconsistent.
  retry_behavior: Do not retry unchanged.
  client_action: Correct the headers or signed values named by description, then sign the exact request again.
````
