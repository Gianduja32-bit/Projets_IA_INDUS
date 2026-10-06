"""Port de suivi d'expériences (découple l'entraînement de MLflow)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from contextlib import AbstractContextManager
from typing import Any


class ExperimentTracker(ABC):
    """Abstraction de journalisation d'une expérience d'entraînement.

    Le ``ModelTrainer`` dépend de cette interface, pas de MLflow. On peut donc
    injecter un adaptateur MLflow en production et un traceur nul en test
    (principe d'inversion des dépendances + substitution de Liskov).
    """

    @property
    def last_run_id(self) -> str | None:
        """Identifiant du dernier run ouvert (``None`` si non applicable)."""
        return None

    @abstractmethod
    def start_run(self, run_name: str) -> AbstractContextManager[None]:
        """Ouvre un contexte d'exécution (``with tracker.start_run(...):``)."""
        raise NotImplementedError

    @abstractmethod
    def log_params(self, params: Mapping[str, Any]) -> None:
        raise NotImplementedError

    @abstractmethod
    def log_metrics(self, metrics: Mapping[str, float]) -> None:
        raise NotImplementedError

    @abstractmethod
    def log_model(self, model: Any, artifact_path: str) -> None:
        raise NotImplementedError
