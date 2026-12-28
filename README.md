*This project has been created as part of the 42 curriculum by MukhammadIbrokhimov, WaPoco, Gmasfisch, ca-atcode, habibma.*

# ft_transcendence

## Description

Multiplayer Pong in the browser. Sign up, then play friends locally or online, play the AI, or join a tournament.

It's a React app on top of a Django backend. WebSockets, PostgreSQL and Redis, all behind an HTTPS nginx proxy. One command starts everything.

_TODO (SCRUM-27): final feature overview once S4 is feature-complete._

## Instructions

### You need

- Docker 24+ with Compose v2 (`docker compose version`)
- `make`
- Port 8443 free (or pick another `HTTPS_PORT` in `.env`)
- For `make lint` / `make test`: `uv` and `pnpm` 10

### Config

`make up` creates `.env` from `.env.example` if it's missing. Want to tweak it? `cp .env.example .env` and edit. The values are for local dev only. Never commit `.env`. If you change `HTTPS_PORT`, change `CSRF_TRUSTED_ORIGINS` too.

### Run

```
make up
```

Open <https://localhost:8443> and click through the self-signed cert warning. `https://localhost:8443/api/health` should return `{"status":"ok","db":"ok"}`.

### Other commands

| Command | What it does |
|---|---|
| `make smoke` | checks `/api/health` and `/` through the proxy (waits up to 90 s) |
| `make stress` | 3 users play an online and a local match at once, twice, adding each other as friends while matches end; checks friends, notifications, stats and history (needs `make up`, leaves 3 `stress_*` users behind) |
| `make seed` | Populate the development database with demo users, friendships, friend requests, and matches. Safe to run multiple times. |
| `make logs` / `make ps` | follow logs / list containers |
| `make test` | backend pytest and frontend vitest (leaves `db` running; `make down` stops it) |
| `make lint` | ruff, mypy, eslint, prettier, tsc |
| `make down` | stop everything, keep the database |
| `make clean` | stop everything and delete volumes (database, cert) |
| `make re` | `make clean` then `make up` |
| `make api-types` | Generate frontend TypeScript types from the backend OpenAPI schema (requires the backend container running) |
| `make api-types-check` | Regenerate types and check that they match the committed version |

## Resources

**AI usage:** _TODO (SCRUM-81): which AI tools were used, for which tasks and parts of the project._

## Team Information

| Member | Role |
|---|---|
| [MukhammadIbrokhimov](https://github.com/MukhammadIbrokhimov) | Tech Lead / Architect, Product Owner, Scrum Master |
| [WaPoco](https://github.com/WaPoco) | Developer: game engine, remote play, AI opponent |
| [Gmasfisch](https://github.com/Gmasfisch) | Developer: auth, user management, OAuth, real-time infrastructure |
| [ca-atcode](https://github.com/ca-atcode) | Developer: database schema, ORM, REST API, statistics |
| [habibma](https://github.com/habibma) | Developer: frontend, game rendering, legal pages |

_TODO (SCRUM-26): responsibilities in detail._

## Project Management

We plan in Jira (project `SCRUM`). One-week sprints, S0 to Freeze, 2026-11-16 to 2026-12-31. PRs and reviews happen on GitHub.

Branches look like `feat/SCRUM-12-short-desc`, PR titles like `SCRUM-12: ...`. Branch commits use Conventional Commits; the squash commit on `main` takes the PR title.

_TODO (SCRUM-26): meeting cadence, tools and how work was split._

## Technical Stack

- Frontend: React 19, TypeScript, Vite, Tailwind CSS 4, React Router
- Backend: Python 3.13, Django 5.2 LTS, Django REST Framework, Channels on uvicorn
- Database: PostgreSQL 17 via the Django ORM, Redis 7 for Channels
- Infra: Docker Compose, nginx TLS proxy on `https://localhost:8443`
- HTTPS only: the proxy's TLS port (`HTTPS_PORT`) is the only published port. The API, WebSockets (`wss://`) and the OAuth callback all go through it, plain `http://` on that port redirects to `https://`, and session and CSRF cookies are `Secure`. `make smoke` checks this.

_TODO (SCRUM-26): justification of each major choice._

## Database Schema

_TODO (SCRUM-51): schema diagram, tables and relations._

## Features List

_TODO (SCRUM-27): features with owner per feature._

### Remote matchmaking

- Send `{"type":"join","mode":"online"}` on the authenticated `/ws/game/` WebSocket to join the first-come, first-served queue for your settings. The server sends `waiting` while queued and `matched` with `match_id` and `side` (`left` or `right`) when paired. A failed pairing can send `waiting` again.
- Both local and online `join` messages accept an optional `settings` object with `ball_speed` (2–10), `paddle_height` (integer, 50–200), `power_ups` (boolean hook for power-up logic), and `map` (`classic`, 800×600, or `wide`, 960×480). Omitted fields use the defaults of 5, 100, `false`, and `classic`. Invalid settings receive `invalid_settings`. The server includes the effective settings and dimensions in `state.settings` so clients can render the chosen court and paddles.
- Tournament matches use the same socket: send `{"type":"join","mode":"tournament","match_id":12}` with the `match_id` from the `tournament_match_ready` notification (see `docs/AUTH_API.md`). Only the two players of that match can join, and only while it is still pending. Your side comes from your seat in the bracket, not from who joins first: slot 1 plays `left`, slot 2 plays `right` (in round one, the player who registered first in each pair gets slot 1; in later rounds, the winner of the match with the smaller id does). The first player gets `waiting`; when the opponent joins, both get `matched` and the game starts. When it ends, the winner moves on to the next match automatically. `cannot_join` means it is not your match, not a tournament match, not ready yet (the opponent isn't known) or already played. `already_queued` means you are already waiting for this match (for example in another tab). While waiting for a tournament match, `online` joins are ignored; send `leave` or close the socket to stop waiting.
If your opponent doesn't join within 2 minutes of you starting to wait, you win by forfeit (`end` with `"reason": "forfeit"`, score 0-0) and move on in the bracket; if nobody joins, the match stays pending. If your waiting opponent is meanwhile playing another game in a different tab, that tab gets `already_in_match` and you wait instead.
Each socket plays one match: to join your next match, open a new socket (a `join` on a socket that already finished a match gets `socket_used`).
- Every `input` requires `left` and `right` integers (`-1`, `0`, or `1`). Put your direction in the field for your assigned side, for example `{"type":"input","left":0,"right":1,"input_seq":0}` for the right player. Once a player starts numbering inputs, the server accepts only strictly increasing safe nonnegative `input_seq` values from that player.
- Online `state` messages have a `state_seq` starting at `0` and `input_ack` with the latest input sequence applied per side (`null` until numbered input arrives). The browser buffers about 50 ms for interpolation. Send `{"type":"leave"}` to leave or forfeit immediately, or to retry saving after a `match_save_failed` error. The server sends `end` after a successful save. Duplicate joins receive `already_queued` or `already_in_match` errors.
- When a socket disconnects during an online match, the server freezes play and sends `paused` to the remaining player. Reconnect with the same account and send `{"type":"resume","match_id":123}` within 15 seconds. If the previous socket is still attached, `resume_pending` tells the client to retry. Once both players are connected, the server sends `resumed` with each player's `side` and last `input_ack`, then continues the same match. The first player whose deadline expires loses by forfeit. The browser remembers the match across reloads in the same tab and offers Leave again once connected.
- Queues and active game rooms are held in memory and require one backend instance with one Uvicorn worker.

## Modules

| Module | Type | Pts | Owner |
|---|---|---|---|
| Web-based game (Pong) | Major | 2 | [WaPoco](https://github.com/WaPoco) (engine) + [habibma](https://github.com/habibma) (render) |
| Remote players | Major | 2 | [WaPoco](https://github.com/WaPoco) |
| AI opponent | Major | 2 | [WaPoco](https://github.com/WaPoco) |
| Real-time features (WebSockets) | Major | 2 | [Gmasfisch](https://github.com/Gmasfisch) |
| Tournament system | Minor | 1 | [Gmasfisch](https://github.com/Gmasfisch) (backend) + [habibma](https://github.com/habibma) (UI) |
| Game customization | Minor | 1 | [habibma](https://github.com/habibma) (UI/themes) + [WaPoco](https://github.com/WaPoco) (engine hooks) |
| Standard user management | Major | 2 | [Gmasfisch](https://github.com/Gmasfisch) + [habibma](https://github.com/habibma) |
| OAuth 2.0 (GitHub) | Minor | 1 | [Gmasfisch](https://github.com/Gmasfisch) |
| Frameworks frontend + backend | Major | 2 | all |
| ORM | Minor | 1 | [ca-atcode](https://github.com/ca-atcode) |
| Game statistics & match history | Minor | 1 | [ca-atcode](https://github.com/ca-atcode) + [habibma](https://github.com/habibma) |
| **Total** | | **17** | |

_TODO (SCRUM-27, SCRUM-52, SCRUM-80): implementation notes and justification per module._

## Individual Contributions

_TODO (SCRUM-27): per-member contributions and challenges faced._
