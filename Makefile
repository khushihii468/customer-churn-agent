.PHONY: up down restart logs bootstrap api-test api-lint web-test web-build ml-test verify-all

up: .secrets/postgres_password
	docker compose up --build -d --wait

.secrets/postgres_password:
	@umask 077; mkdir -p .secrets; chmod 700 .secrets; \
	if [ ! -s "$@" ]; then \
		tmp=$$(mktemp .secrets/postgres_password.XXXXXX) && \
		openssl rand -hex 32 > "$$tmp" && chmod 0444 "$$tmp" && mv "$$tmp" "$@"; \
	fi

down:
	docker compose down

restart: .secrets/postgres_password
	docker compose down
	docker compose up -d --wait

logs:
	docker compose logs -f postgres bootstrap api web

bootstrap: .secrets/postgres_password
	docker compose run --rm --build bootstrap

api-test:
	uv run --project apps/api pytest apps/api/tests

api-lint:
	uv run --project apps/api ruff check apps/api/src apps/api/tests

web-test:
	npm --prefix apps/web test

web-build:
	npm --prefix apps/web run build

ml-test:
	python3 -m unittest discover -s tests -p 'test_*.py'

verify-all: api-lint api-test web-test web-build ml-test
