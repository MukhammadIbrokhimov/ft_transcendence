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

The application uses PostgreSQL 17 with the Django ORM to store users, friendships, matches, tournaments, player statistics, and achievements.

### Entity Relationship Diagram

The diagram shows the main application tables, their key fields, and relationships.

```mermaid
erDiagram
    USER {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar display_name
        varchar password
        bigint github_id UK
        varchar photo
    }

    FRIENDSHIP {
        bigint id PK
        bigint user_1_id FK
        bigint user_2_id FK
        timestamp created_at
    }

    FRIEND_REQUEST {
        bigint id PK
        bigint sender_id FK
        bigint receiver_id FK
        timestamp created_at
    }

    MATCH {
        bigint id PK
        varchar play_mode
        varchar game_mode
        varchar status
        varchar end_reason
        bigint tournament_id FK
        bigint next_match_id FK
        integer round_number
        timestamp started_at
        timestamp finished_at
    }

    MATCH_PLAYER {
        bigint id PK
        bigint match_id FK
        bigint user_id FK
        smallint slot
        varchar player_type
        varchar guest_name
        integer score
        boolean is_winner
    }

    TOURNAMENT {
        bigint id PK
        varchar name
        varchar state
        integer number_of_players
        bigint winner_user_id FK
    }

    TOURNAMENT_PARTICIPANT {
        bigint id PK
        bigint tournament_id FK
        bigint user_id FK
        timestamp registered_at
    }

    PLAYER_STATS {
        bigint id PK
        bigint user_id FK,UK
        integer wins
        integer losses
    }

    ACHIEVEMENT {
        bigint id PK
        varchar code UK
        varchar name
        varchar description
    }

    USER_ACHIEVEMENT {
        bigint id PK
        bigint user_id FK
        bigint achievement_id FK
        timestamp unlocked_at
    }

    USER ||--o{ FRIENDSHIP : user_1
    USER ||--o{ FRIENDSHIP : user_2
    USER ||--o{ FRIEND_REQUEST : sender
    USER ||--o{ FRIEND_REQUEST : receiver
    USER |o--o{ MATCH_PLAYER : plays
    MATCH ||--o{ MATCH_PLAYER : contains
    TOURNAMENT |o--o{ MATCH : includes
    MATCH |o--o{ MATCH : next_match
    USER |o--o{ TOURNAMENT : winner
    USER ||--o{ TOURNAMENT_PARTICIPANT : registers
    TOURNAMENT ||--o{ TOURNAMENT_PARTICIPANT : has
    USER ||--o| PLAYER_STATS : has
    USER ||--o{ USER_ACHIEVEMENT : unlocks
    ACHIEVEMENT ||--o{ USER_ACHIEVEMENT : awarded
```

### Main Tables

| Table | Purpose | Key fields and types |
|---|---|---|
| `users_user` | User accounts and profiles | `id` (BIGINT, PK), `username` (VARCHAR(150), unique), `email` (VARCHAR(254), unique), `display_name` (VARCHAR(150)), `password` (VARCHAR(128)), `github_id` (BIGINT, nullable, unique) |
| `users_friendship` | Accepted friendships | `user_1_id`, `user_2_id` (BIGINT, FK), `created_at` (TIMESTAMP) |
| `users_friendrequest` | Pending friend requests | `sender_id`, `receiver_id` (BIGINT, FK), `created_at` (TIMESTAMP) |
| `users_match` | Match configuration, status, and result | `play_mode` (VARCHAR(10)), `game_mode` (VARCHAR(20)), `status` (VARCHAR(20)), `end_reason` (VARCHAR(10), nullable), `tournament_id`, `next_match_id` (BIGINT, nullable FK), `started_at`, `finished_at` (TIMESTAMP, nullable) |
| `users_matchplayer` | Match participants and scores | `match_id` (BIGINT, FK), `user_id` (BIGINT, nullable FK), `slot` (SMALLINT), `player_type` (VARCHAR(10)), `score` (INTEGER), `is_winner` (BOOLEAN) |
| `users_tournament` | Tournament configuration and winner | `name` (VARCHAR(150)), `state` (VARCHAR(20)), `number_of_players` (INTEGER), `winner_user_id` (BIGINT, nullable FK) |
| `users_tournamentparticipant` | Tournament registrations | `tournament_id`, `user_id` (BIGINT, FK), `registered_at` (TIMESTAMP) |
| `users_playerstats` | Online match statistics | `user_id` (BIGINT, unique FK), `wins`, `losses` (INTEGER) |
| `users_achievement` | Available achievements | `code` (VARCHAR(20), unique), `name` (VARCHAR(100)), `description` (VARCHAR(255)) |
| `users_userachievement` | Unlocked achievements | `user_id`, `achievement_id` (BIGINT, FK), `unlocked_at` (TIMESTAMP) |

All tables have an `id` primary key. Only key fields are listed for readability.

### Relationships and Constraints

- **User accounts:** Email addresses and display names are unique regardless of letter case.
- **Users and friendships:** Friendships connect two users through `user_1_id` and `user_2_id`. User IDs are stored in ascending order, and each pair must be unique. Friend requests also prevent duplicate pending requests between the same two users.
- **Matches and players:** Each match is designed for two participants, represented by `MatchPlayer` rows. Each participant occupies a unique slot and can be a registered user, guest, or AI opponent.
- **Tournaments:** A tournament has many registrations and can contain multiple matches. Each user can register only once per tournament. Matches can also reference their next match in the tournament bracket.
- **Player statistics:** Each registered user can have at most one `PlayerStats` record containing their online wins and losses.
- **Achievements:** Each achievement has a unique code. `UserAchievement` links users to unlocked achievements, with a unique `(user_id, achievement_id)` constraint to prevent duplicate unlocks.

The diagram covers the application's `users` models. Django's built-in authentication, permissions, sessions, and migration-tracking tables are omitted for clarity.

The database schema is maintained in `backend/users/migrations/`.

## Features List

_TODO (SCRUM-27): features with owner per feature._

### AI opponent

Choose **Play vs AI** to control the left paddle against the server's right paddle. The AI estimates incoming shots from snapshots taken at most once per second and simulates holding and releasing movement keys, with reaction delays and aiming mistakes. Clients can start this local mode with `{"type":"join","mode":"ai"}` and the optional game settings below.

### Remote matchmaking

- Send `{"type":"join","mode":"online"}` on the authenticated `/ws/game/` WebSocket to join the first-come, first-served queue for your settings. The server sends `waiting` while queued and `matched` with `match_id` and `side` (`left` or `right`) when paired. A failed pairing can send `waiting` again.
- Local, online and `ai` `join` modes accept an optional `settings` object with `ball_speed` (2–10), `paddle_height` (integer, 50–200), `power_ups` (boolean hook for power-up logic), and `map` (`classic`, 800×600, or `wide`, 960×480). Omitted fields use the defaults of 5, 100, `false`, and `classic`. Invalid settings receive `invalid_settings`. The server includes the effective settings and dimensions in `state.settings` so clients can render the chosen court and paddles.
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

_TODO (SCRUM-27, SCRUM-80): implementation notes and justification per module._

### Object-Relational Mapping (ORM)

The backend uses Django's ORM with PostgreSQL to manage application data through Python models and QuerySets instead of raw SQL.

The database models are defined in `backend/users/models.py`, with schema changes tracked in `backend/users/migrations/`.

The database health check uses a simple `SELECT 1` query to verify connectivity. CI checks for missing migrations using `makemigrations --check --dry-run`.

## Individual Contributions

_TODO (SCRUM-27): per-member contributions and challenges faced._
