# Deployment

**Status: not implemented.** This is the planned approach; nothing here is automated yet.

## Development

- `make up` builds and starts the stack with Docker Compose on the developer machine.
- nginx terminates TLS with a self-signed certificate generated on first run and publishes `https://localhost:${HTTPS_PORT:-8443}`.
- Configuration comes from `.env` (copied from `.env.example`, dev-only values).

## Production (planned)

- Single VM running the same Docker Compose stack; no orchestrator.
- Real certificate from Let's Encrypt (certbot or an ACME client in front of nginx) instead of the self-signed one.
- Secrets come from the VM environment / an untracked `.env`; nothing secret is committed.
- Postgres data on a named volume with regular dumps.
- Deploy = pull the tagged release, `docker compose up -d --build`, run migrations.
