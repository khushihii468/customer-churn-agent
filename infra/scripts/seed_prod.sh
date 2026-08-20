#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -f "infra/deployment/.env.production" ]]; then
  echo "Missing infra/deployment/.env.production"
  echo "Create it from infra/deployment/.env.production.example before seeding."
  exit 1
fi

set -a
. "infra/deployment/.env.production"
set +a

docker compose -f docker-compose.prod.yml exec -T postgres \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" < sql/seeds/001_reference_data.sql
