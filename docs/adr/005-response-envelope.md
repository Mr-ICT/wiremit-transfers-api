# ADR 005: Uniform response envelope

## Status

Accepted

## Context

API clients (the web app, curl users, reviewers) need a predictable response shape. Errors need
machine-readable codes, field-level detail for validation, and human-readable messages.

## Decision

Every response except `GET /health` uses a fixed envelope:

```json
{
  "error": false,
  "status": 200,
  "code": "OK",
  "message": "...",
  "data": { ... },
  "errors": [],
  "meta": { "requestId": "req_...", "timestamp": "..." }
}
```

- `code` is a stable string from a documented catalog; clients switch on it.
- `message` is human-readable and may change; clients display it but never branch on it.
- `errors` carries field-level validation problems with `field`, `location`, `code`, `context`.
- List endpoints add `pagination` with `limit`, `count`, `hasMore`, `nextCursor`.

Controllers return only `ok()`, `created()`, `replayed()`, `page()`. Domain errors are `AppError`
subclasses with a code; a middleware maps them to the envelope.

## Consequences

- The web app has one response parser for every endpoint.
- New error codes are additive; existing codes never change meaning.
- Slightly more bytes per response, but predictability is worth it.
