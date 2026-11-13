# 0001 Monorepo

Status: Accepted (2026-11-13)

## Context

Five people build a frontend, a backend and infra that change together; separate repos would split API and UI changes across PRs and CI pipelines.

## Decision

One repository with `frontend/`, `backend/`, `infra/` and `docs/`.

## Consequences

A feature touching API and UI lands in one PR with one CI run. CI must skip jobs for untouched areas to stay fast.
