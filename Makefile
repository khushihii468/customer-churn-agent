API_DIR=apps/api

.PHONY: api-install api-run api-test api-lint db-migrate db-seed synthetic-data synthetic-data-test feature-pipeline feature-pipeline-test churn-train churn-train-test churn-eval churn-eval-test demand-train demand-train-test pricing-engine pricing-engine-test shap-explain shap-explain-test ml-test web-build verify-all docker-up docker-down docker-build docker-migrate docker-seed prod-config prod-deploy prod-down prod-build

api-install:
	cd $(API_DIR) && uv sync --dev

api-run:
	cd $(API_DIR) && uv run uvicorn retailiq_api.main:app --app-dir src --reload --host 0.0.0.0 --port 8000

api-test:
	cd $(API_DIR) && uv run pytest

api-lint:
	cd $(API_DIR) && uv run ruff check src tests

db-migrate:
	cd $(API_DIR) && uv run alembic -c ../../alembic.ini upgrade head

db-seed:
	set -a && . ./.env && set +a && psql "postgresql://$$POSTGRES_USER:$$POSTGRES_PASSWORD@$$POSTGRES_HOST:$$POSTGRES_PORT/$$POSTGRES_DB" -f "sql/seeds/001_reference_data.sql"

synthetic-data:
	python3 -m ml.pipelines.synthetic_data

synthetic-data-test:
	python3 -m unittest tests/test_synthetic_data_generator.py

feature-pipeline:
	python3 -m ml.features.feature_pipeline --input-dir data/processed/synthetic/sample_check --output-dir data/processed/features/sample_check

feature-pipeline-test:
	python3 -m unittest tests/test_feature_pipeline.py

churn-train:
	python3 -m ml.training.churn_model --input-path data/processed/features/sample_check/customer_churn_features.csv --output-dir ml/artifacts/churn_model

churn-train-test:
	python3 -m unittest tests/test_churn_training.py

churn-eval:
	python3 -m ml.evaluation.churn_model_eval --model-path ml/artifacts/churn_model/churn_model.joblib --input-path data/processed/features/sample_check/customer_churn_features.csv --output-dir ml/evaluation/churn_model

churn-eval-test:
	python3 -m unittest tests/test_churn_evaluation.py

demand-train:
	python3 -m ml.training.demand_model --input-path data/processed/features/sample_check/product_demand_features.csv --output-dir ml/artifacts/demand_model

demand-train-test:
	python3 -m unittest tests/test_demand_training.py

pricing-engine:
	python3 -m ml.inference.pricing_engine --churn-model-path ml/artifacts/churn_model/churn_model.joblib --demand-model-path ml/artifacts/demand_model/demand_model.joblib --customer-features-path data/processed/features/sample_check/customer_churn_features.csv --product-features-path data/processed/features/sample_check/product_demand_features.csv --products-path data/processed/synthetic/sample_check/products.csv --competitor-prices-path data/processed/synthetic/sample_check/competitor_prices.csv --inventory-snapshots-path data/processed/synthetic/sample_check/inventory_snapshots.csv --output-dir ml/inference/pricing_output

pricing-engine-test:
	python3 -m unittest tests/test_pricing_engine.py

shap-explain:
	python3 -m ml.explainability.shap_explanations --churn-model-path ml/artifacts/churn_model/churn_model.joblib --demand-model-path ml/artifacts/demand_model/demand_model.joblib --customer-features-path data/processed/features/sample_check/customer_churn_features.csv --product-features-path data/processed/features/sample_check/product_demand_features.csv --output-dir ml/explainability/output

shap-explain-test:
	python3 -m unittest tests/test_shap_explanations.py

ml-test:
	python3 -m unittest discover -s tests -p 'test_*.py'

web-build:
	cd apps/web && npm run build

verify-all:
	python3 -m unittest discover -s tests -p 'test_*.py'
	cd $(API_DIR) && uv run pytest
	cd apps/web && npm run build

docker-build:
	docker compose build

docker-up:
	docker compose up --build

docker-down:
	docker compose down

docker-migrate:
	docker compose run --rm api alembic -c /app/alembic.ini upgrade head

docker-seed:
	docker compose exec -T postgres psql -U retailiq_user -d retailiq < sql/seeds/001_reference_data.sql

prod-config:
	docker compose -f docker-compose.prod.yml config

prod-build:
	docker compose -f docker-compose.prod.yml build

prod-deploy:
	./infra/scripts/deploy_prod.sh

prod-down:
	docker compose -f docker-compose.prod.yml down
