# 0013 Session authentication

Status: Accepted (2026-11-13)

## Context

SPA and API share one origin through nginx; WebSockets must know the logged-in user.

## Decision

Django sessions with the CSRF cookie, same origin via nginx; no JWT.

## Consequences

Built-in, secure defaults; Channels' `AuthMiddlewareStack` reads the same session. The frontend must send the CSRF token on unsafe requests.
