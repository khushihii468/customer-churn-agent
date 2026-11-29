# Customer churn ranking in PostgreSQL

RetailIQ stores dated risk rankings so a retention analyst can review the highest-scoring customers first. Each score estimates a 90-day purchase lapse for an eligible repeat customer. The frozen model's probabilities have limited calibration, as documented in the [evaluation](../ml/retail-behavior-churn.md).

## Schema

| Table | What one row represents |
|---|---|
| `customers` | One customer. The existing internal `customer_id` is still the primary key. `(source, source_customer_id)` identifies an imported customer. UCI gives us a customer number, so imported email is blank. The migration preserves legacy customer IDs, records, and foreign keys. |
| `scoring_runs` | One batch snapshot for a source, kind, date, and model version. `as_of` is the date the features represent. `imported_at` is the time PostgreSQL received the batch. `model_version` is the SHA-256 of the supplied model artifact, and `payload_sha256` identifies the parsed predictions for that snapshot. The run also records the model name and 90-day horizon. |
| `churn_predictions` | One score for a customer in a run, linked to both parent tables by foreign keys. It stores the seven original features, the `risk_score`, the SHAP base and seven signed contributions. Missing cadence values are SQL `NULL`. SHAP contributions are a JSON object keyed by feature name. The pair `(scoring_run_id, customer_id)` is the primary key. |

A customer can have multiple predictions over time. A run can contain scores for many customers. PostgreSQL indexes predictions by run and descending risk score to support review queues. Risk scores and the SHAP base value must be between zero and one. This migration adds the churn tables alongside the existing schema. Legacy table removal requires its own migration and data review.

Every import from this command uses `data_source = 'uci_online_retail_ii'` and `run_kind = 'historical_demo'`. A database constraint prevents UCI rows from being labeled `live`. The data represents reconstructed July, August, and September 2011 snapshots. Use both data source and run kind explicitly when reading scores. The `live` kind is reserved for a future import that uses current source data.

## Import the frozen batch

The Compose stack imports the [frozen bundle](../../demo/README.md) on its first start. Use `make bootstrap` to run the migration and import again. The following direct commands are for offline work with a PostgreSQL instance reachable from the host. Configure the database settings through `.env` or environment variables. The direct importer hashes the matching model artifact bytes without loading the model. The [existing evaluation](../ml/retail-behavior-churn.md) describes how the artifacts were verified.

```bash
uv run --project apps/api alembic -c alembic.ini upgrade head
uv run --project apps/api python -m retailiq_api.import_churn_batch \
  --predictions ml/artifacts/retail_churn_behavior/batch_predictions.csv \
  --model ml/artifacts/retail_churn_behavior/churn_model.joblib
```

The [migration](../../alembic/versions/20261129_01_add_churn_scoring.py) builds on the original Alembic revision. The [importer](../../apps/api/src/retailiq_api/import_churn_batch.py) uses three steps.

1. Read the CSV and validate fields before opening the write transaction. Reject duplicate customers on a date, invalid feature values, and rows where the seven SHAP contributions plus the base value fail to reconstruct the score.
2. Try to insert each run using `INSERT ... ON CONFLICT DO NOTHING RETURNING`. A new key returns its internal run ID. For an existing key, compare the stored checksum with the new parsed rows. Matching rows are skipped, including a CSV with its rows reordered. A changed payload for the same run identity fails visibly.
3. Insert missing source customers, look up their internal IDs, and insert their predictions. `Session.begin()` commits at the end of the file or rolls back every write if any row fails. Database unique keys enforce the same identity when two import processes run concurrently.

The current batch has 3 scoring runs, 1,758 distinct customers, and 4,404 scores. Importing the same file again reports zero created runs and zero new predictions. The frozen files remain under `ml/artifacts/retail_churn_behavior/`, with these SHA-256 fingerprints.

| Artifact | SHA-256 |
|---|---|
| `churn_model.joblib` | `7a807fd8d2673320d27704e3c3dc8ec745c041c0e2ea11472a01b6f99c03418a` |
| `batch_predictions.csv` | `603c2ff773d4886dc10e0022e28bf43a3cda828d07077162251b82bb610cc1d8` |
| `evaluation.json` | `b83a6f44244197d0a100a54c70e27fe914b17f63cfd48b59867bfe58b8b50b6a` |

## Query a retention queue

This SQL joins the dated run, its predictions, and the source customer IDs. Select a specific run for the chosen source, kind, date, and model version. `ORDER BY` puts the highest risk first and breaks score ties by internal customer ID. `LIMIT 200` reflects the review capacity used in the evaluation. The JSON operator `->>` reads one named SHAP contribution.

```sql
SELECT c.source_customer_id, r.as_of, p.risk_score, p.recency_days,
       p.shap_contributions ->> 'recency_days' AS recency_contribution
FROM scoring_runs AS r
JOIN churn_predictions AS p USING (scoring_run_id)
JOIN customers AS c USING (customer_id)
WHERE r.data_source = 'uci_online_retail_ii'
  AND r.run_kind = 'historical_demo'
  AND r.as_of = DATE '2011-09-01'
  AND r.model_version = '7a807fd8d2673320d27704e3c3dc8ec745c041c0e2ea11472a01b6f99c03418a'
ORDER BY p.risk_score DESC, p.customer_id
LIMIT 200;
```

The [database tests](../../apps/api/tests/test_churn_import.py) create isolated schemas in a PostgreSQL test database. Set `RETAILIQ_TEST_DATABASE_URL` to a `postgresql+psycopg://...` URL for a role allowed to create schemas, then run `uv run --project apps/api pytest apps/api/tests`. The tests apply Alembic and check duplicates, concurrent imports, late write failure, the historical label, and preservation of a pre-existing customer.
