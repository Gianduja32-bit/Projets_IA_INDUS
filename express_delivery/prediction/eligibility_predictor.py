"""Service de prédiction d'éligibilité à la livraison express."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline

from express_delivery.domain.feature_schema import FeatureSchema
from express_delivery.domain.prediction_result import PredictionResult
from express_delivery.exceptions import MissingFeaturesError


class EligibilityPredictor:
    """Encapsule un modèle entraîné pour servir des prédictions.

    C'est le composant destiné à être exposé (API, file de messages, batch). Il
    valide la présence des variables attendues, applique le seuil de décision et
    renvoie un résultat tracé (version du modèle, horodatage UTC).
    """

    def __init__(
        self,
        model: Pipeline,
        schema: FeatureSchema,
        model_version: str,
        threshold: float = 0.5,
    ) -> None:
        self._model = model
        self._schema = schema
        self._model_version = model_version
        self._threshold = threshold

    def predict_one(self, order: Mapping) -> PredictionResult:
        """Prédit l'éligibilité d'une commande unique."""
        self._ensure_features(order.keys())
        frame = pd.DataFrame([{feature: order[feature] for feature in self._schema.all_features}])
        probability = float(self._model.predict_proba(frame)[0, 1])
        eligible = probability >= self._threshold
        return PredictionResult(
            express_eligible=bool(eligible),
            decision="oui" if eligible else "non",
            probability=round(probability, 4),
            model_version=self._model_version,
            prediction_timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def predict_batch(self, orders: pd.DataFrame) -> pd.DataFrame:
        """Prédit l'éligibilité d'un lot de commandes, colonnes enrichies."""
        self._ensure_features(orders.columns)
        result = orders.copy()
        probabilities = self._model.predict_proba(orders[self._schema.all_features])[:, 1]
        result["eligibility_probability"] = probabilities
        result["express_eligible"] = (probabilities >= self._threshold).astype(int)
        result["decision"] = np.where(result["express_eligible"] == 1, "oui", "non")
        return result

    def _ensure_features(self, available: Iterable[str]) -> None:
        missing = set(self._schema.all_features) - set(available)
        if missing:
            raise MissingFeaturesError(f"Variables manquantes : {sorted(missing)}")
