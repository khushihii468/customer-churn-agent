# RetailIQ

RetailIQ ranks repeat retail customers for retention review based on their risk of going 90 days without a purchase. This historical UCI Online Retail II demo uses a frozen Random Forest and shows seven customer behavior features and their SHAP contributions. The dashboard reports risk scores for prioritization.

With Docker Compose v2, Make, and OpenSSL available, start the dashboard from the repository root:

```bash
make up
```

Open the dashboard at `http://127.0.0.1:3000` and the API documentation at `http://127.0.0.1:3000/docs`. The first start generates a local database secret, applies the Alembic migrations, and imports the bundled historical predictions. It requires neither the original workbook nor a training environment. Use `make down` to stop the stack and keep its database volume.

| Folder | Purpose |
|---|---|
| `apps/api` | FastAPI, PostgreSQL queries, and the historical batch importer |
| `apps/web` | React dashboard and its production build |
| `alembic` | Database migration history |
| `demo` | Frozen historical prediction bundle and checksums |
| `ml` | Offline UCI ingestion, evaluation experiments, and explanations |
| `docs` | Runbooks, schema notes, and evaluation results |

- [Start, restart, and shut down the Docker stack](docs/runbooks/local-churn-dashboard.md)
- [Deploy on one ARM64 EC2 instance in Mumbai](docs/runbooks/ec2-mumbai.md)
- [PostgreSQL schema and ranking query](docs/architecture/churn-storage.md)
- [Frozen model and evaluation](docs/ml/retail-behavior-churn.md)

[GitHub Actions](.github/workflows/ci.yml) runs the API, PostgreSQL, ML and React checks, plus the production web build and ARM64 Docker builds, on pushes to `main` and pull requests targeting `main`. Open the **Actions** tab and select a run to see each job and its step logs.
