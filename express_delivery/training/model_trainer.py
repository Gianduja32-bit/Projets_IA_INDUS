"""Entraînement du modèle avec journalisation de l'expérience."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sklearn.pipeline import Pipeline

from express_delivery.evaluation.evaluation_report import EvaluationReport
from express_delivery.evaluation.model_evaluator import ModelEvaluator
from express_delivery.tracking.experiment_tracker import ExperimentTracker
from express_delivery.training.train_test_split import TrainTestSplit


class ModelTrainer:
    """Entraîne un pipeline et journalise l'expérience.

    Orchestration : ouverture d'un run -> ``fit`` -> évaluation -> journalisation
    des paramètres, métriques et modèle. Le traceur et l'évaluateur sont injectés
    (dépendances abstraites), ce qui rend l'entraînement testable sans MLflow.
    """

    def __init__(self, tracker: ExperimentTracker, evaluator: ModelEvaluator) -> None:
        self._tracker = tracker
        self._evaluator = evaluator

    @property
    def last_run_id(self) -> str | None:
        """Identifiant du dernier run d'expérience, le cas échéant."""
        return self._tracker.last_run_id

    def train(
        self,
        pipeline: Pipeline,
        split: TrainTestSplit,
        run_name: str,
        params: Mapping[str, Any],
    ) -> tuple[Pipeline, EvaluationReport]:
        with self._tracker.start_run(run_name):
            pipeline.fit(split.x_train, split.y_train)
            report = self._evaluator.evaluate(pipeline, split.x_test, split.y_test)
            self._tracker.log_params(params)
            self._tracker.log_metrics(report.as_dict())
            self._tracker.log_model(pipeline, "model")
        return pipeline, report
