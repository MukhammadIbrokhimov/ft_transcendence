# 0010 Tooling

Status: Accepted (2026-11-13)

## Context

Five people need the same lint, format, type and test commands locally and in CI.

## Decision

Backend: uv, ruff (lint + format), mypy + django-stubs, pytest-django. Frontend: Node 24 LTS, pnpm 10, ESLint 9, Prettier, `tsc --noEmit`, Vitest.

## Consequences

Fast, reproducible checks; CI runs exactly the local commands.
