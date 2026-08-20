# Production Deployment Runbook

Milestone 14 adds a production-oriented single-host deployment path built on Docker Compose.

## Deployment model

- One Linux host or VM
- Docker Engine and Docker Compose plugin installed
- `postgres`, `api`, and `web` containers
- Frontend served on port `80`
- API proxied by Nginx through the frontend container at `/api/v1`

## Manual actions

1. Provision a Linux host or VM.
2. Install Docker Engine and the Docker Compose plugin.
3. Copy this repository to the host.
4. Create `infra/deployment/.env.production` from `infra/deployment/.env.production.example`.
5. Replace the placeholder PostgreSQL password with a real secret.
6. Set `CORS_ALLOWED_ORIGINS` to your real public frontend origin.
7. Make sure ports `80` and `5432` are available on the host.

## First deployment

From the repository root on the host:

```bash
cp infra/deployment/.env.production.example infra/deployment/.env.production
chmod +x infra/scripts/deploy_prod.sh
./infra/scripts/deploy_prod.sh
```

## Seed reference data

Manual action required after the first successful deploy:

```bash
export POSTGRES_USER=retailiq_user
export POSTGRES_DB=retailiq
chmod +x infra/scripts/seed_prod.sh
./infra/scripts/seed_prod.sh
```

## Verify deployment

- Frontend: `http://YOUR_HOST/`
- API health: `http://YOUR_HOST/health`
- API dashboard summary: `http://YOUR_HOST/api/v1/dashboard/summary`
- API docs: `http://YOUR_HOST/docs`

## Upgrade deployment

After pulling the latest repository changes:

```bash
./infra/scripts/deploy_prod.sh
```

## Rollback approach

This milestone does not add automated rollback.

Manual rollback path:

1. Check out the previous known-good commit on the host.
2. Rerun:

```bash
./infra/scripts/deploy_prod.sh
```

## Stop services

```bash
docker compose -f docker-compose.prod.yml down
```
