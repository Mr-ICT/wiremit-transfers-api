# ADR 004: JWT authentication with Argon2id

## Status

Accepted

## Context

The API needs authentication. The reference web app calls the API server-to-server, so cookies are
not needed. Tokens must be short-lived and revocable.

## Decision

- Passwords hashed with Argon2id (via `argon2-cffi`).
- Login returns a JWT (HS256, 15-minute lifetime, no refresh tokens).
- Every protected route verifies the token and checks the `jti` against `revoked_tokens`.
- Logout inserts the `jti` into `revoked_tokens`; the token is then rejected everywhere.
- Same 401 for wrong email or wrong password (no user enumeration). A dummy hash check runs when
  the email is unknown, so timing does not leak whether the account exists.

## Consequences

- Simple, stateless auth for an MVP. No OAuth, no refresh flow.
- Revocation requires a database check on every request; acceptable at this scale.
- 15-minute lifetime limits exposure if a token is leaked.
- HS256 is symmetric: the secret must be at least 32 bytes and never committed.
