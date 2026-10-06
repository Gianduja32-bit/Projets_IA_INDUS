"""Fabrique concrète : régression logistique (modèle de référence)."""

from __future__ import annotations

from sklearn.base import BaseEstimator
from sklearn.linear_model import LogisticRegression

from express_delivery.model.estimator_factory import EstimatorFactory


class LogisticRegressionFactory(EstimatorFactory):
    """Régression logistique équilibrée.

    ``class_weight='balanced'`` compense le déséquilibre de la cible
    (~79 % de commandes éligibles).
    """

    def __init__(self, random_state: int = 42, max_iter: int = 1000) -> None:
        self._random_state = random_state
        self._max_iter = max_iter

    @property
    def name(self) -> str:
        return "LogisticRegression"

    def create(self) -> BaseEstimator:
        return LogisticRegression(
            max_iter=self._max_iter,
            class_weight="balanced",
            random_state=self._random_state,
        )
