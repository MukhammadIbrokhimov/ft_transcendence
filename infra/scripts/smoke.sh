#!/bin/sh
set -u

base="https://localhost:${HTTPS_PORT:-8443}"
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

while :; do
    if health_ok && root_ok; then
        echo "smoke: OK ($base/api/health db ok, $base/ serves the SPA)"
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
