"""Port de persistance du modèle (patron Repository)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from sklearn.pipeline import Pipeline

from express_delivery.domain.feature_schema import FeatureSchema


class ModelRepository(ABC):
    """Abstraction de sauvegarde/chargement du modèle entraîné.

    Le reste de l'application ignore le support de stockage (fichier local,
    stockage objet, registre de modèles...).
    """

    @property
    @abstractmethod
    def model_path(self) -> Path:
        """Emplacement du modèle persistant."""
        raise NotImplementedError

    @abstractmethod
    def save(
        self,
        model: Pipeline,
        *,
        metrics: dict,
        schema: FeatureSchema,
        model_version: str,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def load(self) -> Pipeline:
        raise NotImplementedError

    @abstractmethod
    def exists(self) -> bool:
        raise NotImplementedError
