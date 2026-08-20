#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -f "infra/deployment/.env.production" ]]; then
  echo "Missing infra/deployment/.env.production"
  echo "Create it from infra/deployment/.env.production.example before deploying."
  exit 1
fi

set -a
. "infra/deployment/.env.production"
set +a

docker compose -f docker-compose.prod.yml pull postgres || true
docker compose -f docker-compose.prod.yml build api web
docker compose -f docker-compose.prod.yml up -d
docker compose -f docker-compose.prod.yml run --rm api alembic -c /app/alembic.ini upgrade head
