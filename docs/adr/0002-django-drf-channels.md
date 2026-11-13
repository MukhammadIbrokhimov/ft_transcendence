# 0002 Django + DRF + Channels backend

Status: Accepted (2026-11-13)

## Context

The subject names Django; we need hashed+salted password auth, a REST API and WebSockets.

## Decision

Python 3.13, Django 5.2 LTS, Django REST Framework and Channels, served by uvicorn (ASGI).

## Consequences

Auth and password hashing come built in; HTTP and WebSocket share one process and one session. The team must learn Channels' async model.
