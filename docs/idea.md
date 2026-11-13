# ft_transcendence — Project Idea & Setup Brief

Written 2026-11-13. Source of truth for requirements: `en.subject.pdf` (ft_transcendence v21.2).

## 1. What we are building

A multiplayer **Pong** web application (the classic transcendence path): users sign up, play live
Pong against each other (locally and remotely), and the app reaches **at least 14 module points**
(target ~17 to survive modules that fail evaluation; bonus caps at +5).

**Hard deadline: project complete and evaluation-ready by 2026-12-31.** That is ~7 weeks from today,
with Christmas inside the window — plan reduced capacity Dec 24–26.

## 2. Team and roles

| Person | GitHub | Role | Owns |
|---|---|---|---|
| Team lead (repo owner) | (the `gh`-logged-in account) | Tech Lead / Architect, PM / Scrum Master, PO | Architecture, task breakdown, Jira + GitHub Project, PR review, CI/CD, deployment |
| WaPoco | https://github.com/WaPoco | Developer — backend game | Game engine/logic, server-authoritative game loop, real-time sync, AI opponent, tournament logic |
| Gmasfisch | https://github.com/Gmasfisch | Developer — backend | Auth, user management, OAuth/2FA, chat/friends, other non-game backend |
| ca-atcode | https://github.com/ca-atcode | Developer — API & database | DB schema, migrations, ORM, REST API contracts, public API if chosen |
| habibma | https://github.com/habibma | Developer — frontend | Entire frontend: UI, game rendering, pages incl. Privacy Policy / ToS, i18n/a11y if chosen |

The subject requires these roles documented in README.md, and **every member must have commits and be
able to explain their part**. The lead bootstraps scaffolding; feature work belongs to the owners above.

Known facts: evaluation machine is Linux; no code exists yet; all members experienced; availability
flexible through December; Jira project is configured for sprints but has no sprints or tasks.

## 3. Non-negotiable constraints from the subject (rejection if missed)

- Web app with frontend, backend, database.
- Runs with **one command** via containers (Docker / docker compose).
- Latest stable **Chrome**; **zero JS warnings/errors** in browser console.
- **HTTPS** for every connection reaching the backend (internal container traffic may be plain).
- `.env` git-ignored + `.env.example` committed; no secrets in repo.
- Clear DB schema with relations.
- Email + password signup/login, hashed + salted passwords.
- Validation of all inputs on **both** frontend and backend.
- **Multi-user**: concurrent users, real-time updates, no race conditions.
- Accessible, non-placeholder **Privacy Policy** and **Terms of Service** pages (footer links).
- Frontend responsive, uses a CSS framework/styling solution.
- Git history: meaningful commits from all members.
- README.md with the exact first italic line and all sections in subject chapter VI
  (Description, Instructions, Resources incl. AI usage, Team Information, Project Management,
  Technical Stack, Database Schema, Features List, Modules with points, Individual Contributions).

## 4. Module plan (candidate — final choice made in dev-cycle session)

Subject's reference Pong path (14 pts):

| Module | Type | Pts | Owner (proposed) |
|---|---|---|---|
| Web-based game (Pong) | Major | 2 | WaPoco + habibma |
| Remote players | Major | 2 | WaPoco |
| Tournament system | Minor | 1 | WaPoco |
| Game customization | Minor | 1 | WaPoco + habibma |
| Standard user management | Major | 2 | Gmasfisch + habibma |
| OAuth 2.0 (42 / GitHub) | Minor | 1 | Gmasfisch |
| Frameworks frontend + backend | Major | 2 | all |
| ORM | Minor | 1 | ca-atcode |
| AI opponent | Major | 2 | WaPoco |

Buffer candidates (pick ~3 pts): real-time WebSockets (Major, nearly free with remote play),
game statistics & match history (Minor), 2FA (Minor), user interaction: chat/profile/friends (Major),
public API (Major, fits ca-atcode), multiple languages (Minor).

## 5. Stack — open, decided in dev-cycle session

Not decided yet. The dev-cycle session grills the lead and picks frontend framework, backend framework
(single service vs. separate game service), database, ORM, real-time transport, reverse proxy/TLS,
lint/format/test tooling. Selection criteria: team familiarity, counts as a "framework" per subject,
fits 7 weeks, easy to containerize.

## 6. What the dev-cycle session must deliver (setup only, no features)

### 6.1 GitHub repository
- **Private** repo created via `gh` under the lead's account; description + topics.
- Collaborators invited: WaPoco, Gmasfisch, ca-atcode, habibma (write access).
- `main` protected (branch protection or ruleset): no direct pushes, PR required,
  ≥1 approving review (lead owns infra/.github and reviews all; area owners own their folders so
  the lead's own PRs can be approved by a teammate — GitHub forbids self-approval), required status checks = CI, branch up to date,
  linear history / squash merge, no force-push, no deletion, conversations resolved.
  Note: protection on private repos needs GitHub Pro (free via GitHub Student Pack) — verify.
- Repo skeleton for the chosen stack: `frontend/`, `backend/` (or services), `infra/`
  (reverse proxy, TLS certs generation), `docs/`, `docker-compose.yml`, `Makefile`
  (`make up` = single command), `.env.example`, `.gitignore`, `.editorconfig`.
- Every service containerized; `make up` brings up the whole stack over HTTPS
  (self-signed cert locally) with a hello-world page and backend health endpoint.
- `README.md` skeleton with all subject-required sections (first italic line with logins).
- `CONTRIBUTING.md` — short guide: branch naming tied to Jira keys
  (e.g. `feat/TR-12-paddle-physics`, `fix/…`, `chore/…`), commit message convention,
  how to open a PR, PR template, review rules, how to run lint/tests locally.
- `.github/`: PR template, issue templates, `CODEOWNERS`, dependabot (optional).

### 6.2 CI (GitHub Actions)
- On every PR and push to `main`: lint, format check, type check, unit tests, build for each
  service, `docker compose build`, optional smoke test (`compose up` + health check).
- Fast and required as status checks in branch protection.
- CD (dev/prod deploy) is **later** — leave a placeholder workflow / doc note only.

### 6.3 Jira
- Existing project (key/URL given by lead); API token read from **1Password** via `op` CLI —
  never written to disk, repo, or logs.
- Create: epics per area (Infra/DevOps, Auth & Users, Database & API, Game Engine, Remote/Real-time,
  Frontend, each chosen module, Docs/README/Legal pages, Evaluation prep).
- Weekly sprints from setup through Dec 31, with goals; stories/tasks with acceptance criteria,
  assignee per ownership table, due dates, story points optional.
- Look up assignees' Jira account IDs (teammates must already be in the Jira site — verify).

### 6.4 GitHub Project
- Project board linked to the repo (Backlog / In progress / In review / Done), mirroring
  sprint scope, or linked to Jira via issue keys in branch/PR names. Dev-cycle picks one
  source of truth (Jira) and keeps GitHub Project as the PR/review view.

## 7. Proposed timeline skeleton (dev-cycle refines)

| Sprint | Dates | Goal |
|---|---|---|
| S0 | Nov 16 – Nov 22 | Repo, CI, Docker/HTTPS skeleton, DB schema v1, auth skeleton, UI shell |
| S1 | Nov 23 – Nov 29 | Signup/login end-to-end, local Pong playable, user profile |
| S2 | Nov 30 – Dec 6 | Remote play over WebSockets, match persistence, OAuth |
| S3 | Dec 7 – Dec 13 | AI opponent, tournament, customization |
| S4 | Dec 14 – Dec 20 | Buffer modules, Privacy/ToS, validation sweep, console-error sweep |
| S5 | Dec 21 – Dec 27 | Hardening, bug fixing, README complete (reduced capacity) |
| Freeze | Dec 28 – Dec 31 | Code freeze, eval rehearsal: every member explains their part |

## 8. Non-goals / anti-goals

- Dev-cycle session does **not** implement features.
- No production deploy yet.
- Anti-goal: the lead writing everyone's code — fails "commits from all members" and evaluation.
- Anti-goal: AI-generated code nobody can explain (subject chapter I).
- Anti-goal: secrets (Jira token, OAuth secrets) committed or printed.
