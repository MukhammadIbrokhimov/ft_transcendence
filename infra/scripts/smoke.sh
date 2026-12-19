#!/bin/sh
set -u

port="${HTTPS_PORT:-8443}"
base="https://localhost:$port"
timeout="${SMOKE_TIMEOUT:-90}"
deadline=$(( $(date +%s) + timeout ))

health_ok() {
    body=$(curl -sk --max-time 5 "$base/api/health") || return 1
    case "$body" in
        *'"status":"ok"'*'"db":"ok"'*) return 0 ;;
        *) return 1 ;;
    esac
}

root_ok() {
    out=$(curl -sk --max-time 5 -w '\n%{http_code}' "$base/") || return 1
    [ "${out##*
}" = "200" ] || return 1
    case "$out" in
        *'id="root"'*) return 0 ;;
        *) return 1 ;;
    esac
}

fail() {
    echo "smoke: FAIL $1" >&2
    exit 1
}

# SCRUM-23: the TLS port on the proxy is the only way in.
https_only() {
    published=$(docker compose ps --format '{{.Service}} {{.Ports}}' | grep -- '->') || fail "no published ports"
    echo "$published" | grep -qv '^proxy ' && fail "a service other than proxy publishes a port: $published"
    echo "$published" | tr ',' '\n' | grep -- '->' | grep -qv -- '->443/tcp' && fail "proxy publishes more than 443: $published"

    redirect=$(curl -s --max-time 5 -o /dev/null -w '%{http_code} %{redirect_url}' "http://localhost:$port/api/health")
    [ "$redirect" = "301 $base/api/health" ] || fail "plain http on $port: expected 301 to https, got '$redirect'"

    curl -skI --max-time 5 "$base/" | grep -qi '^strict-transport-security:' || fail "no HSTS header"

    # SCRUM-88: Django and nginx both set these; each must reach the browser once.
    for path in /api/health /; do
        headers=$(curl -skI --max-time 5 "$base$path")
        for h in strict-transport-security x-content-type-options x-frame-options referrer-policy; do
            n=$(echo "$headers" | grep -ci "^$h:")
            [ "$n" = "1" ] || fail "$path sends $h $n times, expected 1"
        done
    done

    # Channels rejects an anonymous socket with 403; nginx alone would give 404 or 502.
    ws=$(curl -sk --http1.1 --max-time 5 -o /dev/null -w '%{http_code}' \
        -H "Origin: $base" -H "Connection: Upgrade" -H "Upgrade: websocket" \
        -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==" \
        "$base/ws/game/")
    [ "$ws" = "403" ] || fail "wss $base/ws/game/: expected 403 from Channels, got $ws"
}

while :; do
    if health_ok && root_ok; then
        https_only
        echo "smoke: OK ($base/api/health db ok, $base/ serves the SPA, only TLS port $port is exposed)"
        exit 0
    fi
    if [ "$(date +%s)" -ge "$deadline" ]; then
        echo "smoke: FAIL after ${timeout}s" >&2
        echo "  /api/health -> $(curl -sk --max-time 5 -w ' [%{http_code}]' "$base/api/health" 2>&1)" >&2
        echo "  / -> $(curl -sk --max-time 5 -o /dev/null -w '[%{http_code}]' "$base/" 2>&1)" >&2
        exit 1
    fi
    sleep 2
done
