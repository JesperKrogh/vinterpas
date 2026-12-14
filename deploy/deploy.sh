#!/usr/bin/env bash
# Deploy the current commit to feva:  deploy/deploy.sh test   (or prod)
# Needs: a clean working tree, docker here, ssh alias "feva" with passwordless sudo.
# Images are built here and sent with docker save | docker load (feva has 1 CPU), as Logbog does.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
ENV=${1:?usage: deploy/deploy.sh test|prod}
case "$ENV" in test|prod) ;; *) echo "usage: deploy/deploy.sh test|prod" >&2; exit 2 ;; esac
HOST=${DEPLOY_HOST:-feva}
DIR=/srv/vinterpas/$ENV
URL=$([ "$ENV" = prod ] && echo https://vinterpas.kossejlsport.dk || echo https://vinterpas.test.kossejlsport.dk)

if [ -n "$(git status --porcelain)" ] && [ -z "${DEPLOY_DIRTY:-}" ]; then
  echo "Working tree is not clean; commit first (or DEPLOY_DIRTY=1)." >&2
  exit 1
fi
VERSION=$(git rev-parse --short=12 HEAD)${DEPLOY_DIRTY:+-dirty}

echo "==> Building vinterpas-api:$ENV and vinterpas-web:$ENV ($VERSION)"
DEPLOY_ENV=$ENV APP_VERSION=$VERSION POSTGRES_PASSWORD=build ENV_FILE=/dev/null \
  docker compose -f deploy/compose.prod.yml build -q api web

echo "==> Sending images to $HOST"
docker save "vinterpas-api:$ENV" "vinterpas-web:$ENV" | gzip -1 | ssh -o BatchMode=yes "$HOST" 'gunzip | sudo docker load -q'

echo "==> Uploading compose file and remote script"
ssh -o BatchMode=yes "$HOST" "sudo mkdir -p $DIR/deploy"
ssh -o BatchMode=yes "$HOST" "sudo tee $DIR/deploy/compose.prod.yml >/dev/null" < deploy/compose.prod.yml
ssh -o BatchMode=yes "$HOST" "sudo tee $DIR/deploy/compose.mail.yml >/dev/null" < deploy/compose.mail.yml
ssh -o BatchMode=yes "$HOST" "sudo tee $DIR/remote.sh >/dev/null" < deploy/remote.sh

echo "==> Deploying"
ssh -o BatchMode=yes "$HOST" "sudo bash $DIR/remote.sh $ENV deploy $VERSION"

echo "==> Smoke test"
curl -fsS "$URL/api/health" && echo
echo "Deployed $VERSION to $URL"
