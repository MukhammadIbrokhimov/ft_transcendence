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

## CSRF (needed for POSTs while logged in)

Any POST made while logged in (for example logout) must send the CSRF token, or it gets a 403.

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

Body: `{"username": "...", "email": "...", "password": "..."}`

- 201: the created user. The user is now logged in.
- 400: field errors, for example:
  ```json
  {"email": ["A user with that email already exists"]}
  {"username": ["A user with that username already exists."]}
  {"password": ["This field is required."]}
  ```
  Each key is a form field and each value is a list of messages to show under it.
  The email check ignores case. Password rules come with SCRUM-32.

### `POST /api/auth/login`

Body: `{"username": "...", "password": "..."}`

- 200: the user. The user is now logged in.
- 400: `{"detail": "Invalid username or password"}`. It's the same message for an unknown
  username and a wrong password, so the API doesn't reveal which accounts exist.
- 400 with field errors if a field is missing.

### `POST /api/auth/logout`

No body. Needs the `X-CSRFToken` header.

- 204: logged out. The `sessionid` cookie no longer works.
- 403: not logged in, or CSRF token missing.

### `GET /api/auth/me`

- 200: the logged-in user.
- 403: not logged in.
