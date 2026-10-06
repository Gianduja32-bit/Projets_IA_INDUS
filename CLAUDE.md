# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

French MLOps teaching project ("TP IA Industrielle"). The entire codebase is one self-contained Jupyter notebook, [project_test_v1_final_final2.ipynb](project_test_v1_final_final2.ipynb), that implements a full ML lifecycle for a binary classification problem: predicting whether an order qualifies for express delivery (`express_eligible`).

The notebook is deliberately **monolithic** — it is a starting template meant to be progressively decomposed into a production MLOps system across the course's 6 sessions. The final markdown cell, "Éléments à industrialiser", is the roadmap: each in-notebook function is a seed for a future module (its docstrings/comments say so explicitly, e.g. `validate_dataset` → `data_quality.py`, `predict_order_eligibility` → "cœur d'une API FastAPI", `batch_predict_orders` → scheduled batch job). When asked to "industrialize" or extract a piece, preserve this mapping.

## Repository state

- No git repo, no dependency manifest (`requirements.txt`/`pyproject.toml`), no test harness, no CI. This is by design — packaging, testing, and CI/CD are themselves later course deliverables. Do not assume any of these exist.
- Running the notebook top-to-bottom creates two untracked directories in the working dir: `artifacts/` (model + metadata, see contract below) and `mlruns/` (local MLflow store).

## Environment & commands

Python 3.13. Dependencies are installed by the notebook's first cell (`%pip install -q pandas numpy scikit-learn matplotlib seaborn joblib mlflow`). Equivalent from a shell:

```bash
pip install pandas numpy scikit-learn matplotlib seaborn joblib mlflow
# Run the whole pipeline headless:
jupyter nbconvert --to notebook --execute --inplace project_test_v1_final_final2.ipynb
# Inspect tracked experiments (experiment name is "livraison-express", NOT PROJECT_NAME):
mlflow ui
```

- Requires **scikit-learn ≥ 1.2** (uses `OneHotEncoder(sparse_output=...)`) and **pandas 2.x**.
- The notebook was last executed on Windows (output paths show `artifacts\...` backslashes, `python.exe`); the current environment is macOS. Code uses `pathlib.Path`, so it is portable — the backslashes are just stale Windows run output, not a bug.

## Pipeline / data flow

Cells run in order and form this chain:

1. **Synthetic data** — `generate_orders_dataset()` builds 6000 fake orders. Crucially, the target is drawn from a *known* latent logistic score (see the `score = ...` formula). The model is therefore trying to recover a generating process we defined, which is why the learned coefficients rank `distance_km`, `stock_available`, `carrier_capacity`, `preparation_time_min` highest — they match the formula weights. There is no external data source.
2. **Validate** (`validate_dataset`) → **simulate bad data** → **clean** (`clean_orders_data`). Quality gate before training.
3. **Feature selection** — `FEATURE_COLUMNS` / `NUMERIC_FEATURES` / `CATEGORICAL_FEATURES` / `TARGET_COLUMN` are the contract shared by training *and* inference. `order_id`/`order_date` are intentionally excluded from the model.
4. **Train** — a single sklearn `Pipeline` = `ColumnTransformer` (numeric: median impute + scale; categorical: most-frequent impute + one-hot) → `LogisticRegression(class_weight="balanced")`. Target is imbalanced (~79% eligible), hence the balancing. Training runs inside an MLflow run ("logistic-regression-baseline") that logs params, metrics, and the model.
5. **Evaluate** → **threshold** (`predict_with_threshold`) → **serve** (`predict_order_eligibility` single, `batch_predict_orders` batch) → **persist/reload** via joblib → feature-importance → model card.

## Conventions & gotchas

- **Language split**: prose, docstrings, and print/error messages are in French; code identifiers are in English. Keep this split when editing.
- **Reproducibility**: `RANDOM_STATE = 42` is threaded through generation, split, and the model. Reuse it; don't introduce unseeded randomness.
- **Inference contract**: prediction functions validate inputs against `FEATURE_COLUMNS` and raise `ValueError` on missing features; every prediction embeds `MODEL_VERSION`. Keep both behaviors if you refactor.
- **Artifacts contract** (written to `artifacts/`, consumed by any future app/API): `express_delivery_model.joblib`, `metrics.json`, `features.json`, `batch_predictions.csv`.
- **The last code cell intentionally raises `NameError`** (`input_dataframe` is undefined) — it is a documentation snippet showing how a future app would call the model, not executable code. Do not "fix" it unless converting it into a real usage example.
- Warnings are globally silenced (`warnings.filterwarnings("ignore")`) and `datetime.utcnow()` is used (deprecated on 3.13) — be aware when touching those areas.
