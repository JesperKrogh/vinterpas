# KØS Vinterpas

```bash
git clone <repo> && cd vinterpas
cp .env.example .env          # works unchanged locally; no secrets needed
docker compose up -d          # app + postgres + mailpit
make migrate seed             # database and test data
open http://localhost:8080    # → start page with "Dev-login" (parent, child, admin …)
```

Only Docker and `make` are needed. Mail goes to Mailpit at http://localhost:8025.

## Everyday commands

| Command | What it does |
|---|---|
| `make check` | ruff, TypeScript typecheck and the i18n key check |
| `make test-unit` | pytest (unit + integration) against a fresh `vinterpas_test` database |
| `make test-e2e` | Playwright (`web/e2e`) in a container against the running stack; needs `make migrate seed` |
| `make test` | both of the above |
| `make reset` | empty the database, migrate and seed again |
| `make logs` | follow the logs of all services |

Fake time: set `FAKE_NOW=2026-12-18T17:00:00+01:00` in `.env` and run `docker compose up -d api worker`,
or log in as `admin-alice` and use the time bar at the top ("Skift", "Kør ugelukning nu").
The e2e tests freeze the clock in the first pilot week while they run and clear it afterwards.

## Troubleshooting

- **Port taken** (8080 or 8025): set `WEB_PORT`, `MAILPIT_PORT` and `PUBLIC_BASE_URL` in `.env`.
- **Strange data**: `make reset`.
- **Something fails**: `make logs`, or `docker compose ps` to see which service is unhealthy.
- **New locale file not picked up by the web app**: `docker compose restart web`.

The spec is `CLAUDE.md`, decisions are in `DECISIONS.md`, and the build contract (layout, API shapes)
is `docs/build-contract.md`. Scoring rules: `docs/scoring.md`.
