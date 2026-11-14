# Contributing

Jira = planning source of truth; GitHub Project = PR/review view. Every piece of work starts
from a Jira ticket in project `SCRUM` (https://42berlin.atlassian.net).

## Branches

`(feat|fix|chore|docs|refactor|test|ci)/SCRUM-<n>-short-desc`, branched from `main`.

```
feat/SCRUM-42-paddle-collision
fix/SCRUM-57-login-redirect
```

The Jira key in the branch name and PR title links the work to the ticket automatically.

## Commits

[Conventional Commits](https://www.conventionalcommits.org/) with the Jira key at the end:

```
feat(game): add paddle collision SCRUM-42
fix(auth): keep session after OAuth redirect SCRUM-57
```

Types: `feat`, `fix`, `chore`, `docs`, `refactor`, `test`, `ci`. Scope is the area
(`game`, `auth`, `chat`, `infra`, `frontend`, `backend`, ...).

These rules apply to the commits on your branch. The squash commit on `main` takes the PR title.

## Local checks

Run these before pushing; CI runs them plus `pnpm build`, a migrations check and `make up && make smoke`:

```
make lint
make test
```

Per service:

```
cd backend  && uv run ruff check . && uv run ruff format --check . && uv run mypy .
cd frontend && pnpm lint && pnpm format:check && pnpm typecheck && pnpm test --run && pnpm build
```

Backend tests need Postgres, which isn't published to the host; run them with `make test-backend`.

## Pull requests

1. Push your branch and open a PR against `main`.
2. Title: `SCRUM-<n>: <summary>`, e.g. `SCRUM-42: paddle collision`.
3. In the description: Jira link, what and why, how you tested it, screenshots for UI.
4. Keep PRs small: one ticket, one PR.
5. Opening the PR moves the Jira ticket to In Review; merging moves it to Done.

## Review rules

- Teammate PRs need the lead's approval (`@MukhammadIbrokhimov` is the code owner for
  everything).
- The lead merges own PRs only after CI is green; nobody can merge while CI is pending or red.
- All conversations must be resolved before merge.
- Squash merge only; the branch is deleted automatically after merge.
- Teammates still review each other's PRs informally: comments and questions are welcome
  even though only the lead's approval unblocks the merge.

## Merge rules

`main` is protected by two rulesets. `main-checks` requires the `ci-ok` check, linear
history, and blocks force-push and deletion, with no bypass for anyone. `main-review`
requires one approval from the code owner and resolved conversations, squash only; pushing
after an approval dismisses it. The lead can bypass it for own PRs, but only through a PR.
Direct pushes to `main` are rejected.

## Secrets

Never commit `.env` or any real credential. Add new variables to `.env.example` with a
dev-only value.
