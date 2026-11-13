# 0008 Validation on both sides

Status: Accepted (2026-11-13)

## Context

The subject requires validation of every input on both frontend and backend.

## Decision

DRF serializers validate on the server; zod schemas mirroring them validate on the client.

## Consequences

Users get instant feedback and the server never trusts the client. Two schemas must be kept in sync.
