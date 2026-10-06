"""Adaptateur de suivi d'expériences basé sur MLflow."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from express_delivery.tracking.experiment_tracker import ExperimentTracker


class MlflowExperimentTracker(ExperimentTracker):
    """Journalise paramètres, métriques et modèle dans MLflow.

    MLflow est importé paresseusement afin de ne pas l'imposer aux chemins qui
    n'en ont pas besoin (par exemple la simple prédiction).
    """

    def __init__(self, experiment_name: str) -> None:
        import mlflow

        self._mlflow = mlflow
        self._mlflow.set_experiment(experiment_name)
        self._last_run_id: str | None = None

    @property
    def last_run_id(self) -> str | None:
        return self._last_run_id

    @contextmanager
    def start_run(self, run_name: str) -> Iterator[None]:
        with self._mlflow.start_run(run_name=run_name) as run:
            self._last_run_id = run.info.run_id
            yield

    def log_params(self, params: Mapping[str, Any]) -> None:
        self._mlflow.log_params(dict(params))

    def log_metrics(self, metrics: Mapping[str, float]) -> None:
        self._mlflow.log_metrics(dict(metrics))

    def log_model(self, model: Any, artifact_path: str) -> None:
        import mlflow.sklearn as mlflow_sklearn

        # cloudpickle évite la sérialisation skops (qui rejette numpy.dtype).
        # MLflow 3.x privilégie `name`; `artifact_path` reste accepté (déprécié).
        kwargs = {"serialization_format": "cloudpickle"}
        try:
            mlflow_sklearn.log_model(model, name=artifact_path, **kwargs)
        except TypeError:
            mlflow_sklearn.log_model(model, artifact_path=artifact_path, **kwargs)
