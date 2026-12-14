#!/usr/bin/env bash
# Runs on feva as root (sudo), from deploy.sh:  remote.sh <test|prod> deploy <version> | status | logs [service] | seed
set -euo pipefail
umask 077  # .env and backups hold secrets and personal data
ENV=${1:?env}; cmd=${2:-status}; version=${3:-}
DIR=/srv/vinterpas/$ENV
cd "$DIR"
compose() {
  local extra=()
  # Mail through the main site's Postfix when MAIL_NETWORK is set (deploy/compose.mail.yml).
  grep -q '^MAIL_NETWORK=.' "$DIR/deploy/.env" 2>/dev/null && extra=(-f "$DIR/deploy/compose.mail.yml")
  APP_VERSION="$version" docker compose -f "$DIR/deploy/compose.prod.yml" "${extra[@]}" --env-file "$DIR/deploy/.env" "$@"
}

init_env() {
  [ -f deploy/.env ] && return
  [ "$ENV" = test ] || { echo "Create $DIR/deploy/.env first (template: deploy/README.md)" >&2; exit 1; }
  echo "Creating $DIR/deploy/.env for test with new secrets"
  umask 077
  cat > deploy/.env <<ENVEOF
DEPLOY_ENV=test
APP_ENV=test
AUTH_MODE=cookie
DEV_LOGIN_BEHIND_ADMIN=true
FAKE_NOW=
PUBLIC_BASE_URL=https://vinterpas.test.kossejlsport.dk
POSTGRES_PASSWORD=$(openssl rand -hex 24)
DATA_DIR=$DIR/data
AUTH_ISSUER=https://www.test.kossejlsport.dk
AUTH_JWKS_URL=https://www.test.kossejlsport.dk/.well-known/jwks.json
AUTH_AUDIENCE=vinterpas
AUTH_COOKIE_NAME=kos_auth_test
AUTH_LOGIN_URL=https://www.test.kossejlsport.dk/auth/refresh
AUTH_LOGOUT_URL=https://www.test.kossejlsport.dk/auth/logout
USERS_API_URL=https://www.test.kossejlsport.dk/api/v1
# From www.test.kossejlsport.dk /admin/brugere -> Andre apps (app: vinterpas)
USERS_API_TOKEN=
# Mail through the main site's test relay on its dedicated network (deploy/compose.mail.yml).
MAIL_NETWORK=kos-test-mail-clients
SMTP_HOST=kos-test-mail
SMTP_PORT=587
SMTP_SECURITY=
MAIL_FROM=KØS Vinterpas <vinterpas@test.kossejlsport.dk>
MAIL_ALLOW=*@krogh.cc
# Test: VAPID keys are generated once and kept in the database (app_setting).
PUSH_ENABLED=true
VAPID_SUBJECT=mailto:vinterpas@kossejlsport.dk
ENVEOF
}

case "$cmd" in
  deploy)
    [ -n "$version" ] || { echo "usage: remote.sh $ENV deploy <version>" >&2; exit 2; }
    init_env
    prev=$(cat VERSION 2>/dev/null || true)
    if [ -n "$prev" ]; then
      echo "Backup before deploy"
      install -d -m 700 backups
      compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > "backups/pre-$version.dump" || echo "WARNING: backup failed" >&2
    fi
    compose up -d --no-build --remove-orphans
    # worker and migrate have no healthcheck; wait only for the ones that do.
    compose up -d --no-build --wait db api web
    compose ps worker --status running --quiet | grep -q . || { echo "worker is not running" >&2; exit 1; }
    first=$([ -z "$prev" ] && echo yes || true)
    if [ "$ENV" = test ] && [ -n "$first" ]; then
      echo "First deploy on test: seeding"
      compose exec -T api python -m vinterpas.seed
    fi
    compose exec -T api python -c "import urllib.request; urllib.request.urlopen('$(grep ^AUTH_JWKS_URL deploy/.env | cut -d= -f2-)', timeout=10)" \
      || echo "WARNING: cannot fetch JWKS from the main site" >&2
    echo "$version" > VERSION
    echo "$(date -Is) deployed $version (previous: ${prev:-none})" >> deploy.log
    ls -1t backups/*.dump 2>/dev/null | tail -n +6 | xargs -r rm -f
    ;;
  seed)
    [ "$ENV" = test ] || { echo "seed only on test" >&2; exit 2; }
    compose exec -T api python -m vinterpas.seed ;;
  status) echo "version: $(cat VERSION 2>/dev/null || echo none)"; compose ps ;;
  logs) compose logs --tail=100 "${@:4}" ;;
  *) echo "usage: remote.sh <test|prod> deploy <version> | status | logs [service] | seed" >&2; exit 2 ;;
esac
