"""Tests du contrat de prédiction : features, seuil et forme du résultat."""
from livraison_express_lite.core.learning.ml_pipeline import MLPipeline
from livraison_express_lite.core.learning.ml_predict import MLPredict
from livraison_express_lite.core.learning.order_feature import FEATURE_COLUMNS, orders_to_dataframe
from livraison_express_lite.infrastructure.implementation.dev.order_generator import (
    generate_labeled_orders,
)


def _trained_pipeline():
    orders, labels = generate_labeled_orders(n_rows=500)
    pipeline = MLPipeline().get_model_pipeline()
    pipeline.fit(orders_to_dataframe(orders), labels)
    return pipeline, orders


def test_orders_to_dataframe_respecte_le_contrat_de_colonnes():
    _, orders = _trained_pipeline()
    assert list(orders_to_dataframe(orders[:3]).columns) == FEATURE_COLUMNS


def test_prediction_bien_formee():
    pipeline, orders = _trained_pipeline()
    prediction = MLPredict(pipeline).predict(orders[0])
    assert 0.0 <= prediction.probability <= 1.0
    assert prediction.decision == ("oui" if prediction.express_eligible else "non")


def test_seuil_extreme_change_la_decision():
    pipeline, orders = _trained_pipeline()
    assert MLPredict(pipeline, threshold=0.0).predict(orders[0]).express_eligible is True
    assert MLPredict(pipeline, threshold=1.1).predict(orders[0]).express_eligible is False
