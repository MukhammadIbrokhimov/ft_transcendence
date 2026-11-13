# 0005 Redis channel layer

Status: Accepted (2026-11-13)

## Context

Game and presence events must broadcast to groups across workers and survive a backend restart.

## Decision

Redis 7 as the Channels layer (channels-redis).

## Consequences

Group broadcast works across workers. One more container to run and health-check.
