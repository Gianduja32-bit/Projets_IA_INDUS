# CLAUDE.md

## Overview

French MLOps teaching project ("TP IA Industrielle"): predicts whether an order qualifies for express delivery (`express_eligible`, binary classification). The application is `src/livraison_express_lite/` (copy of the course correction); `project_test_v1_final_final2.ipynb` is the frozen reference prototype (its last cell intentionally raises `NameError`).

## Commands

Always use `.venv/bin/python`.

```bash
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m pytest -q
.venv/bin/python -m ruff check src tests
.venv/bin/python -m livraison_express_lite train                      # train + save to notebooks/artifacts/
.venv/bin/python -m livraison_express_lite predict --file order.json
.venv/bin/python -m livraison_express_lite serve                      # FastAPI: /health, /health/ready, /predict, /model, /metrics
.venv/bin/python -m livraison_express_lite create-api-key --name erp --role user --keys-file secrets/api-keys/api_keys.json
.venv/bin/python -m livraison_express_lite publish-orders             # streaming: MongoDB -> /predict -> RabbitMQ
.venv/bin/python -m livraison_express_lite logistician                # streaming: logistician web UI (port 8090)
```

Integration tests (`pytest -m integration`, `tests/test_integration_pipeline.py`) need `MONGO_TEST_URI` and `RABBITMQ_TEST_URL`; they are skipped otherwise and run in the CI `etl` job.

Docker: `API_PORT=8001 docker compose -f docker-compose.test.yml up --build` (host port 8000 is used by Airbyte on this machine). Prod: run `./scripts/init-secrets.sh` first (idempotent, writes git-ignored `secrets/`), then `API_PORT=8001 docker compose -f docker-compose.prod.yml up -d --build`. The base prod stack is MongoDB (auth), API behind the nginx proxy (only published port, `X-API-Key` required), Prometheus, Grafana, Jaeger, node-exporter; profiles: `train`, `orchestrator` (Airflow), `erp` (simulated ERP), `streaming` (RabbitMQ, publisher, logistician UI on 8090), `logs` (ELK, heavy; the one-shot `elasticsearch-setup` installs the ILM retention: 30 days for technical logs, 1 year for the access log), `mlflow` (UI on 5500). Admin UIs bind to 127.0.0.1. Enabling Mongo auth on an existing volume needs `down -v` (init scripts run on empty volumes only). `docker build --target test .` runs pytest in the image. The image is multi-stage (runtime is non-root, read-only, no `.env`, no model: training is a job writing to the shared `/data` volume).

Data: orders come from MongoDB (ADR-0006) via `ORDER_REPOSITORY_URL`; the ERP provides no label, `domain/eligibility_rule.py` derives it. `erp_simulator/` is the course's external ERP, not part of the app.

## Git

GitFlow (see CONTRIBUTING.md): `main` = tagged releases, `develop` = integration, `feature/*`, `release/*`, `hotfix/*`. Conventional Commits. Dependencies use `mlflow-skinny` + `sqlalchemy` + `alembic` to keep the image small.

## Architecture

See `ARCHITECTURE-livraison-express-lite.md`, ADRs in `docs/adr/` (0001–0014; 0012 costs and 0013 personal data come from course 8, the streaming ADR was 0012 until 0.3.x), `docs/ci-cd.md`, `docs/rgpd.md` (GDPR file), `docs/budget.md` (cost details) and `docs/fins-de-support.md` (end-of-support dates; Airflow 2 is out of support). Layers: `domain` (entities) → `core/learning` (pipeline, trainer, predictor, quality gate, feature contract) → `infrastructure` (repository ABCs, Mongo + dev implementations) → `api` (FastAPI + `security.py`) / `cli`; cross-cutting `observability/` (metrics, OTel tracing, JSON logs) and `streaming/` (RabbitMQ publisher, logistician UI); `core/core.py` is the composition root; `config.py` uses pydantic-settings (env > `.env` > `/run/secrets`, see `.env.example`).

## Conventions

- French docstrings/comments, English identifiers. Imports are `livraison_express_lite...` (never `src...`).
- `order_feature.py` (`FEATURE_COLUMNS`) is the feature contract; do not hardcode column lists elsewhere.
- MLflow model logging uses `serialization_format="cloudpickle"` (skops rejects `numpy.dtype`).
- `train` exits with code 3 when the quality gate rejects the model (the served model is kept; Airflow marks the task skipped).
- Known limits (documented in the architecture doc): `Core` is a singleton; the logistician board lives in memory; no model registry yet.
