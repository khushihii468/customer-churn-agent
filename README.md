# RetailIQ

[![RetailIQ CI](https://github.com/khushihii468/customer-churn-agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/khushihii468/customer-churn-agent/actions/workflows/ci.yml)

RetailIQ helps a small retention team decide which repeat customers to review first. Choose a historical scoring date, scan the ranked queue, and select a customer to see the seven behaviors and signed SHAP contributions behind their risk score.

![RetailIQ dashboard with the September 2011 customer ranking and a selected customer's explanation](docs/images/dashboard.png)

## Run locally

With Docker running and Docker Compose, Make, and OpenSSL available:

```bash
git clone https://github.com/khushihii468/customer-churn-agent.git
cd customer-churn-agent
make up
curl -fsS http://127.0.0.1:3000/api/v1/health/ready
```

Open the [dashboard](http://127.0.0.1:3000/) or [API docs](http://127.0.0.1:3000/docs). On first startup, Compose generates a local database secret, applies migrations, and imports **4,404 scores for 1,758 customers** across July, August, and September 2011. The bundled predictions are sufficient to run the app. Use `make down` to stop it and keep the database volume. [Local operations and API endpoints](docs/runbooks/local-churn-dashboard.md)

## Data, features, and model

Daqing Chen's Online Retail II dataset contains transactions from one UK online retailer from December 2009 through December 2011. After removing exact duplicates, cancellation lines, and unusable records, the pipeline aggregates purchase lines into invoices. Each snapshot includes customers with at least two qualifying invoices in the previous 180 days. The target is **no qualifying purchase in the next 90 days**. [UCI dataset and CC BY 4.0 license](https://archive.ics.uci.edu/dataset/502/online%2Bretail%2Bii), [ingestion and label details](docs/ml/online-retail-rfm.md)

| Feature | Calculation as of the scoring date |
|---|---|
| Recency | Days since the last qualifying purchase |
| Frequency and spend | Invoice count and total purchase spend in GBP over the previous 90 days |
| Mean purchase gap | Average days between distinct purchase dates over the previous 180 days |
| Recency-to-gap ratio | Recency divided by mean purchase gap |
| Frequency change and spend change | Latest 90-day count and spend minus the corresponding values from the preceding 90 days |

Logistic Regression, Random Forest, and XGBoost were compared with a small parameter grid. The July 2011 selection used mean average precision on earlier chronological validation dates. Each fit used completed 90-day labels and fitted its own preprocessing. The selected Random Forest uses all seven features. SHAP contributions add to its model baseline to reconstruct each score. [Model selection and verification](docs/ml/retail-behavior-churn.md)

![Close-up of the deployed dashboard showing seven behavioral features and their signed SHAP points](docs/images/risk-explanation.png)

### Historical evaluation

The frozen model scored July–September 2011 without refitting. Precision at 200 is the share of reviewed customer snapshots that went 90 days without a purchase when reviewing the top 200 each month.

| Ranking | Average precision | ROC-AUC | Precision at 200 |
|---|---:|---:|---:|
| Recency rule | 0.404 | 0.618 | 47.2% |
| Logistic Regression with recency, frequency, and spend (RFM) | 0.425 | 0.671 | 48.3% |
| Matched Random Forest with RFM | 0.461 | 0.711 | 53.5% |
| **Selected Random Forest with cadence and trends** | **0.498** | **0.744** | **55.3%** |

**Scope and limitations.** The demo serves historical scores from one retailer. A 90-day lapse can end with a later purchase. The July–September period had already been inspected during an earlier experiment, so it is a historical comparison. Repeat customers and overlapping label windows make results across months correlated. The selected model's mean predicted risk was 37.4% against 28.0% observed. Use the dashboard's 0–100 scores for ranking. SHAP explains the model's score and cannot establish why a customer stopped buying. [Full evaluation and calibration](docs/ml/retail-behavior-churn.md)

## System architecture

```mermaid
flowchart LR
    browser["Browser"] -->|"Local HTTP or SSH tunnel"| web
    bundle["Frozen scores and SHAP bundle"] --> bootstrap

    subgraph stack["Docker Compose · local or EC2"]
        web["Nginx + React"] -->|"/api"| api["FastAPI"]
        api -->|"Read scores"| db[("PostgreSQL")]
        bootstrap["Alembic + import"] -->|"Initialize"| db
    end
```

Model training and scoring run offline before the bundle is built. The bootstrap container applies migrations and verifies the bundle before importing it into PostgreSQL. A Docker volume keeps the scores across restarts. Replaying the same batch adds no duplicate rows. [Bundle and checksums](demo/README.md)

### Database schema

```mermaid
erDiagram
    customers ||--o{ churn_predictions : receives
    scoring_runs ||--o{ churn_predictions : contains

    customers {
        int customer_id PK
        string source
        string source_customer_id
    }
    scoring_runs {
        int scoring_run_id PK
        date as_of
        string data_source
        string run_kind
        string model_version
    }
    churn_predictions {
        int scoring_run_id PK, FK
        int customer_id PK, FK
        float risk_score
        float shap_base_value
        jsonb shap_contributions
    }
```

Each prediction stores the seven feature values and uses the run and customer IDs as its composite key. This diagram shows the tables used by the churn dashboard. [Schema and ranking query](docs/architecture/churn-storage.md)

## Testing and deployment

Use Python 3.12, uv, and Node 22 for local checks. Run these from the repository root:

```bash
uv sync --locked --project apps/api
make api-lint api-test
npm --prefix apps/web ci
make web-test web-build
```

Set `RETAILIQ_TEST_DATABASE_URL` for the PostgreSQL integration tests. Otherwise, pytest skips the database cases. [Start a disposable test database](docs/runbooks/local-churn-dashboard.md#postgresql-integration-tests)

Run the offline ML tests in a separate Python 3.12 environment. Their fixtures work without the original workbook.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r ml/requirements-data.txt -r ml/requirements-behavior.txt
make ml-test
```

**CI is automated.** GitHub Actions runs tests, linting, the React production build, and native ARM64 Docker builds on pushes to `main` and pull requests targeting `main`. [Workflow YAML](.github/workflows/ci.yml)

**AWS deployment is manual.** The verified deployment runs Docker Compose on one Ubuntu ARM64 EC2 instance in Mumbai. The dashboard stays private and is accessed through an SSH tunnel. [EC2 setup, access, and shutdown](docs/runbooks/ec2-mumbai.md)
