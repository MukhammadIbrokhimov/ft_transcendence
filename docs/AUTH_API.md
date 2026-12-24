# Auth API

Session-based auth (Django sessions + DRF). Base path: `/api/auth/`. All bodies are JSON
(`Content-Type: application/json`).

| Method | Path | Login needed | Success |
|---|---|---|---|
| GET | `/api/auth/csrf` | no | 204, sets the `csrftoken` cookie |
| POST | `/api/auth/signup` | no | 201 + user, logs the new user in |
| POST | `/api/auth/login` | no | 200 + user, logs the user in |
| POST | `/api/auth/logout` | yes | 204, ends the session |
| GET | `/api/auth/me` | no | 200 + user or 204 (no body) if not logged in |

"User" in responses is always:

```json
{"id": 1, "username": "ana", "email": "ana@b.com", "display_name": "Ana", "avatar": "/default-avatar.png"}
```

`avatar` is always a URL: `/media/avatars/<file>` if the user uploaded one, otherwise
`/default-avatar.png`.

The password is never returned.

## How the session works

- Signup and login set a `sessionid` cookie. The browser sends it on every later request, so
  the frontend never stores a token itself.
- On page load, call `GET /api/auth/me`: 200 means someone is logged in (keep the user in state),
  204 means no one is logged in.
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
- 204: not logged in (no body).

### GitHub login

Not a `fetch`: the browser has to **navigate** there (GitHub shows its own page).

    <a href="/api/auth/github/login">Log in with GitHub</a>

After GitHub, the user lands back on our site:

- `/profile`: logged in. Call `GET /api/auth/me` as usual.
- `/login?github_error=<code>`: not logged in. Codes:
  - `access_denied`: The user clicked Cancel on GitHub.
  - `state`: the login link was reused or didn't start on our site. Try again.
  - `email_taken`: an account with that email already exists. Log in with the password.
  - `no_email`: the GitHub account has no verified email.
  - `github`: GitHub didn't answer. Try again later.
  - `disabled`: GitHub login isn't configured on this server.

The first GitHub login creates the account (username = GitHub login, plus a number if it's
taken). Later logins find it by GitHub id. GitHub users have no password.

## Profile

### `PATCH /api/users/me`

Login needed. Send only the fields you want to change. Needs the `X-CSRFToken` header.

- `display_name`: max 150 chars, unique (ignoring case).
- `avatar`: a PNG, JPEG or WEBP image, max 2 MB. The server checks the file content, not
  its name. Send it as `multipart/form-data` (use `FormData`, and don't set `Content-Type`
  yourself). A name change alone can be sent as JSON.

```ts
const form = new FormData();
form.append("avatar", file);
await fetch("/api/users/me", {
  method: "PATCH",
  credentials: "include",
  headers: { "X-CSRFToken": csrftoken },
  body: form,
});
```

- 200: the updated user.
- 400: field errors, e.g. `{"avatar": ["The avatar must be 2 MB or smaller."]}`.
- 403: not logged in, or CSRF token missing.
## Friends

Login needed for all three. POST and DELETE need the `X-CSRFToken` header. Friendship is
mutual: if Ana adds Bob, both see each other in their list.

### `GET /api/friends`

- 200: a list of users (same shape as above) plus `online`, e.g.
  `[{"id": 2, "username": "bob", ..., "online": true}]`. `online` is true while the friend
  has at least one tab connected to `/ws/notifications/`.
  Empty list if you have no friends.

### `POST /api/friends/{id}`

Adds the user with that id as a friend. No body.

- 201: the new friend (user JSON).
- 200: you were already friends. Nothing changes.
- 400: `{"detail": "You can't be friends with yourself."}`
- 404: no user with that id.

### `DELETE /api/friends/{id}`

- 204: removed. Also 204 if you weren't friends.
- 400: the id is your own.
- 404: no user with that id.

## Tournaments

Login needed for all three. Single elimination for 4 or 8 players.

A tournament looks like this (used in the responses below):

```json
{
  "id": 1,
  "name": "42 Cup",
  "state": "open_registration",
  "number_of_players": 4,
  "players": [{"id": 5, "username": "ana", "display_name": "Ana", "avatar": "..."}]
}
```

`players` are in sign-up order. The first one is the creator.

`state` goes `open_registration` -> `closed_registration` (full) -> `started` 

### `GET /api/tournaments`

- 200: a list of tournaments that are open for registration (not full yet), newest first.
  Empty list if there are none.

### `GET /api/tournaments/{id}`

- 200: the tournament (any state), plus its `matches` (empty until it starts), semifinals first. Use it to find your `match_id` if you missed the `tournament_match_ready` notification, and to draw the bracket:

```json
"matches": [
  {"id": 13, "round_number": 1, "status": "pending", "next_match": 12,
   "players": [{"slot": 1, "user": 5, "display_name": "Ana", "score": 0, "is_winner": false, ...}, ...]},
  {"id": 12, "round_number": 2, "status": "pending", "next_match": null, "players": []}
]
```

`players` are in slot order (slot 1 plays `left`). A later match has fewer than 2 players until
the matches before it finish.
- 404: no tournament with that id.

### `POST /api/tournaments`

Creates a tournament. You join it automatically, as its creator.

Body: `{"name": "42 Cup", "number_of_players": 4}`

- 201: the tournament.
- 400: field errors, e.g. `{"number_of_players": ["A tournament has 4 or 8 players."]}`

### `POST /api/tournaments/{id}/join`

No body.

- 200: the tournament, with you in `players`. If you were the last playerm its `state` is now `closed_registration`.
- 400: `{"detail": "..."}`, one of:
  - `"Tournament cannot be joined"`
  - `"You already joined this tournament"`
- 404: no tournament with that id.

### `POST /api/tournaments/{id}/start`

Only the creator can start it, and only when it is full. No body.
Starting builds the whole bracket. In round 1, the 1st player plays the 2nd, the 3rd plays
the 4th, and so on (sign-up order). Each winner moves on to a match of the next round.

- 200: the tournament, with `state: "started"`.
- 400: `{"detail": "Tournament is not full yet"}` or `{"detail": "Tournament cannot be started"}`
- 403: `{"detail": "Tournament can only be started by its creator"}`
- 404: no tournament with that id.

## Live notifications (WebSocket)

Connect once per tab to `/ws/notifications/` (same origin, so the `sessionid` cookie is sent
automatically). Only open it when logged in: for anonymous users the handshake is rejected
(HTTP 403), so the browser fires `onclose` with code 1006.

```ts
const socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/notifications/`);
socket.onmessage = (e) => {
  const { type, data } = JSON.parse(e.data);
};
```

Every message is `{"type": "<kind>", "data": {...}}` and only reaches the user it's meant
for, on all their open tabs. If the socket closes (network drop, server restart), open a new
one: reconnecting subscribes again.
On logout, close the socket yourself (`socket.close()`): an open socket stays subscribed to
the old user's events. Don't reconnect while logged out.

The kinds (`friend_added`, `match_invite`, `tournament_started`, ...) are added by the
tickets that create those events. Each one will be listed here with its `data`.

### `friend_added`

Someone added you as a friend (`POST /api/friends/{id}`, only the first time):

    {"type": "friend_added", "data": {"from": {"id": 1, "username": "ana", "display_name": "Ana", "avatar": "..."}}}

### `presence`

A friend came online (first tab opened) or went offline (last tab closed):

    {"type": "presence", "data": {"user_id": 2, "online": true}}

Opening a second tab or closing one of several sends nothing: the friend is still online. To build the online list: open the socket first, then `GET /api/friends` for the current state, then apply `presence` messages as they come.


### `tournament_match_ready`

Your next tournament match has both players. Sent to the two players of a first-round match
when the tournament starts (`POST /api/tournaments/{id}/start`), and to the two players of a
later match as soon as its second player is known (the winners move on automatically when a
match ends):

    {"type": "tournament_match_ready", "data": {"tournament_id": 3, "match_id": 12, "round_number": 2}}

Use `match_id` to join the game: send `{"type":"join","mode":"tournament","match_id":12}` on the
`/ws/game/` WebSocket (see "Remote matchmaking" in the README).

### `tournament_finished`

The final ended. Sent to every participant of the tournament:

    {"type": "tournament_finished", "data": {"tournament_id": 3, "winner_id": 7}}

`GET /api/tournaments/{id}` now shows `"state": "finished"`.
