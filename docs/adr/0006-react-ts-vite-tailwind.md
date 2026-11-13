# 0006 React + TypeScript + Vite + Tailwind frontend

Status: Accepted (2026-11-13)

## Context

The subject requires a CSS framework and a responsive UI; the team knows React best.

## Decision

React 19, TypeScript, Vite, Tailwind CSS 4 and React Router; built to static files served by nginx.

## Consequences

Familiar stack, Tailwind satisfies the CSS-framework rule. The SPA has no SSR, so all data comes over the API.
