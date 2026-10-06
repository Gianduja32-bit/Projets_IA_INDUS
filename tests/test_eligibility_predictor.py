"""Tests du service de prédiction (isolé de scikit-learn via un modèle factice)."""

import numpy as np
import pandas as pd
import pytest

from express_delivery.domain.feature_schema import FeatureSchema
from express_delivery.domain.prediction_result import PredictionResult
from express_delivery.exceptions import MissingFeaturesError
from express_delivery.prediction.eligibility_predictor import EligibilityPredictor


class _FakeModel:
    """Modèle factice renvoyant une probabilité fixe.

    Le prédicteur dépend seulement de ``predict_proba`` : ce double de test
    démontre qu'il ne dépend pas d'une implémentation scikit-learn concrète.
    """

    def __init__(self, probability: float) -> None:
        self._probability = probability

    def predict_proba(self, x) -> np.ndarray:
        n = len(x)
        return np.column_stack(
            [np.full(n, 1.0 - self._probability), np.full(n, self._probability)]
        )


@pytest.fixture
def schema() -> FeatureSchema:
    return FeatureSchema.default()


def _complete_order(schema: FeatureSchema) -> dict:
    return {feature: 1 for feature in schema.all_features}


def test_predict_one_eligible_au_dessus_du_seuil(schema):
    predictor = EligibilityPredictor(_FakeModel(0.9), schema, "9.9.9", threshold=0.5)
    result = predictor.predict_one(_complete_order(schema))

    assert isinstance(result, PredictionResult)
    assert result.express_eligible is True
    assert result.decision == "oui"
    assert 0.0 <= result.probability <= 1.0
    assert result.model_version == "9.9.9"


def test_predict_one_non_eligible_sous_le_seuil(schema):
    predictor = EligibilityPredictor(_FakeModel(0.1), schema, "1.0.0", threshold=0.5)
    result = predictor.predict_one(_complete_order(schema))

    assert result.express_eligible is False
    assert result.decision == "non"


def test_variable_manquante_leve_erreur(schema):
    predictor = EligibilityPredictor(_FakeModel(0.5), schema, "1.0.0")
    incomplet = _complete_order(schema)
    del incomplet["distance_km"]

    with pytest.raises(MissingFeaturesError):
        predictor.predict_one(incomplet)


def test_predict_batch_enrichit_les_colonnes(schema):
    predictor = EligibilityPredictor(_FakeModel(0.8), schema, "1.0.0", threshold=0.5)
    frame = pd.DataFrame([_complete_order(schema) for _ in range(3)])

    result = predictor.predict_batch(frame)

    assert {"eligibility_probability", "express_eligible", "decision"} <= set(result.columns)
    assert list(result["decision"].unique()) == ["oui"]
    assert len(result) == 3
