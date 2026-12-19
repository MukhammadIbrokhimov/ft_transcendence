"""SCRUM-24: three users play two matches at once and add each other mid-finish."""

import asyncio
import http.client
import json
import os
import ssl
import sys
import uuid
from collections import Counter
from http.cookies import SimpleCookie
from typing import Any

from websockets.asyncio.client import ClientConnection, connect

PORT = os.environ.get("HTTPS_PORT", "8443")
PROXY = os.environ.get("STRESS_PROXY", "proxy")
ORIGIN = f"https://localhost:{PORT}"
MATCH_TIMEOUT = 120

TLS = ssl.create_default_context()
TLS.check_hostname = False
TLS.verify_mode = ssl.CERT_NONE


class Failure(Exception):
    pass


def check(ok: bool, message: str) -> None:
    if not ok:
        raise Failure(message)


class Browser:
    """One user with their own cookies, like a separate browser profile."""

    def __init__(self, name: str, run_id: str) -> None:
        self.name = name
        self.username = f"stress_{run_id}_{name}"
        self.cookies: dict[str, str] = {}
        self.id = 0
        self.notifications: list[dict[str, Any]] = []

    def cookie_header(self) -> str:
        return "; ".join(f"{k}={v}" for k, v in self.cookies.items())

    def request(self, method: str, path: str, body: object = None) -> tuple[int, Any]:
        # Host and Origin must match what nginx forwards from a real browser, or CSRF rejects us.
        headers = {"Host": f"localhost:{PORT}", "Origin": ORIGIN, "Cookie": self.cookie_header()}
        if "csrftoken" in self.cookies:
            headers["X-CSRFToken"] = self.cookies["csrftoken"]
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body)
        conn = http.client.HTTPSConnection(PROXY, 443, context=TLS, timeout=15)
        try:
            conn.request(method, path, body=data, headers=headers)
            response = conn.getresponse()
            raw = response.read()
            for header in response.headers.get_all("Set-Cookie") or []:
                for key, morsel in SimpleCookie(header).items():
                    self.cookies[key] = morsel.value
        finally:
            conn.close()
        return response.status, json.loads(raw) if raw else None

    def get(self, path: str) -> Any:
        status, body = self.request("GET", path)
        check(status == 200, f"{self.name}: GET {path} -> {status} {body}")
        return body

    def sign_up(self) -> None:
        self.request("GET", "/api/auth/csrf")
        status, body = self.request(
            "POST",
            "/api/auth/signup",
            {
                "username": self.username,
                "email": f"{self.username}@stress.test",
                "password": f"Stress-{uuid.uuid4().hex}",
                "display_name": self.username,
            },
        )
        check(status == 201, f"{self.name}: signup -> {status} {body}")
        self.id = body["id"]

    def socket(self, path: str) -> Any:
        return connect(
            f"wss://localhost:{PORT}{path}",
            host=PROXY,
            port=443,
            ssl=TLS,
            server_hostname="localhost",
            origin=ORIGIN,
            additional_headers={"Cookie": self.cookie_header()},
        )

    async def listen(self, ready: asyncio.Event) -> None:
        async with self.socket("/ws/notifications/") as ws:
            ready.set()
            async for raw in ws:
                message = json.loads(raw)
                if message["type"] == "friend_added":
                    self.notifications.append(message)


async def expect(ws: ClientConnection, kind: str) -> dict[str, Any]:
    async for raw in ws:
        message = json.loads(raw)
        if message["type"] == kind:
            return message
        check(message["type"] == "state", f"expected {kind}, got {message}")
    raise Failure(f"socket closed while waiting for {kind}")


async def play(ws: ClientConnection, started: asyncio.Event, stop: asyncio.Event | None) -> Any:
    """Read one player's socket until the match ends; send leave once stop is set."""

    async def leave_when_told() -> None:
        assert stop is not None
        await stop.wait()
        await ws.send(json.dumps({"type": "leave"}))

    leaver = asyncio.create_task(leave_when_told()) if stop else None
    try:
        async for raw in ws:
            message = json.loads(raw)
            if message["type"] == "state":
                started.set()
            elif message["type"] == "end":
                return message
            else:
                raise Failure(f"unexpected game message {message}")
    finally:
        if leaver:
            leaver.cancel()
    raise Failure("game socket closed before the match ended")


async def online_match(
    left: Browser, right: Browser, started: asyncio.Event, stop: asyncio.Event | None
) -> dict[str, Any]:
    async with left.socket("/ws/game/") as ws_left, right.socket("/ws/game/") as ws_right:
        await ws_left.send(json.dumps({"type": "join", "mode": "online"}))
        await expect(ws_left, "waiting")
        await ws_right.send(json.dumps({"type": "join", "mode": "online"}))
        matched_left = await expect(ws_left, "matched")
        matched_right = await expect(ws_right, "matched")
        check(matched_left["side"] == "left", f"{left.name} was not queued first: {matched_left}")
        same = matched_left["match_id"] == matched_right["match_id"]
        check(same, "players got different matches")
        end_left, end_right = await asyncio.gather(
            play(ws_left, started, stop), play(ws_right, started, None)
        )
        check(end_left == end_right, f"players saw different results: {end_left} / {end_right}")
        return {**end_left, "match_id": matched_left["match_id"]}


async def local_match(
    player: Browser, started: asyncio.Event, stop: asyncio.Event | None
) -> dict[str, Any]:
    async with player.socket("/ws/game/") as ws:
        await ws.send(json.dumps({"type": "join", "mode": "local"}))
        return await play(ws, started, stop)


async def both_matches(
    a: Browser, b: Browser, c: Browser, during: Any = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run A vs B online and C's local match at the same time."""
    online_started, local_started = asyncio.Event(), asyncio.Event()
    stop = asyncio.Event() if during else None
    online = asyncio.create_task(online_match(a, b, online_started, stop))
    local = asyncio.create_task(local_match(c, local_started, stop))

    async def burst() -> None:
        await online_started.wait()
        await local_started.wait()
        assert stop is not None
        stop.set()
        await during()

    tasks = [online, local] + ([asyncio.create_task(burst())] if during else [])
    results = await asyncio.wait_for(asyncio.gather(*tasks), MATCH_TIMEOUT)
    return results[0], results[1]


def winner_id(end: dict[str, Any], left: Browser, right: Browser) -> int:
    return left.id if end["winner"] == "left" else right.id


async def main() -> None:
    run_id = uuid.uuid4().hex[:6]
    a, b, c = (Browser(name, run_id) for name in "abc")
    for browser in (a, b, c):
        browser.sign_up()
    print(f"stress: signed up {a.username}, {b.username}, {c.username}")

    ready = [asyncio.Event() for _ in range(3)]
    listeners = [asyncio.create_task(x.listen(r)) for x, r in zip((a, b, c), ready, strict=True)]
    await asyncio.wait_for(asyncio.gather(*(r.wait() for r in ready)), 10)

    online1, local1 = await both_matches(a, b, c)
    check(online1["reason"] == "win" and local1["reason"] == "win", f"{online1} / {local1}")
    print(f"stress: round 1 played to a win (online {online1['score']}, local {local1['score']})")

    pairs = [(a, b), (b, a), (b, c), (c, b), (a, c), (c, a)]
    friend_statuses: list[int] = []

    async def add_friends() -> None:
        results = await asyncio.gather(
            *(asyncio.to_thread(x.request, "POST", f"/api/friends/{y.id}") for x, y in pairs)
        )
        friend_statuses.extend(status for status, _ in results)

    online2, _ = await both_matches(a, b, c, during=add_friends)
    check(online2["reason"] == "forfeit" and online2["winner"] == "right", f"round 2: {online2}")
    print("stress: round 2 both matches ended while 6 friend adds ran")

    for i in range(0, 6, 2):
        got = sorted(friend_statuses[i : i + 2])
        check(got == [200, 201], f"{pairs[i][0].name}<->{pairs[i][1].name} friend adds -> {got}")

    for me in (a, b, c):
        friend_ids = [f["id"] for f in me.get("/api/friends")]
        others = sorted(x.id for x in (a, b, c) if x is not me)
        check(sorted(friend_ids) == others, f"{me.name} friends {friend_ids}, expected {others}")

    await asyncio.sleep(1)
    for listener in listeners:
        listener.cancel()
    sent = Counter(
        frozenset((n["data"]["from"]["id"], x.id)) for x in (a, b, c) for n in x.notifications
    )
    expected = Counter(frozenset((x.id, y.id)) for x, y in pairs[::2])
    check(sent == expected, f"friend_added notifications {dict(sent)}, expected one per pair")

    first_winner = winner_id(online1, a, b)
    for me in (a, b):
        stats = me.get(f"/api/users/{me.id}/stats")
        wins = (me.id == first_winner) + (me is b)
        check(
            (stats["wins"], stats["losses"]) == (wins, 2 - wins),
            f"{me.name} stats {stats}, expected {wins}-{2 - wins}",
        )
        history = me.get(f"/api/users/{me.id}/matches")["results"]
        check(
            sorted(m["play_mode"] for m in history) == ["online", "online"],
            f"{me.name} history {history}",
        )
    round1 = next(
        m for m in a.get(f"/api/users/{a.id}/matches")["results"] if m["id"] == online1["match_id"]
    )
    scores = {p["slot"]: p["score"] for p in round1["players"]}
    check(
        (scores[1], scores[2]) == (online1["score"]["left"], online1["score"]["right"]),
        f"round 1 saved {scores}, players saw {online1['score']}",
    )

    stats = c.get(f"/api/users/{c.id}/stats")
    check((stats["wins"], stats["losses"]) == (0, 0), f"local games changed c's stats: {stats}")
    history = c.get(f"/api/users/{c.id}/matches")["results"]
    check(
        [m["play_mode"] for m in history] == ["local", "local"],
        f"c history {history}",
    )

    print("stress: OK (2 parallel matches x 2 rounds, friends, notifications, stats, history)")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (Failure, TimeoutError) as exc:
        print(f"stress: FAIL {exc or 'timed out'}", file=sys.stderr)
        sys.exit(1)
