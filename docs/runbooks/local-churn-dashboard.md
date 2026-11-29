# RetailIQ Docker runbook

## Start the stack

From the repository root, run `make up` with Docker Compose v2 and OpenSSL available. Open [the dashboard](http://127.0.0.1:3000), [API documentation](http://127.0.0.1:3000/docs), or [readiness status](http://127.0.0.1:3000/api/v1/health/ready).

`make up` creates an ignored password file on first use, builds the images, starts the services, and waits for readiness. To use another local port, run `RETAILIQ_WEB_PORT=3001 make up`. Other optional settings are listed in `.env.example`. The web binding defaults to loopback. PostgreSQL and FastAPI stay on the Docker network.

| Service | What it does |
|---|---|
| `postgres` | Starts PostgreSQL 16 and saves its files in the named `retailiq_postgres_data` volume. Its health check waits for TCP connections to the database server. |
| `bootstrap` | Waits for PostgreSQL, applies the existing Alembic migrations, verifies the frozen prediction bundle's SHA-256, and imports it. This service exits after a successful run. |
| `api` | Starts after bootstrap succeeds. Reads scores from PostgreSQL, and reports ready when a historical score is queryable. |
| `web` | Starts after the API is ready. Nginx serves the built React files and forwards `/api/`, `/docs`, and `/openapi.json` to the API service. Its check exercises the frontend and API proxy. |

Docker resolves the services by name. The API connects to `postgres:5432`, and Nginx sends requests to `api:8000`. The browser uses one address for both the dashboard and the API. Startup dependencies distinguish a healthy long-running service from a completed one-time task. [Docker Compose startup order](https://docs.docker.com/compose/how-tos/startup-order)

The [API Dockerfile](../../apps/api/Dockerfile) installs runtime dependencies from `uv.lock` in a build stage and copies the installed environment and migrations into a non-root runtime image. Its bootstrap target adds only the small frozen data bundle. The [web Dockerfile](../../apps/web/Dockerfile) runs `npm ci` and builds React in a Node stage, then copies just the compiled files into Nginx. The [build allowlist](../../.dockerignore) keeps local secrets, workbooks, ML code and model binaries out of the build context.

## Common commands

| Command | Purpose |
|---|---|
| `make up` | Build and start the stack. On a fresh database, it initializes and imports all three historical dates. |
| `make bootstrap` | Reapply any pending migrations and reimport the bundle. Replaying the same scores creates zero new rows. |
| `make restart` | Recreate the containers and reuse the database volume. |
| `make down` | Stop and remove the containers and network. The named volume keeps the database. |
| `make logs` | Follow logs for the database, bootstrap, API, and web. |
| `docker compose ps -a` | Check service health and confirm bootstrap exited successfully. |
| `docker compose config --quiet` | Validate the Compose configuration without starting it. |

Compose uses the project name to prefix the volume. Use the same project name when restarting to keep the same database. Preserve `.secrets/postgres_password` alongside the volume. Changing the file alone does not change the password of a role in an already initialized database. The secret is readable inside the containers that mount it, while the host directory is private and ignored by Git. [Docker Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets)

The old deployment environment files and Compose defaults exposed PostgreSQL credentials in Git history. Before deploying, check any previous RetailIQ host for reuse. To rotate an affected database, change the PostgreSQL role password, update the private secret file used by its clients, and recreate or restart those clients. Check that the old password fails and the API readiness check succeeds. Keep the existing volume throughout the rotation. Use a new secret for each deployment. See [GitHub's guidance on removing sensitive data](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository) before planning a history rewrite.

## Data and API checks

The [bundled scores](../../demo/README.md) are historical UCI data labeled `historical_demo`. The [schema and SQL example](../architecture/churn-storage.md) show how to query a ranked list.

```bash
curl -fsS http://127.0.0.1:3000/api/v1/health/ready
curl -fsS http://127.0.0.1:3000/api/v1/scoring-runs
```

| Endpoint under `/api/v1` | Response |
|---|---|
| `GET /scoring-runs` | Historical runs, newest first. |
| `GET /dashboard/summary?run_id=3` | Customer count, average score, and highest score. Omitting the ID selects the latest run. |
| `GET /customers?run_id=3&page=1&page_size=10` | Ranked customers for one page and the total count. |
| `GET /customers/{customer_id}/risk?run_id=3` | One customer's seven features, score, and signed SHAP contributions. |

React defaults to the latest date. It uses that run ID for summary, ranking, and selected-customer requests. Changing dates resets pagination. Use a run ID from the live response in API examples.

Use `make api-test`, `make web-test`, and `make web-build` for application checks. Set `RETAILIQ_TEST_DATABASE_URL` to a separate PostgreSQL test database reachable from the host to run the database-backed tests. They use temporary schemas and apply the real Alembic scripts. Offline ML tests use the dependencies documented in [the ML notes](../../ml/README.md).
