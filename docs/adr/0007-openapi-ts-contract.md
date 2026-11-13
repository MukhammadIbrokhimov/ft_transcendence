# 0007 OpenAPI to TypeScript contract

Status: Accepted (2026-11-13)

## Context

Python and TypeScript must agree on request and response shapes without hand-copied types.

## Decision

drf-spectacular generates the OpenAPI schema; openapi-typescript generates frontend types from it.

## Consequences

One source of truth for the API. Types must be regenerated whenever a serializer changes.
