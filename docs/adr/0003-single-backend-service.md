# 0003 Single backend service

Status: Accepted (2026-11-13)

## Context

Microservices earn no module points we need and cost weeks of plumbing.

## Decision

One backend service. The game loop runs as an asyncio task inside Channels: server-authoritative, 60 Hz.

## Consequences

Simple deploy and debugging. The game loop shares the backend's event loop, so blocking code in consumers is forbidden.
