# Deploy on feva

Deploy: `deploy/deploy.sh test|prod` (builds here, `docker load` on feva, runs `remote.sh`). See docs/operations.md.

> Stub from the foundation build. The full procedure (backup, restore, rollback, VAPID rotation)
> belongs in `docs/operations.md`.

| | Production | Test |
|---|---|---|
| URL | https://vinterpas.kossejlsport.dk | https://vinterpas.test.kossejlsport.dk |
| Folder on feva | `/srv/vinterpas/prod` | `/srv/vinterpas/test` |
| Compose project | `vinterpas-prod` | `vinterpas-test` |
| Login (ADR-002) | www.kossejlsport.dk, cookie `kos_auth` | www.test.kossejlsport.dk, cookie `kos_auth_test` |

## Start or update

```bash
cd /srv/vinterpas/prod            # a checkout of the repo; the env file is deploy/.env
docker compose -f deploy/compose.prod.yml --env-file deploy/.env up -d --build
docker compose -f deploy/compose.prod.yml --env-file deploy/.env ps
```

The `migrate` service applies new migrations before `api` and `worker` start.

## `deploy/.env` (root only, never in git)

```dotenv
DEPLOY_ENV=prod                       # or test
APP_ENV=prod                          # test: APP_ENV=test (FAKE_NOW and the admin time bar allowed)
AUTH_MODE=cookie
# DEV_LOGIN_BEHIND_ADMIN=true          # test only: admins may switch to seed personas (ADR-015)
PUBLIC_BASE_URL=https://vinterpas.kossejlsport.dk
POSTGRES_PASSWORD=<openssl rand -hex 24>
DATA_DIR=/srv/vinterpas/prod/data
AUTH_ISSUER=https://www.kossejlsport.dk
AUTH_JWKS_URL=https://www.kossejlsport.dk/.well-known/jwks.json
AUTH_AUDIENCE=vinterpas
AUTH_COOKIE_NAME=kos_auth             # test: kos_auth_test
AUTH_LOGIN_URL=https://www.kossejlsport.dk/auth/refresh
AUTH_LOGOUT_URL=https://www.kossejlsport.dk/auth/logout
USERS_API_URL=https://www.kossejlsport.dk/api/v1
USERS_API_TOKEN=<service token from /admin/brugere>
SMTP_HOST=...
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USER=...
SMTP_PASSWORD=...
MAIL_FROM=KØS Vinterpas <vinterpas@kossejlsport.dk>
MAIL_ALLOW=                           # test: comma-separated allow-list
PUSH_ENABLED=true
VAPID_PUBLIC_KEY=...                  # separate keys per environment
VAPID_PRIVATE_KEY=...
VAPID_SUBJECT=mailto:vinterpas@kossejlsport.dk
```

Production refuses to start with `FAKE_NOW` set or `AUTH_MODE=dev` (`ConfigError` in the logs).
ADR-003 lists what must be configured on the main site first (audience `vinterpas`, service token, roles).

## Caddy (`/srv/caddy/Caddyfile`)

```caddyfile
# Vinterpas production (vinterpas repo: deploy/).
vinterpas.kossejlsport.dk {
	encode zstd gzip
	header Strict-Transport-Security "max-age=31536000; includeSubDomains"
	reverse_proxy vinterpas-prod-web:80
}

# Vinterpas test.
vinterpas.test.kossejlsport.dk {
	header X-Robots-Tag "noindex, nofollow"
	header Strict-Transport-Security "max-age=31536000"
	reverse_proxy vinterpas-test-web:80 {
		# Login contract rule 2: test apps never receive the production login cookies.
		header_up Cookie "(^|;\s*)kos_(auth|refresh)=[^;]*" ""
	}
}
```

Both web containers join the external `caddy` network (as Logbog does), so nothing is published on
the host. Reload Caddy after editing: `docker exec caddy caddy reload --config /etc/caddy/Caddyfile`.
