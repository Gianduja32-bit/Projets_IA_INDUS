"""Assemblage du pipeline complet préprocesseur + estimateur (patron Builder)."""

from __future__ import annotations

from sklearn.pipeline import Pipeline

from express_delivery.features.preprocessor_builder import PreprocessorBuilder
from express_delivery.model.estimator_factory import EstimatorFactory


class ModelPipelineBuilder:
    """Construit le :class:`~sklearn.pipeline.Pipeline` entraînable.

    Dépend d'abstractions injectées (un ``PreprocessorBuilder`` et une
    ``EstimatorFactory``), jamais d'implémentations concrètes (DIP).
    """

    def __init__(
        self,
        preprocessor_builder: PreprocessorBuilder,
        estimator_factory: EstimatorFactory,
    ) -> None:
        self._preprocessor_builder = preprocessor_builder
        self._estimator_factory = estimator_factory

    @property
    def estimator_name(self) -> str:
        return self._estimator_factory.name

    def build(self) -> Pipeline:
        return Pipeline(
            steps=[
                ("preprocessor", self._preprocessor_builder.build()),
                ("classifier", self._estimator_factory.create()),
            ]
        )
