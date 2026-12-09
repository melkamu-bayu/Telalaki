# Common commands (DOC-20 §6). Works with GNU make on Windows (cmd), Linux and macOS.
# Recipes use only `cd dir && command` so they run in both cmd.exe and sh.

COMPOSE = docker compose -f infra/docker/compose.yaml --env-file infra/docker/.env
BACKEND = cd apps/backend &&

.PHONY: help env up down reset logs ps backend-check backend-test backend-test-integration schema-check alerts-test k8s-check

help:
	@echo env                      - create infra/docker/.env with random local passwords (never overwrites)
	@echo up                       - build and start the local stack, wait until healthy
	@echo down                     - stop the stack (data kept)
	@echo reset                    - stop the stack and DELETE local data volumes
	@echo logs / ps                - follow logs / list services
	@echo backend-check            - ruff, format check, mypy, import-linter, unit tests
	@echo backend-test-integration - integration tests against the running stack
	@echo schema-check             - run docs/05-database-design/schema.sql on PostgreSQL + PostGIS
	@echo alerts-test              - unit-test the Prometheus alert rules (promtool)
	@echo k8s-check                - build the Kubernetes manifests and validate them against the API schemas

env:
	python scripts/make_env.py

up:
	$(COMPOSE) up -d --build --wait

down:
	$(COMPOSE) down

reset:
	$(COMPOSE) down --volumes

logs:
	$(COMPOSE) logs -f

ps:
	$(COMPOSE) ps

backend-check:
	$(BACKEND) uv run ruff check .
	$(BACKEND) uv run ruff format --check .
	$(BACKEND) uv run mypy
	$(BACKEND) uv run lint-imports
	$(BACKEND) uv run pytest -q

backend-test: backend-check

# The tests drive the dispatcher themselves with an explicit clock; the stack's scheduler
# would race them on the same database, so it is paused during the run.
backend-test-integration:
	-$(COMPOSE) stop scheduler
	$(COMPOSE) --profile test run --rm --build backend-test; status=$$?; 		$(COMPOSE) start scheduler >/dev/null 2>&1; exit $$status

schema-check:
	docker run --rm -v "$(CURDIR)/docs/05-database-design:/schema:ro" -v "$(CURDIR)/infra/ci:/ci:ro" postgis/postgis:16-3.4 sh /ci/schema-check.sh

alerts-test:
	docker run --rm -v "$(CURDIR)/infra/monitoring:/m:ro" -w /m --entrypoint promtool prom/prometheus:v3.5.0 test rules alerts.test.yml

k8s-check:
	docker run --rm -v "$(CURDIR)/infra/k8s:/k:ro" registry.k8s.io/kustomize/kustomize:v5.6.0 build /k/base > .k8s-base.yaml
	docker run --rm -v "$(CURDIR)/infra/k8s:/k:ro" registry.k8s.io/kustomize/kustomize:v5.6.0 build /k/migrate > .k8s-migrate.yaml
	{ cat .k8s-base.yaml; echo ---; cat .k8s-migrate.yaml; } | docker run --rm -i ghcr.io/yannh/kubeconform:v0.7.0 -strict -summary -kubernetes-version 1.33.0 -; 	status=$$?; rm -f .k8s-base.yaml .k8s-migrate.yaml; exit $$status
