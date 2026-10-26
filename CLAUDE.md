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
.venv/bin/python -m livraison_express_lite serve                      # FastAPI: /health, /health/ready, /predict
```

Docker: `API_PORT=8001 docker compose up --build` (host port 8000 is used by Airbyte on this machine); `docker build --target test .` runs pytest in the image. The image is multi-stage (builder trains the model, runtime is non-root, read-only, no `.env`).

## Git

GitFlow (see CONTRIBUTING.md): `main` = tagged releases, `develop` = integration, `feature/*`, `release/*`, `hotfix/*`. Conventional Commits. Dependencies use `mlflow-skinny` + `sqlalchemy` + `alembic` to keep the image small.

## Architecture

See `ARCHITECTURE-livraison-express-lite.md`. Layers: `domain` (entities) → `core/learning` (pipeline, trainer, predictor, feature contract) → `infrastructure` (repository ABCs + `implementation/dev`) → `api` / `cli`; `core/core.py` is the composition root; `config.py` uses pydantic-settings (`.env`, see `.env.example`).

## Conventions

- French docstrings/comments, English identifiers. Imports are `livraison_express_lite...` (never `src...`).
- `order_feature.py` (`FEATURE_COLUMNS`) is the feature contract; do not hardcode column lists elsewhere.
- MLflow model logging uses `serialization_format="cloudpickle"` (skops rejects `numpy.dtype`).
- Known limits (documented in the architecture doc): `Core` is a singleton, orders are in memory.
