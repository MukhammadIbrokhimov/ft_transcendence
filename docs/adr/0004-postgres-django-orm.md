# 0004 PostgreSQL + Django ORM

Status: Accepted (2026-11-13)

## Context

We need relations, concurrent writes without races, and the ORM module.

## Decision

PostgreSQL 17 accessed only through the Django ORM with migrations.

## Consequences

Transactions and constraints handle concurrency; the ORM module comes for free. Raw SQL is avoided.
