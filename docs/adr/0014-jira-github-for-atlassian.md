# 0014 Jira as source of truth

Status: Accepted (2026-11-13)

## Context

Tracking work in two places leads to double bookkeeping.

## Decision

Jira (project `SCRUM`) holds sprints and tickets; GitHub holds PRs and review. The GitHub for Atlassian app links them via `SCRUM-n` in branch names and PR titles.

## Consequences

Tickets show their branches and PRs automatically. Every branch and PR title must carry the ticket key.
