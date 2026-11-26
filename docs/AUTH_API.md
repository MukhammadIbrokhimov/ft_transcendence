# Auth API

Session-based auth (Django sessions + DRF). Base path: `/api/auth/`. All bodies are JSON
(`Content-Type: application/json`).

| Method | Path | Login needed | Success |
|---|---|---|---|
| GET | `/api/auth/csrf` | no | 204, sets the `csrftoken` cookie |
| POST | `/api/auth/signup` | no | 201 + user, logs the new user in |
| POST | `/api/auth/login` | no | 200 + user, logs the user in |
| POST | `/api/auth/logout` | yes | 204, ends the session |
| GET | `/api/auth/me` | yes | 200 + user |

"User" in responses is always:

```json
{"id": 1, "username": "ana", "email": "ana@b.com"}
```

The password is never returned.

## How the session works

- Signup and login set a `sessionid` cookie. The browser sends it on every later request, so
  the frontend never stores a token itself.
- On page load, call `GET /api/auth/me`: 200 means someone is logged in (keep the user in state),
  403 means nobody is.
- `fetch` must send cookies: use `credentials: "include"` (or `"same-origin"` behind the proxy).

## CSRF (needed for every POST)

Every POST (signup, login, logout) must send the CSRF token, or it gets a 403.

1. Call `GET /api/auth/csrf` once (for example on app start). It sets the `csrftoken` cookie.
2. Read that cookie in JS and send it in the `X-CSRFToken` header on every POST.

```ts
const csrftoken = document.cookie.match(/csrftoken=([^;]+)/)?.[1] ?? "";
await fetch("/api/auth/logout", {
  method: "POST",
  credentials: "include",
  headers: { "X-CSRFToken": csrftoken },
});
```

## Endpoints

### `POST /api/auth/signup`

Body: `{"username": "...", "email": "...", "password": "...", "display_name": "..."}`

- 201: the created user. The user is now logged in.
- 400: field errors, for example:
  ```json
  {"email": ["A user with that email already exists"]}
  {"username": ["A user with that username already exists."]}
  {"password": ["This password is too short. It must contain at least 8 characters.",
                "This password is entirely numeric."]}
  ```
  Each key is a form field and each value is a list of messages to show under it. A field
  can have more than one message.

Rules the server enforces (the frontend can check the same ones for UX, but the server always
decides):

| Field | Rules |
|---|---|
| `username` | required, max 150 chars, letters, digits and `@ . + - _` only, unique |
| `email` | required, valid email format, max 254 chars, unique (ignoring case) |
| `display_name` | required, max 150 chars, unique (ignoring case) |
| `password` | required, 8 to 128 chars, not too similar to the username or email, not a common password, not entirely numeric. Spaces are kept as typed. |

### `POST /api/auth/login`

Body: `{"email": "...", "password": "..."}`

Log in with the email, not the username. The email is matched ignoring case, so `Ana@B.com`
logs into `ana@b.com`.

- 200: the user. The user is now logged in.
- 400: `{"detail": "Invalid email or password"}`. It's the same message for an unknown
  email and a wrong password, so the API doesn't reveal which accounts exist.
- 400 with field errors if a field is missing or too long (email max 254, password max 128).

### `POST /api/auth/logout`

No body. Needs the `X-CSRFToken` header.

- 204: logged out. The `sessionid` cookie no longer works.
- 403: not logged in, or CSRF token missing.

### `GET /api/auth/me`

- 200: the logged-in user.
- 403: not logged in.
