"""Traceur nul (patron Null Object) : implémentation sans effet de bord."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from express_delivery.tracking.experiment_tracker import ExperimentTracker


class NullExperimentTracker(ExperimentTracker):
    """Ne journalise rien.

    Permet d'exécuter l'entraînement sans MLflow (tests, exécutions rapides)
    tout en respectant le contrat d':class:`ExperimentTracker`.
    """

    @contextmanager
    def start_run(self, run_name: str) -> Iterator[None]:
        yield

    def log_params(self, params: Mapping[str, Any]) -> None:
        pass

    def log_metrics(self, metrics: Mapping[str, float]) -> None:
        pass

    def log_model(self, model: Any, artifact_path: str) -> None:
        pass
