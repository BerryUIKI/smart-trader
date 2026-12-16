---
title: "Account API OpenAPI Specification"
source: "https://www.exness-api.com/openapi/account.public.yaml"
retrieved: "2026-12-16"
---

# Account API OpenAPI Specification

Official machine-readable API contract, reproduced verbatim below.

- [Source](https://www.exness-api.com/openapi/account.public.yaml)
- [Local YAML](account.public.yaml)

````yaml
openapi: 3.1.1

info:
  title: Exness Account API
  version: 1.0.0
  description: |

    Change account settings and submit deposits to trial accounts.

    General API rules:

    Send all Account API requests directly to the HTTPS host shown in the DNS widget in Key Management.

    Authorization:
    - authentication is request signing with a public API key
    - signed requests use the `EXN-*` headers documented in the security schemes
    - `EXN-DATA` contains a base64url-encoded JSON payload with the fields that are signed
    - `EXN-SIGN` contains the Ed25519 signature of the decoded `EXN-DATA` payload
    - `EXN-DATA` and `EXN-SIGN` must use base64url without `=` padding
    - `EXN-SIGN-VERSION` must be `1`
    - the signed payload must contain:
      - `api_key`: same value as `EXN-API-KEY`
      - `idempotency_key`: same value as `EXN-IDEMPOTENCY-KEY`; empty string for signed `GET` requests
      - `timestamp`: Unix time in milliseconds, same value as `EXN-TIMESTAMP`
      - `sign_version`: same value as `EXN-SIGN-VERSION`
      - `method`: uppercase HTTP method, for example `PATCH`
      - `path`: request path with query string exactly as sent by the client
      - `body_hash`: SHA-256 hash of the request body, base64url-encoded without padding
    - `EXN-SIGN` signs the decoded `EXN-DATA` payload bytes, not the base64url string
    - for requests without a body, `body_hash` is the SHA-256 hash of the empty string, base64url-encoded without padding
    - query strings must be signed exactly as transmitted; clients must not reorder or re-encode query parameters after signing
    - duplicate query parameters are rejected
    - the timestamp must be close to the server time; clients should generate a fresh signature for every request
    - the API key must be allowed to access the requested account, source IP, and operation scope
    - authentication headers are modeled as OpenAPI security schemes, not as ordinary operation parameters
    - for HTTP `400` on a settings update, a numeric `code` comes with an `error_message`.
      A string `code` may come with a `message` explaining why the update was rejected.

    Signed PATCH example:
    ```http
    PATCH /v1/accounts/123456789/leverage_desired HTTP/1.1
    EXN-API-KEY: exnsk-live-example
    EXN-IDEMPOTENCY-KEY: set-leverage-0001
    EXN-TIMESTAMP: 1773656070123
    EXN-SIGN-VERSION: 1
    EXN-DATA: <base64url_encoded_payload>
    EXN-SIGN: <base64url_encoded_signature>
    Content-Type: application/json

    {"leverage_desired":500}
    ```

    Decoded `EXN-DATA` payload for the signed PATCH:
    ```json
    {
      "api_key": "exnsk-live-example",
      "idempotency_key": "set-leverage-0001",
      "timestamp": 1773656070123,
      "sign_version": 1,
      "method": "PATCH",
      "path": "/v1/accounts/123456789/leverage_desired",
      "body_hash": "pq9tI5ALmpIdBw5JULKI2Py5V97L2kBUOlVNo5g7JI0"
    }
    ```

    Date and time:
    - all date-time values are returned in UTC
    - ISO 8601 format with explicit offset is used, for example: `2026-03-16T12:54:30+00:00`

security:
  - ExnApiKeyAuth: []
    ExnTimestampAuth: []
    ExnDataAuth: []
    ExnSignatureAuth: []
    ExnSignVersionAuth: []
    ExnIdempotencyKeyAuth: []

servers:
  - url: /

tags:
  - name: Account Settings
    description: |
      Account-level settings.

      Send these requests to the host shown in the DNS widget in Key Management,
      not to the account Access Point.
  - name: Trial Deposits
    description: Submit deposits to your own trial trading accounts.

paths:
  /v1/accounts/{account_id}/leverage_desired:
    patch:
      tags:
        - Account Settings
      summary: Set desired leverage
      description: |
        Sets the desired leverage of a trading account.

        :::info Use the host from the DNS widget
        Send this request to the **host shown in the DNS widget** in Key Management,
        **not** to the account Access Point.
        :::

        Requires the **Trading Full Access** scope. `account_id` must be a trading account that the
        API key is allowed to access.

        A `200` response means the setting is applied. The platform does not retry failed requests.
        For a `4xx` error, fix the cause first. After a timeout, a `5xx` or a `503` response, you can
        repeat the same request: it is safe. The last accepted request wins: do not repeat an
        outdated value after you have sent a newer one.

        `EXN-IDEMPOTENCY-KEY` is required for signing. The operation is synchronous, does not
        deduplicate requests by this key and does not return `operation_id`.

        For rejected updates, see [Accounts Troubleshooting](/accounts/guides/troubleshooting).
        The account must not have a migration in progress.

        Allowed values: a whole number from `1` to `2100000000`.

        The operation is not available for archived accounts.

      operationId: patchAccountLeverageDesired
      parameters:
        - $ref: "#/components/parameters/AccountIdPath"
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: "#/components/schemas/LeverageDesiredRequest"
      responses:
        "200":
          description: OK. The response body is an empty JSON object.
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/EmptyObjectResponse"
        "400":
          $ref: "#/components/responses/PatchAccountLeverageDesiredBadRequest"
        "401":
          $ref: "#/components/responses/Unauthorized"
        "403":
          $ref: "#/components/responses/Forbidden"
        "404":
          $ref: "#/components/responses/NotFound"
        "429":
          $ref: "#/components/responses/TooManyRequests"
        "500":
          $ref: "#/components/responses/AccountSettingsInternalServerError"
        "502":
          $ref: "#/components/responses/AccountSettingsBadGateway"
        "503":
          $ref: "#/components/responses/ServiceUnavailable"

  /v1/accounts/{account_id}/execution_type:
    patch:
      tags:
        - Account Settings
      summary: Set execution type
      description: |
        Sets the execution type of a trading account.

        :::info Use the host from the DNS widget
        Send this request to the **host shown in the DNS widget** in Key Management,
        **not** to the account Access Point.
        :::

        Requires the **Trading Full Access** scope. `account_id` must be a trading account that the
        API key is allowed to access.

        A `200` response means the setting is applied. The platform does not retry failed requests.
        For a `4xx` error, fix the cause first. After a timeout, a `5xx` or a `503` response, you can
        repeat the same request: it is safe. The last accepted request wins: do not repeat an
        outdated value after you have sent a newer one.

        `EXN-IDEMPOTENCY-KEY` is required for signing. The operation is synchronous, does not
        deduplicate requests by this key and does not return `operation_id`.

        For rejected updates, see [Accounts Troubleshooting](/accounts/guides/troubleshooting).
        The account must not have a migration in progress.

        Allowed values: `INSTANT` or `MARKET`. Values are uppercase and case-sensitive.
        The operation is available only for accounts of the Pro type.

        The operation is not available for archived accounts.

      operationId: patchAccountExecutionType
      parameters:
        - $ref: "#/components/parameters/AccountIdPath"
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: "#/components/schemas/ExecutionTypeRequest"
      responses:
        "200":
          description: OK. The response body is an empty JSON object.
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/EmptyObjectResponse"
        "400":
          $ref: "#/components/responses/PatchAccountExecutionTypeBadRequest"
        "401":
          $ref: "#/components/responses/Unauthorized"
        "403":
          $ref: "#/components/responses/Forbidden"
        "404":
          $ref: "#/components/responses/NotFound"
        "429":
          $ref: "#/components/responses/TooManyRequests"
        "500":
          $ref: "#/components/responses/AccountSettingsInternalServerError"
        "502":
          $ref: "#/components/responses/AccountSettingsBadGateway"
        "503":
          $ref: "#/components/responses/ServiceUnavailable"

  /v1/accounts/{account_id}/deposit:
    post:
      tags:
        - Trial Deposits
      summary: Deposit to a trial account
      operationId: depositTrialAccount
      description: |
        Send a signed POST to the HTTPS host from the DNS widget in Key Management.
        The API key needs Trading Full Access and a grant for the trial account. The account
        must belong to the caller. The deposit uses the account currency.

        A `202` response means the request was accepted for processing. Crediting is asynchronous.
        Choose a new `EXN-IDEMPOTENCY-KEY` for each separate deposit. After a timeout or
        `503`, repeat the original request with the same account, amount and key and a fresh
        timestamp and signature. See [Trial Account Deposits](/accounts/guides/trial-deposits).
      parameters:
        - $ref: "#/components/parameters/AccountIdPath"
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: "#/components/schemas/TrialDepositRequest"
            example:
              amount: "100.25"
      responses:
        "202":
          description: Deposit accepted for asynchronous processing.
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/EmptyObjectResponse"
              example: {}
        "400":
          description: Invalid request, invalid amount, inaccessible account, non-trial account or rejected deposit.
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/ErrorResponseWithDescription"
              example:
                code: 3001
                error_message: REQUEST_INVALID_PARAMETERS
                description: deposit is allowed only for trial accounts
        "401":
          $ref: "#/components/responses/Unauthorized"
        "403":
          $ref: "#/components/responses/Forbidden"
        "429":
          description: Deposit rate limit reached. The default limit is one request per 10 seconds per API key.
          headers:
            Retry-After:
              description: Seconds to wait before retrying.
              schema:
                type: integer
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/GatewayRateLimitError"
        "500":
          $ref: "#/components/responses/InternalServerError"
        "503":
          description: Service temporarily unavailable. The deposit may already have been accepted. Retry the original request with the same idempotency key.
          content:
            application/json:
              schema:
                $ref: "#/components/schemas/ErrorResponseWithDescription"

components:
  securitySchemes:
    ExnApiKeyAuth:
      type: apiKey
      in: header
      name: EXN-API-KEY
      description: |
        Public API key identifier used by signed requests.

        This value must match the `api_key` field inside the signed `EXN-DATA` payload.
        An unknown or expired key returns HTTP `401` with `1000 AUTH_INVALID_API_KEY`.
        If the key is valid but differs from `api_key` in `EXN-DATA`, the response is
        HTTP `400` with `3001 REQUEST_INVALID_PARAMETERS`.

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
        - `idempotency_key`: same value as `EXN-IDEMPOTENCY-KEY`; empty string for signed `GET` requests
        - `timestamp`: same value as `EXN-TIMESTAMP`
        - `sign_version`: same value as `EXN-SIGN-VERSION`
        - `method`: uppercase HTTP method, for example `PATCH`
        - `path`: request path with query string exactly as sent by the client
        - `body_hash`: SHA-256 hash of the request body, base64url-encoded without padding

        Example decoded payload:
        ```json
        {
          "api_key": "exnsk-live-example",
          "idempotency_key": "set-leverage-0001",
          "timestamp": 1773656070123,
          "sign_version": 1,
          "method": "PATCH",
          "path": "/v1/accounts/123456789/leverage_desired",
          "body_hash": "pq9tI5ALmpIdBw5JULKI2Py5V97L2kBUOlVNo5g7JI0"
        }
        ```

    ExnSignatureAuth:
      type: apiKey
      in: header
      name: EXN-SIGN
      description: |
        Ed25519 signature for the decoded `EXN-DATA` payload, encoded as base64url without `=` padding.

        Invalid signatures are returned as `AUTH_INVALID_SIGNATURE`.

    ExnSignVersionAuth:
      type: apiKey
      in: header
      name: EXN-SIGN-VERSION
      description: |
        Signature protocol version.

        The only supported value is `1`. This value must match the `sign_version` field inside `EXN-DATA`.

    ExnIdempotencyKeyAuth:
      type: apiKey
      in: header
      name: EXN-IDEMPOTENCY-KEY
      description: |
        Idempotency and correlation key for signed requests.

        For mutating requests, this header is required and must contain a 5..128 character key.
        For signed `GET` requests, this header is still required by the signature protocol,
        but its value must be empty.
        This value must match the `idempotency_key` field inside `EXN-DATA`.

        Allowed characters for non-empty keys are `A-Z`, `a-z`, `0-9`, `.`, `_`, `-`, `~`.

  parameters:
    AccountIdPath:
      name: account_id
      in: path
      required: true
      description: Trading account number (associated with API key)
      schema:
        $ref: "#/components/schemas/UInt64String"

  responses:
    PatchAccountLeverageDesiredBadRequest:
      description: |
        Check the account number, signing headers and JSON body. The signed method and body hash
        must match the request you send. Provide a leverage value available for this account.
        Archived accounts and accounts undergoing migration cannot change leverage.
      content:
        application/json:
          schema:
            $ref: "#/components/schemas/AccountBadRequest"
          examples:
            gateway:
              summary: Signed body hash differs from the transmitted body
              value:
                code: 3001
                error_message: REQUEST_INVALID_PARAMETERS
                description: body_hash mismatch
            accountValidation:
              summary: The selected leverage is unavailable for this account
              value:
                code: VALIDATION_FAILED

    PatchAccountExecutionTypeBadRequest:
      description: |
        Check the account number, signing headers and JSON body. The signed method and body hash
        must match the request you send. Provide a supported execution type and verify that
        the account is eligible for the change.
      content:
        application/json:
          schema:
            $ref: "#/components/schemas/AccountBadRequest"
          examples:
            gateway:
              summary: Signed body hash differs from the transmitted body
              value:
                code: 3001
                error_message: REQUEST_INVALID_PARAMETERS
                description: body_hash mismatch
            accountValidation:
              summary: Account setting rejected
              value:
                code: VALIDATION_FAILED
                message: "account's currency does not support execution mode change"

    Unauthorized:
      description: |
        Authentication failed.

        Possible errors include:
        - `AUTH_INVALID_API_KEY`: the API key does not exist, is revoked or expired, the account is
          not available to the API key, the request comes from an IP address that the API key does not
          allow, or the request has no authentication headers
        - `AUTH_INVALID_SIGNATURE`: the signature is invalid, the timestamp is outside the allowed
          window, or the signed path differs from the transmitted path
      content:
        application/json:
          schema:
            $ref: "#/components/schemas/ErrorResponseWithDescription"

    Forbidden:
      description: The API key is not allowed to perform this operation.
      content:
        application/json:
          schema:
            $ref: "#/components/schemas/ErrorResponseWithDescription"

    NotFound:
      description: |
        `NOT_FOUND` means the account was not found. Check the trading account number in the request path.
      content:
        application/json:
          schema:
            type: object
            required: [code]
            properties:
              code:
                type: string
                enum: [NOT_FOUND]
              message:
                type: string
                description: Human-readable explanation.
          example:
            code: NOT_FOUND
            message: account not found

    TooManyRequests:
      description: |
        The request limit was reached. The response may contain `1003 AUTH_RATE_LIMIT` or a different error body.
        If present, wait the number of seconds in the `Retry-After` header or until the timestamp in the
        `retry_after` field before retrying.
      headers:
        Retry-After:
          description: Number of seconds to wait before retrying.
          schema:
            type: integer
            minimum: 0
      content:
        application/json:
          schema:
            anyOf:
              - $ref: "#/components/schemas/GatewayRateLimitError"
              - title: Other rate-limit response
                description: The JSON body can have a different format. Use the HTTP status to identify rate limiting.
          example:
            code: 1003
            error_message: AUTH_RATE_LIMIT
            description: Rate limit exceeded. Please retry after the time specified in retry_after
            retry_after: "2026-03-16T12:54:40Z"

    AccountSettingsInternalServerError:
      description: Internal server error. The response can have a numeric or string `code`.
      content:
        application/json:
          schema:
            oneOf:
              - type: object
                title: SYSTEM_INTERNAL_ERROR
                required: [code, error_message]
                properties:
                  code:
                    type: integer
                    enum: [3]
                  error_message:
                    type: string
                    enum: [SYSTEM_INTERNAL_ERROR]
                  description:
                    type: string
              - type: object
                title: INTERNAL_ERROR
                required: [code, message]
                properties:
                  code:
                    type: string
                    enum: [INTERNAL_ERROR]
                  message:
                    type: string
                    example: Internal Server Error

    AccountSettingsBadGateway:
      description: The account update could not be confirmed.
      content:
        application/json:
          schema:
            type: object
            required: [code, error_message]
            properties:
              code:
                type: integer
                enum: [1]
              error_message:
                type: string
                enum: [SYSTEM_BAD_GATEWAY]
              description:
                type: string

    InternalServerError:
      description: |
        Internal Server Error.

        The `description` ends with the hint to retry later or contact Support.
      content:
        application/json:
          schema:
            $ref: "#/components/schemas/ErrorResponseWithDescription"

    ServiceUnavailable:
      description: Service temporarily unavailable.
      content:
        application/json:
          schema:
            $ref: "#/components/schemas/ErrorResponseWithDescription"
  schemas:
    TrialDepositRequest:
      type: object
      required: [amount]
      properties:
        amount:
          type: string
          description: Positive decimal amount in the account currency. At most 19 total digits including leading zeroes and up to four fractional digits.
          maxLength: 20
          pattern: '^[0-9]{1,19}(\.[0-9]{1,4})?$'
          not:
            pattern: '^0+(\.0+)?$'
          example: "100.25"

    UInt64String:
      type: string
      description: |
        Unsigned 64-bit integer value serialized as a decimal string.
        The value must contain from 1 to 20 decimal digits and must not include a sign or separators.
      minLength: 1
      maxLength: 20
      pattern: '^[0-9]{1,20}$'
      example: "152706877"

    EmptyObjectResponse:
      type: object
      description: Empty JSON object.

    LeverageDesiredRequest:
      type: object
      description: Request body to set the desired leverage of a trading account.
      required:
        - leverage_desired
      properties:
        leverage_desired:
          type: integer
          minimum: 1
          maximum: 2100000000
          description: Desired leverage as a whole number from 1 to 2100000000.
          example: 500

    ExecutionTypeRequest:
      type: object
      description: Request body to set the execution type of a trading account.
      required:
        - execution_type
      properties:
        execution_type:
          type: string
          description: Execution type. Values are uppercase and case-sensitive. Available only for accounts of the Pro type.
          enum:
            - INSTANT
            - MARKET
          example: MARKET

    AccountBadRequest:
      type: object
      oneOf:
        - $ref: "#/components/schemas/GatewayInvalidParameters"
        - $ref: "#/components/schemas/AccountValidationError"

    GatewayInvalidParameters:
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
          description: Explanation of the rejected request parameter.

    AccountValidationError:
      type: object
      required: [code]
      properties:
        code:
          type: string
          description: Account validation error code, such as VALIDATION_FAILED.
        message:
          type: string
          description: Explanation of why the update was rejected.

    GatewayRateLimitError:
      type: object
      description: Response from the gateway rate limiter.
      required: [code, error_message, retry_after]
      properties:
        code:
          type: integer
          format: int32
          enum: [1003]
        error_message:
          type: string
          enum: [AUTH_RATE_LIMIT]
        description:
          type: string
          description: Human-readable explanation.
        retry_after:
          type: string
          format: date-time
          description: UTC timestamp when the client can retry.

    ErrorResponseWithDescription:
      type: object
      description: "For `code` and `error_message` pairs, see [Standard error codes](/accounts/guides/troubleshooting#standard-error-codes)."
      required:
        - code
        - error_message
      properties:
        code:
          type: integer
          format: int32
          description: Error code. Matches `error_message`.
          enum: [2, 3, 1000, 1001, 1002, 3001]
        error_message:
          type: string
          description: Error name. Matches `code`.
          enum:
            - SYSTEM_TEMPORARY_UNAVAILABLE
            - SYSTEM_INTERNAL_ERROR
            - AUTH_INVALID_API_KEY
            - AUTH_INVALID_SIGNATURE
            - AUTH_PERMISSION_DENIED
            - REQUEST_INVALID_PARAMETERS
        description:
          type: string
          description: Short text that explains the error. The text can change; do not parse it.
````
