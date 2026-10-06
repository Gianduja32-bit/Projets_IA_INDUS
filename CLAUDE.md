# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

French MLOps teaching project ("TP IA Industrielle"). It predicts whether an order qualifies for express delivery (`express_eligible`, binary classification). The repo holds two views of the same problem:

1. **`express_delivery/`** — the **industrialized application**: the notebook refactored into a layered, SOLID package (one class per file). This is the primary codebase.
2. **`project_test_v1_final_final2.ipynb`** — the original **reference prototype** notebook (monolithic, end-to-end). Kept as documentation of the modeling intent; the package mirrors its logic. Its final "Éléments à industrialiser" table is the course roadmap.

When changing behavior, change the package and treat the notebook as a frozen reference unless explicitly asked to update it.

## Commands

Python 3.14 in `.venv`. The system `python3` is Homebrew/PEP 668-locked, so **always use `.venv/bin/python`** (or activate the venv).

```bash
.venv/bin/python -m pip install -e ".[dev]"    # editable install + pytest
.venv/bin/python -m pytest -q                  # run the whole test suite
.venv/bin/python -m pytest tests/test_data_validator.py::test_doublon_identifiant_rejete  # single test
.venv/bin/python -m express_delivery train     # generate data → train → save artifacts (+ MLflow run)
.venv/bin/python -m express_delivery predict    # load saved model → predict on an example order
mlflow ui                                       # inspect experiments (experiment name: "livraison-express")
```

- A console script `express-delivery` is installed too (equivalent to `python -m express_delivery`).
- pytest is configured in `pyproject.toml` (`pythonpath=["."]`, `testpaths=["tests"]`).

## Application architecture

Dependencies point inward toward abstractions (DIP). Every class is in its own file; packages group by responsibility:

- **`domain/`** — framework-free value objects. `FeatureSchema` is the **single source of truth for columns**, shared by training and inference — the central contract. `PredictionResult` carries a traced prediction.
- **`config/settings.py`** — `AppConfig` (frozen dataclass): every tunable (random_state, n_rows, test_size, threshold, artifact paths, MLflow names).
- **`data/`** — `DataSource` ABC (**Strategy**) with `SyntheticDataSource`; `DataCleaner`; and `validation/`, a `ValidationRule` ABC plus one class per rule (`RequiredColumnsRule`, `ValueRangeRule`, `AllowedValuesRule`, …) composed by `DataValidator`. **Adding a check = adding a rule** (OCP), registered in `PipelineFactory.create_validator`.
- **`features/` + `model/`** — `PreprocessorBuilder` (**Builder**, ColumnTransformer); `EstimatorFactory` ABC + `LogisticRegressionFactory` (**Factory** — swap the algorithm here); `ModelPipelineBuilder` composes them into the sklearn `Pipeline`.
- **`training/`** — `DatasetSplitter`, `ModelTrainer` (orchestrates fit→evaluate→log within a tracker run), and `TrainTestSplit` / `TrainingResult` value objects.
- **`evaluation/`** — `ModelEvaluator` → `EvaluationReport`.
- **`tracking/`** — `ExperimentTracker` ABC (**Port**) with `MlflowExperimentTracker` (prod adapter) and `NullExperimentTracker` (**Null Object**, used by tests to avoid MLflow).
- **`persistence/`** — `ModelRepository` ABC (**Repository**) with `JoblibModelRepository`, which writes the artifact contract: `express_delivery_model.joblib`, `metrics.json`, `features.json` in `artifacts/`.
- **`prediction/eligibility_predictor.py`** — `EligibilityPredictor`, the future API/batch core (`predict_one` + `predict_batch`), validates inputs against the schema.
- **`pipeline/`** — `TrainingPipeline` (**Facade**: load→validate→clean→split→build→train→save) and `PipelineFactory` (**composition root**: the only place that instantiates concrete classes; injects a tracker, defaulting to MLflow via a lazy import).
- **`__main__.py`** — the `train`/`predict` CLI.

Extension points: new data source → implement `DataSource`; new model → implement `EstimatorFactory` + wire in `PipelineFactory`; new quality check → add a `ValidationRule` + register it.

## Conventions & gotchas

- **Language split**: French docstrings/comments/messages, English identifiers. Keep it.
- **`FeatureSchema` is the contract** — derive column lists from it; never hardcode them elsewhere.
- **Reproducibility**: `random_state` (default 42) flows from `AppConfig` through the data source, splitter, and estimator factory.
- **MLflow model logging forces `serialization_format="cloudpickle"`** (in `MlflowExperimentTracker.log_model`). MLflow 3.x defaults to skops, which rejects `numpy.dtype` as "untrusted types" and crashes the run. Do not remove this.
- **Tests use `NullExperimentTracker`** and a `tmp_path` artifacts dir — they never touch MLflow or the real `artifacts/`.
- Git-ignored because regenerable: `.venv/`, `artifacts/`, `mlruns/`, `mlflow.db`, `*.egg-info/`, `.pytest_cache/`.

## Reference notebook (prototype)

The notebook mirrors the package end-to-end. Two quirks are specific to it: the target is drawn from a *known* latent logistic score (so learned coefficients recover the generating formula — `distance_km`, `stock_available`, `carrier_capacity` dominate), and its **last code cell intentionally raises `NameError`** (`input_dataframe` undefined — a doc snippet, not a bug). Package metrics differ slightly from the notebook's because the notebook's duplicate-injection demo reorders one row before the split.
