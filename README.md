*This project has been created as part of the 42 curriculum by MukhammadIbrokhimov, WaPoco, Gmasfisch, ca-atcode, habibma.*

# ft_transcendence

## Description

A multiplayer Pong web application: users sign up, play live Pong against each other locally and remotely, against an AI opponent, and in tournaments. Built as a React SPA in front of a Django backend with WebSockets, PostgreSQL and Redis, all behind an HTTPS nginx proxy and started with one command.

_TODO (SCRUM-n): final feature overview once S4 is feature-complete._

## Instructions

### Prerequisites

- Docker 24 or newer with the Compose v2 plugin (`docker compose version`)
- `make`
- Port 8443 free on the host (or set another `HTTPS_PORT` in `.env`)
- For `make lint` / `make test`: `uv` and `pnpm` 10 on the host

### Configuration

Optional: `cp .env.example .env` and edit it. `make up` creates `.env` from `.env.example` if it is missing. The example values are for local development only; never commit `.env`. If you change `HTTPS_PORT`, update `CSRF_TRUSTED_ORIGINS` to match.

### Run

```
make up
```

Open <https://localhost:8443> and accept the self-signed certificate warning (the certificate is generated on first start). The page shows the backend health, and `https://localhost:8443/api/health` returns `{"status":"ok","db":"ok"}`.

### Other commands

| Command | What it does |
|---|---|
| `make smoke` | checks `/api/health` and `/` through the proxy (waits up to 90 s) |
| `make logs` / `make ps` | follow logs / list containers |
| `make test` | backend pytest (in a container on the compose network) and frontend vitest |
| `make lint` | ruff + mypy and eslint + prettier + tsc |
| `make down` | stop the stack, keep the database |
| `make clean` | stop the stack and delete volumes (database, certificate) |
| `make re` | `make clean` then `make up` |

## Resources

- Subject: [`docs/subject.pdf`](docs/subject.pdf) (v21.2)
- Project brief: [`docs/idea.md`](docs/idea.md)
- Architecture decisions: [`docs/adr/`](docs/adr/)
- Deployment notes: [`docs/deployment.md`](docs/deployment.md)

**AI usage:** _TODO (SCRUM-n): which AI tools were used, for which tasks and parts of the project._

## Team Information

| Member | Role |
|---|---|
| MukhammadIbrokhimov | Tech Lead / Architect, Product Owner, Scrum Master |
| WaPoco | Developer: game engine, remote play, AI opponent |
| Gmasfisch | Developer: auth, user management, OAuth, real-time infrastructure |
| ca-atcode | Developer: database schema, ORM, REST API, statistics |
| habibma | Developer: frontend, game rendering, legal pages |

_TODO (SCRUM-n): responsibilities in detail._

## Project Management

Planning lives in Jira (project `SCRUM`, one-week sprints S0 to Freeze, 2026-11-16 to 2026-12-31); pull requests and review in GitHub. Branches `feat/SCRUM-12-short-desc`, PR titles `SCRUM-12: ...`, Conventional Commits.

_TODO (SCRUM-n): meeting cadence, tools and how work was split._

## Technical Stack

- Frontend: React 19, TypeScript, Vite, Tailwind CSS 4, React Router
- Backend: Python 3.13, Django 5.2 LTS, Django REST Framework, Channels on uvicorn
- Database: PostgreSQL 17 via the Django ORM; Redis 7 as the Channels layer
- Infra: Docker Compose, nginx TLS proxy on `https://localhost:8443`

_TODO (SCRUM-n): justification of each major choice._

## Database Schema

_TODO (SCRUM-n): schema diagram, tables and relations._

## Features List

_TODO (SCRUM-n): features with owner per feature._

## Modules

| Module | Type | Pts | Owner |
|---|---|---|---|
| Web-based game (Pong) | Major | 2 | WaPoco (engine) + habibma (render) |
| Remote players | Major | 2 | WaPoco |
| AI opponent | Major | 2 | WaPoco |
| Real-time features (WebSockets) | Major | 2 | Gmasfisch |
| Tournament system | Minor | 1 | Gmasfisch (backend) + habibma (UI) |
| Game customization | Minor | 1 | habibma (UI/themes) + WaPoco (engine hooks) |
| Standard user management | Major | 2 | Gmasfisch + habibma |
| OAuth 2.0 (GitHub) | Minor | 1 | Gmasfisch |
| Frameworks frontend + backend | Major | 2 | all |
| ORM | Minor | 1 | ca-atcode |
| Game statistics & match history | Minor | 1 | ca-atcode + habibma |
| **Total** | | **17** | |

_TODO (SCRUM-n): implementation notes and justification per module._

## Individual Contributions

_TODO (SCRUM-n): per-member contributions and challenges faced._
