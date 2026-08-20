# RetailIQ Web

Milestone 10 adds the first React + TypeScript analytics dashboard for RetailIQ.

## What it shows

- KPI summary from `/api/v1/dashboard/summary`
- at-risk customer list
- customer risk detail and explainability panel
- pricing opportunities for the selected customer
- pricing recommendation detail view
- SHAP-based model drivers for churn and demand

## Manual setup

Install dependencies from `apps/web`:

```bash
npm install
```

## Run

Start the API first from `apps/api`, then from `apps/web` run:

```bash
npm run dev
```

The frontend expects the API at:

`http://localhost:8000/api/v1`

To override it:

```bash
VITE_API_BASE_URL=http://localhost:8000/api/v1 npm run dev
```

## Build

```bash
npm run build
```

## Verification

Use the repo-level verification targets from the repository root:

```bash
make web-build
make verify-all
```

## Docker

This app is also containerized in Milestone 13 and is served through Nginx on `http://localhost:3000` when started with:

```bash
docker compose up --build
```

Milestone 14 adds a production container profile that serves the frontend on port `80` and proxies `/api/v1` through Nginx.
