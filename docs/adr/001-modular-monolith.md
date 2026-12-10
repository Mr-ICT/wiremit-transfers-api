# ADR 001: Modular monolith

## Status

Accepted

## Context

The API is small enough for one service but needs clear boundaries so each domain area can be
understood, tested and potentially extracted independently.

## Decision

Structure the codebase as a modular monolith: one deployable with five feature modules (`auth`,
`customers`, `wallets`, `transfers`, `reporting`) plus `shared`. Each module exposes a public
`api.py`; cross-module imports go through it. import-linter enforces the boundaries in CI.

## Consequences

- Each module can be reasoned about in isolation.
- Extracting a module into a service later requires only replacing the in-process call with an RPC.
- The import-linter contract catches accidental coupling early.
- More files and directories than a flat layout, but each is small.
