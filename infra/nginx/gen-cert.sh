#!/bin/sh
set -e

dir=/etc/nginx/certs
[ -f "$dir/selfsigned.crt" ] && [ -f "$dir/selfsigned.key" ] && exit 0

mkdir -p "$dir"
openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
    -subj "/CN=localhost" \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
    -keyout "$dir/selfsigned.key" -out "$dir/selfsigned.crt"
echo "gen-cert: created self-signed certificate for localhost"
