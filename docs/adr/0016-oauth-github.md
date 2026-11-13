# 0016 OAuth via GitHub

Status: Accepted (2026-11-14)

## Context

The OAuth module allows any provider; the whole team already has GitHub accounts.

## Decision

OAuth 2.0 with GitHub, not 42 intra. The OAuth App's client id and secret come from `.env`, never committed.

## Consequences

Callback is `https://localhost:8443/api/auth/github/callback`; the OAuth App must exist before the S2 OAuth ticket.
