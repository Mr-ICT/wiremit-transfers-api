# Wiremit Transfers API — Contract v1

This is the contract between the API and its clients (the web app and anyone calling it with curl).
It is written before the code: the API is built to match it, and the web app is built against it
in parallel. Any change to it is made in the same pull request as the code change, and noted in the
changelog at the end.

- **Base URL (local):** `http://localhost:8000`
- **Base URL (production):** `https://wiremit-api.onrender.com`
- **Format:** JSON, UTF-8. Interactive docs at `/docs`, schema at `/openapi.json`.

## Contents

1. [Conventions](#conventions)
2. [Response envelope](#response-envelope)
3. [Errors](#errors)
4. [Authentication](#authentication)
5. [Pagination](#pagination)
6. [Idempotency](#idempotency)
7. [Endpoints](#endpoints)
8. [Resource shapes](#resource-shapes)
9. [Transfer lifecycle](#transfer-lifecycle)
10. [Demo data](#demo-data)
11. [Changelog](#changelog)

## Conventions

| Topic | Rule |
| --- | --- |
| Keys | camelCase |
| Enum values | UPPER_SNAKE (`PENDING`, `TRANSFER_HOLD`) |
| Ids | UUID strings |
| Money | Decimal string with exactly 2 places (`"103.00"`) plus a `currency` field (`"USD"`). Requests accept a string or a number with at most 2 decimals. Never use floating point for money |
| Time | ISO 8601 in UTC with `Z` (`"2026-12-09T10:15:00Z"`) |
| Nulls | Sent as `null`, never omitted |
| New fields | May be added at any time; clients must ignore unknown fields. Fields are never renamed or removed without a new version |
| Paths | No version prefix in v1 |
| Unknown request fields | Rejected with `VALIDATION_FAILED` / `UNKNOWN_FIELD` (so a client cannot send `fee` or `total`) |
| Body size | Max 16 KB (`PAYLOAD_TOO_LARGE`) |

### Headers

| Header | Direction | Meaning |
| --- | --- | --- |
| `Authorization: Bearer <token>` | request | Required on every route except `/health`, `/auth/register`, `/auth/login` |
| `Idempotency-Key: <uuid>` | request | Required on `POST /transfers` |
| `X-Request-Id` | both | Accepted and echoed if it is 1–64 characters of `A–Z a–z 0–9 . _ -`; otherwise, or if absent, a new `req_` + 8-character id is generated. Also in `meta.requestId` |
| `Idempotent-Replayed: true` | response | The transfer already existed; nothing new was created |
| `Location` | response | On every 201, the new resource's path |
| `Cache-Control: no-store` | response | On every response |

### Money rules

- Amount: 10.00 to 1,000.00 USD inclusive, at most 2 decimal places.
- Fee: 3% of the amount, rounded half-up to the cent, minimum 2.00.
- Total: amount + fee. The sender's wallet is debited the total when the transfer is created.
- The server always computes fee and total; use `GET /fees/quote` to show them before sending.

| Amount | Fee | Total |
| --- | --- | --- |
| 10.00 | 2.00 | 12.00 |
| 66.66 | 2.00 | 68.66 |
| 66.67 | 2.00 | 68.67 |
| 100.00 | 3.00 | 103.00 |
| 1,000.00 | 30.00 | 1,030.00 |

## Response envelope

Every response except `GET /health` uses this shape.

| Field | Type | On success | On error |
| --- | --- | --- | --- |
| `error` | boolean | `false` | `true` |
| `status` | integer | 200 / 201 | 400–503; always equals the HTTP status |
| `code` | string | `OK`, `CREATED`, `REPLAYED` | a code from the [catalog](#error-catalog) |
| `message` | string | short confirmation | safe, human-readable reason; show it as is |
| `data` | object, array or `null` | the resource or list | `null` |
| `errors` | array | `[]` | field-level problems (validation) |
| `meta` | object | `requestId`, `timestamp` | adds `docsUrl` |
| `pagination` | object | list endpoints only | absent |

Clients switch on `code`, never on `message`; the wording of messages may change.

```ts
type Envelope<T> = {
  error: boolean;
  status: number;
  code: string;
  message: string;
  data: T | null;
  errors: FieldError[];
  meta: { requestId: string; timestamp: string; docsUrl?: string };
  pagination?: { limit: number; count: number; hasMore: boolean; nextCursor: string | null };
};

type FieldError = {
  field: string;                                   // "amount", "recipientId", "Idempotency-Key"
  location: "body" | "query" | "path" | "header";
  code: string;                                    // see field codes below
  message: string;
  context: Record<string, unknown>;                // e.g. { "min": "10.00", "max": "1000.00" }
};
```

### Success example: 201 Created

```json
{
  "error": false,
  "status": 201,
  "code": "CREATED",
  "message": "Transfer created.",
  "data": {
    "id": "8f1c2d9e-4b7a-4c1e-9a3f-2d5e6b7c8a90",
    "customerId": "c1a2b3c4-0000-4000-8000-000000000001",
    "recipientId": "b7e4d2a1-0000-4000-8000-000000000001",
    "recipientName": "Tendai Ncube",
    "senderName": "Chipo Moyo",
    "direction": "SENT",
    "amount": "100.00",
    "fee": "3.00",
    "total": "103.00",
    "currency": "USD",
    "status": "PENDING",
    "createdAt": "2026-12-09T10:15:00Z",
    "updatedAt": "2026-12-09T10:15:00Z"
  },
  "errors": [],
  "meta": { "requestId": "req_7Hq2kL9x", "timestamp": "2026-12-09T10:15:00Z" }
}
```

### List example: 200 OK

```json
{
  "error": false,
  "status": 200,
  "code": "OK",
  "message": "2 transfers returned.",
  "data": [
    { "id": "8f1c2d9e-…", "amount": "100.00", "fee": "3.00", "total": "103.00", "status": "PENDING", "createdAt": "2026-12-09T10:15:00Z" },
    { "id": "3a9b7c1d-…", "amount": "250.00", "fee": "7.50", "total": "257.50", "status": "PAID", "createdAt": "2026-12-08T16:02:11Z" }
  ],
  "pagination": { "limit": 2, "count": 2, "hasMore": true, "nextCursor": "eyJjIjoiMjAyNi0xMi0wOFQxNjowMjoxMVoiLCJpIjoiM2E5YiJ9" },
  "errors": [],
  "meta": { "requestId": "req_Pq81zT0c", "timestamp": "2026-12-09T10:16:03Z" }
}
```

(List items are full [Transfer](#transfer) objects; shortened here.)

## Errors

### Validation error: 400

```json
{
  "error": true,
  "status": 400,
  "code": "VALIDATION_FAILED",
  "message": "2 fields are invalid.",
  "data": null,
  "errors": [
    { "field": "amount", "location": "body", "code": "OUT_OF_RANGE",
      "message": "amount must be between 10.00 and 1000.00 USD.", "context": { "min": "10.00", "max": "1000.00" } },
    { "field": "recipientId", "location": "body", "code": "INVALID_FORMAT",
      "message": "recipientId must be a UUID.", "context": {} }
  ],
  "meta": { "requestId": "req_7Hq2kL9x", "timestamp": "2026-12-09T10:15:00Z", "docsUrl": "/docs#errors-validation_failed" }
}
```

**Field codes:** `REQUIRED`, `INVALID_FORMAT`, `OUT_OF_RANGE`, `TOO_MANY_DECIMALS`, `TOO_SHORT`,
`TOO_LONG`, `UNKNOWN_FIELD`, `INVALID_VALUE`, `MALFORMED_JSON`.

- `message` says how many fields are invalid (`"1 field is invalid."`, `"2 fields are invalid."`);
  for a body that is not valid JSON it is `"The request body is not valid JSON."` and the one
  field error has `"field": "body"`, `"location": "body"`, `"code": "MALFORMED_JSON"`.
- A problem with the body as a whole (missing, or not a JSON object) uses `"field": "body"`.
- Each field appears at most once in `errors`. Query and header problems use `"location": "query"`
  or `"header"`; header names are lower-case (`"idempotency-key"`).
- `context` carries the limit that was broken: `{ "min": "10.00", "max": "1000.00" }` for a range,
  `{ "min": 12 }` / `{ "max": 100 }` for one bound or a length, `{ "maxDecimals": 2 }`, or
  `{ "allowed": ["PENDING", "PAID"] }` for `INVALID_VALUE` on an enum. Otherwise `{}`.
- `meta.docsUrl` is `/docs#errors-<code in lower case>`, the code's row in the catalog at `/docs`.
- 405 responses carry an `Allow` header listing the accepted methods.

### Business error: 409

```json
{
  "error": true,
  "status": 409,
  "code": "TRANSFER_NOT_CANCELLABLE",
  "message": "Only PENDING transfers can be cancelled; this one is PAID.",
  "data": null,
  "errors": [],
  "meta": { "requestId": "req_Zx4m2Lw8", "timestamp": "2026-12-09T10:20:41Z", "docsUrl": "/docs#errors-transfer_not_cancellable" }
}
```

### Error catalog

Codes are part of the contract: a code's meaning never changes, and new codes are only added.

| Code | HTTP | When |
| --- | --- | --- |
| `VALIDATION_FAILED` | 400 | Missing, malformed or out-of-range fields; unknown fields |
| `INVALID_CURSOR` | 400 | `cursor` cannot be decoded |
| `RECIPIENT_NOT_OWNED` | 400 | Recipient missing or belongs to another customer (same message for both) |
| `IDEMPOTENCY_KEY_REQUIRED` | 400 | `Idempotency-Key` header missing on `POST /transfers` |
| `UNAUTHENTICATED` | 401 | No token, bad signature, expired, or revoked by logout |
| `INVALID_CREDENTIALS` | 401 | Login failed; never says which part was wrong |
| `FORBIDDEN` | 403 | `customerId` in the body or path is not the logged-in customer |
| `TRANSFER_NOT_FOUND` | 404 | No transfer with that id, or it is not visible to the caller |
| `ROUTE_NOT_FOUND` | 404 | No such endpoint |
| `METHOD_NOT_ALLOWED` | 405 | Endpoint exists, wrong HTTP method |
| `EMAIL_TAKEN` | 409 | Register with an email already in use |
| `IDEMPOTENCY_KEY_REUSED` | 409 | Same key, different body |
| `INSUFFICIENT_FUNDS` | 409 | Wallet balance is below amount + fee; nothing is created |
| `TRANSFER_NOT_CANCELLABLE` | 409 | Status is not PENDING; `message` names the current status |
| `PAYLOAD_TOO_LARGE` | 413 | Body over 16 KB |
| `INTERNAL_ERROR` | 500 | Anything unexpected; only the `requestId` is returned |
| `SERVICE_UNAVAILABLE` | 503 | Database unreachable |

## Authentication

1. `POST /auth/register` creates the customer, a wallet with the starting balance (2,500.00 USD in the
   demo) and a recipient entry in both directions with every other registered customer.
2. `POST /auth/login` returns `{ accessToken, tokenType: "Bearer", expiresIn: 900 }`.
3. Send `Authorization: Bearer <accessToken>` on every other call. Tokens last 15 minutes; there are
   no refresh tokens: log in again.
4. `POST /auth/logout` revokes the token; it then gets `401 UNAUTHENTICATED` everywhere.
5. Ownership: a `customerId` in the path or body must equal the logged-in customer, otherwise
   `403 FORBIDDEN`. A transfer you cannot see returns `404 TRANSFER_NOT_FOUND`, so ids cannot be probed.

Browser clients should not hold the token in JavaScript-readable storage; the reference web app keeps
it in an httpOnly cookie on its own server and calls this API server to server.

## Pagination

- Query parameters: `limit` (default 20, max 100), `cursor` (opaque string from the previous page).
- Response: `pagination.nextCursor` is `null` when `hasMore` is `false`.
- Ordering is newest first and stable: new rows arriving mid-scroll never shift or duplicate rows.
- There is no total count.

## Idempotency

`POST /transfers` requires `Idempotency-Key: <uuid>`, one key per intended transfer.

| Situation | Response |
| --- | --- |
| First request with this key | `201 CREATED` with the new transfer |
| Same key, same body (retry, double click) | `200 REPLAYED` with the original transfer and `Idempotent-Replayed: true`; nothing new is created or debited |
| Same key, different body | `409 IDEMPOTENCY_KEY_REUSED` |
| Header missing | `400 IDEMPOTENCY_KEY_REQUIRED` |

Keys are scoped to the customer. Reuse a key only to retry the same transfer.

## Endpoints

| Method and path | Auth | Success | Errors |
| --- | --- | --- | --- |
| `GET /health` | none | 200 `{"status":"ok"}` (not enveloped) | 503 `{"status":"error","database":"unreachable"}` |
| `POST /auth/register` | none | 201 [Customer](#customer) | 400, 409 `EMAIL_TAKEN` |
| `POST /auth/login` | none | 200 [Token](#token) | 400, 401 `INVALID_CREDENTIALS` |
| `POST /auth/logout` | Bearer | 204, no body | 401 |
| `GET /me` | Bearer | 200 [Customer](#customer) | 401 |
| `GET /customers/{id}/recipients` | Bearer | 200 list of [Recipient](#recipient) | 400, 401, 403 |
| `GET /fees/quote` | Bearer | 200 [Quote](#quote) | 400, 401 |
| `POST /transfers` | Bearer + `Idempotency-Key` | 201 / 200 `REPLAYED` [Transfer](#transfer) | 400, 401, 403, 409 |
| `GET /transfers/{id}` | Bearer | 200 [Transfer](#transfer) | 400, 401, 404 |
| `GET /transfers/{id}/events` | Bearer | 200 list of [TransferEvent](#transferevent) | 400, 401, 404 |
| `PATCH /transfers/{id}/cancel` | Bearer | 200 [Transfer](#transfer) | 400, 401, 404, 409 `TRANSFER_NOT_CANCELLABLE` |
| `GET /customers/{id}/transfers` | Bearer | 200 list of [Transfer](#transfer) | 400, 401, 403 |
| `GET /customers/{id}/wallet` | Bearer | 200 [Wallet](#wallet) | 401, 403 |
| `GET /customers/{id}/wallet/entries` | Bearer | 200 list of [WalletEntry](#walletentry) | 400, 401, 403 |
| `GET /customers/{id}/summary` | Bearer | 200 [MonthlySummary](#monthlysummary) | 400, 401, 403 |

### POST /auth/register

```json
{ "fullName": "Chipo Moyo", "email": "chipo@example.com", "password": "a-long-passphrase" }
```

- `fullName`: 1–120 characters after trimming.
- `email`: valid email; unique, case-insensitive.
- `password`: 12–128 characters.

Response `201 CREATED`, message `"Account created."`, `data` = [Customer](#customer), `Location: /me`.

### POST /auth/login

```json
{ "email": "chipo@demo.wiremit.test", "password": "Demo-Pass-2026!" }
```

Response `200 OK`, message `"Logged in."`, `data` = [Token](#token). Wrong email and wrong password
give the same `401 INVALID_CREDENTIALS` with `"Email or password is incorrect."`.

### POST /auth/logout

No body. Response `204` with no body.

### GET /me

Response `200 OK`, `data` = [Customer](#customer) for the logged-in customer, including the balance.

### GET /customers/{id}/recipients

Query: `q` (optional, name search, case-insensitive), `limit`, `cursor`. Returns every other registered
customer the caller can send to, newest first like every other list (sort by name in the
UI if needed; `q` narrows the list by name).

### GET /fees/quote

Query: `amount` (required, 10.00–1,000.00, max 2 decimals). Response `data` = [Quote](#quote).

### POST /transfers

Headers: `Authorization`, `Idempotency-Key`.

```json
{ "customerId": "c1a2b3c4-0000-4000-8000-000000000001", "recipientId": "b7e4d2a1-0000-4000-8000-000000000001", "amount": "100.00" }
```

- `customerId` must be the logged-in customer (`403 FORBIDDEN`).
- `recipientId` must be one of the caller's recipients (`400 RECIPIENT_NOT_OWNED`).
- `amount` within the money rules. `fee`, `total`, `status` and any other field are rejected.
- The total is held from the sender's wallet at once; if the balance is too low the response is
  `409 INSUFFICIENT_FUNDS` and nothing is created.

Response `201 CREATED`, message `"Transfer created."`, `Location: /transfers/{id}`; or `200 REPLAYED`.

### GET /transfers/{id}

Visible to the sender and to the receiving customer. Response `data` = [Transfer](#transfer), with
`direction` from the caller's point of view.

### GET /transfers/{id}/events

Response `data` = list of [TransferEvent](#transferevent), oldest first (not paginated; at most 2 events).

### PATCH /transfers/{id}/cancel

No body. Only the sender can cancel, and only while `PENDING`. The total is refunded to the sender's
wallet in the same transaction. Response `200 OK`, message `"Transfer cancelled."`, `data` = the
cancelled [Transfer](#transfer). Cancelling twice: the second call gets `409 TRANSFER_NOT_CANCELLABLE`.

### GET /customers/{id}/transfers

Query: `status` (optional: `PENDING`, `PAID`, `FAILED`, `CANCELLED`), `direction` (optional: `sent`
(default) or `received`), `limit`, `cursor`. Newest first.

### GET /customers/{id}/wallet

Response `data` = [Wallet](#wallet).

### GET /customers/{id}/wallet/entries

Query: `limit`, `cursor`. The statement, newest first. Response `data` = list of [WalletEntry](#walletentry).

### GET /customers/{id}/summary

Query: `month` (optional, `YYYY-MM`, default the current UTC month). Response `data` =
[MonthlySummary](#monthlysummary). The summary is built asynchronously from transfer events, so it can
lag a few seconds behind; `asOf` says how fresh it is.

## Resource shapes

### Customer

```json
{
  "id": "c1a2b3c4-0000-4000-8000-000000000001",
  "fullName": "Chipo Moyo",
  "email": "chipo@demo.wiremit.test",
  "balance": "2500.00",
  "currency": "USD",
  "createdAt": "2026-12-01T08:00:00Z"
}
```

### Token

```json
{ "accessToken": "eyJhbGciOiJIUzI1NiIs…", "tokenType": "Bearer", "expiresIn": 900 }
```

### Recipient

```json
{
  "id": "b7e4d2a1-0000-4000-8000-000000000001",
  "customerId": "c1a2b3c4-0000-4000-8000-000000000002",
  "fullName": "Tendai Ncube",
  "maskedEmail": "t***@demo.wiremit.test",
  "createdAt": "2026-12-01T08:00:00Z"
}
```

`id` is the recipient entry to put in `recipientId` when sending; `customerId` is the registered
customer who receives the money.

### Quote

```json
{ "amount": "100.00", "fee": "3.00", "total": "103.00", "currency": "USD" }
```

### Transfer

```json
{
  "id": "8f1c2d9e-4b7a-4c1e-9a3f-2d5e6b7c8a90",
  "customerId": "c1a2b3c4-0000-4000-8000-000000000001",
  "recipientId": "b7e4d2a1-0000-4000-8000-000000000001",
  "senderName": "Chipo Moyo",
  "recipientName": "Tendai Ncube",
  "direction": "SENT",
  "amount": "100.00",
  "fee": "3.00",
  "total": "103.00",
  "currency": "USD",
  "status": "PENDING",
  "createdAt": "2026-12-09T10:15:00Z",
  "updatedAt": "2026-12-09T10:15:00Z"
}
```

- `customerId` is the sender. `direction` is `SENT` or `RECEIVED` from the caller's point of view.
- `status`: `PENDING`, `PAID`, `FAILED`, `CANCELLED`.

### TransferEvent

```json
{ "id": 41, "fromStatus": null, "toStatus": "PENDING", "reason": "Transfer created.", "createdAt": "2026-12-09T10:15:00Z" }
```

### Wallet

```json
{ "customerId": "c1a2b3c4-0000-4000-8000-000000000001", "balance": "2397.00", "currency": "USD", "updatedAt": "2026-12-09T10:15:00Z" }
```

### WalletEntry

```json
{
  "id": 1204,
  "entryType": "TRANSFER_HOLD",
  "amount": "-103.00",
  "balanceAfter": "2397.00",
  "currency": "USD",
  "transferId": "8f1c2d9e-4b7a-4c1e-9a3f-2d5e6b7c8a90",
  "createdAt": "2026-12-09T10:15:00Z"
}
```

| `entryType` | Sign | When |
| --- | --- | --- |
| `WELCOME_CREDIT` | + | Starting balance on register (`transferId` is `null`) |
| `TRANSFER_HOLD` | − | Amount + fee held when a transfer is created |
| `TRANSFER_REFUND` | + | Total returned when a transfer is cancelled or FAILED |
| `TRANSFER_CREDIT` | + | Amount received when a transfer to you is PAID |
| `FEE_INCOME` | + | Fee credited to the fees wallet (never shown to customers) |

### MonthlySummary

```json
{
  "customerId": "c1a2b3c4-0000-4000-8000-000000000001",
  "month": "2026-12",
  "transferCount": 3,
  "totalAmount": "450.00",
  "totalFees": "13.50",
  "currency": "USD",
  "asOf": "2026-12-09T10:15:02Z"
}
```

Counts transfers the customer sent this month that are PENDING or PAID (cancelled and failed ones are
removed again).

## Transfer lifecycle

```mermaid
stateDiagram-v2
  [*] --> PENDING: POST /transfers (total held)
  PENDING --> CANCELLED: PATCH /transfers/{id}/cancel (total refunded)
  PENDING --> PAID: settlement worker (amount to recipient)
  PENDING --> FAILED: settlement worker (total refunded)
  PAID --> [*]
  FAILED --> [*]
  CANCELLED --> [*]
```

- Only `PENDING` changes, and it changes exactly once; every change adds a [TransferEvent](#transferevent).
- In the demo, settlement runs about 60 seconds after creation (`SETTLEMENT_DELAY_SECONDS`).
- The simulated provider fails amounts ending in `.13` (for example `50.13`); all others become `PAID`.

## Demo data

All seeded customers use the password `Demo-Pass-2026!` and start with 2,500.00 USD.

| Name | Email |
| --- | --- |
| Chipo Moyo | `chipo@demo.wiremit.test` |
| Tendai Ncube | `tendai@demo.wiremit.test` |
| Rudo Dube | `rudo@demo.wiremit.test` |
| Farai Sibanda | `farai@demo.wiremit.test` |

## Changelog

| Date | Change |
| --- | --- |
| 2026-12-09 | v1 written contract-first from the design. Defines `Customer.balance`, `Recipient.maskedEmail`, `Transfer.senderName`, `recipientName`, `direction`, and the `TransferEvent`, `WalletEntry` and `MonthlySummary` shapes that the design left open |
| 2026-12-09 | `X-Request-Id`: an incoming id is echoed only if it is 1–64 safe characters (`A–Z a–z 0–9 . _ -`); anything else is replaced by a generated `req_` id, so client values cannot inject into logs or headers |
| 2026-12-09 | `GET /customers/{id}/recipients` is ordered newest first (by `createdAt`, then `id`) instead of by name, so every list uses the same cursor and ordering rule |
| 2026-12-09 | Errors: documented how validation errors are reported (summary message, `field: "body"` for whole-body and malformed-JSON problems, one entry per field, `context` keys `min`, `max`, `maxDecimals`, `allowed`), the `docsUrl` anchor format and the `Allow` header on 405. The validation example message now starts with the field name as sent (`amount must be ...`, was `Amount must be ...`). No code, status or envelope key changed |
| 2026-12-10 | Base URL (production) added: `https://wiremit-api.onrender.com`. API is deployed and all 41 E2E tests pass against production |
