"""Implémentation de :class:`ModelRepository` basée sur joblib + JSON."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
from sklearn.pipeline import Pipeline

from express_delivery.domain.feature_schema import FeatureSchema
from express_delivery.persistence.model_repository import ModelRepository


class JoblibModelRepository(ModelRepository):
    """Persiste le modèle sur disque et ses métadonnées en JSON.

    Produit le contrat d'artefacts attendu par les consommateurs (API, batch) :
    ``express_delivery_model.joblib``, ``metrics.json`` et ``features.json``.
    """

    def __init__(
        self,
        artifacts_dir: Path | str,
        model_filename: str = "express_delivery_model.joblib",
        metrics_filename: str = "metrics.json",
        features_filename: str = "features.json",
    ) -> None:
        self._artifacts_dir = Path(artifacts_dir)
        self._model_filename = model_filename
        self._metrics_filename = metrics_filename
        self._features_filename = features_filename

    @property
    def model_path(self) -> Path:
        return self._artifacts_dir / self._model_filename

    @property
    def metrics_path(self) -> Path:
        return self._artifacts_dir / self._metrics_filename

    @property
    def features_path(self) -> Path:
        return self._artifacts_dir / self._features_filename

    def save(
        self,
        model: Pipeline,
        *,
        metrics: dict,
        schema: FeatureSchema,
        model_version: str,
    ) -> None:
        self._artifacts_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump(model, self.model_path)
        self.metrics_path.write_text(
            json.dumps(metrics, indent=2), encoding="utf-8"
        )
        features = {
            "model_version": model_version,
            "target": schema.target,
            "features": schema.all_features,
            "numeric_features": list(schema.numeric_features),
            "categorical_features": list(schema.categorical_features),
        }
        self.features_path.write_text(
            json.dumps(features, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def load(self) -> Pipeline:
        return joblib.load(self.model_path)

    def exists(self) -> bool:
        return self.model_path.exists()
