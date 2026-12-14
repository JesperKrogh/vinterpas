#!/bin/sh
# Local CI (spec 16.3, ADR-017): the whole check, in Docker, on this machine. Run with `make ci`.
# NB: reseeds the local database (e2e needs the seed personas), like `make seed`.
set -eu
cd "$(dirname "$0")/.."

step() { printf '\n\033[1m== %s\033[0m\n' "$1"; }

step "Docs: markdownlint and dead local links"
make docs-check

step "Migrations vs docs/data-model.md"
base="$(git merge-base HEAD origin/main 2>/dev/null || git rev-parse HEAD)"
changed="$( (git diff --name-only "$base"; git diff --name-only; git diff --name-only --cached) | sort -u)"
if echo "$changed" | grep -q '^api/migrations/' && ! echo "$changed" | grep -qx 'docs/data-model.md'; then
  echo "ADVARSEL: api/migrations/ er ændret, men docs/data-model.md er ikke (spec 16.3)."
else
  echo "ok"
fi

step "Stack up (build, wait until healthy)"
docker compose up -d --build --wait --wait-timeout 600

step "Migrate and seed"
make migrate seed

step "make check (ruff, tsc, i18n, openapi.yaml vs routes, rule ids vs tests)"
make check

step "make test-unit"
make test-unit

step "make test-e2e"
make test-e2e

printf '\n\033[1;32mCI grøn.\033[0m\n'
