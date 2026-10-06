"""Test d'intégration du pipeline d'entraînement complet."""

from express_delivery.config.settings import AppConfig
from express_delivery.domain.feature_schema import FeatureSchema
from express_delivery.pipeline.pipeline_factory import PipelineFactory
from express_delivery.tracking.null_experiment_tracker import NullExperimentTracker

_EXAMPLE_ORDER = {
    "hour": 14,
    "day_of_week": 2,
    "weekend": 0,
    "distance_km": 3.5,
    "order_value_eur": 89.9,
    "weight_kg": 2.4,
    "stock_available": 1,
    "preparation_time_min": 18,
    "carrier_capacity": 0.85,
    "weather": "normal",
    "delivery_zone": "centre",
    "customer_type": "premium",
}


def _factory(tmp_path) -> PipelineFactory:
    config = AppConfig(n_rows=400, artifacts_dir=tmp_path)
    return PipelineFactory(
        config, FeatureSchema.default(), tracker=NullExperimentTracker()
    )


def test_run_entraine_evalue_et_persiste(tmp_path):
    result = _factory(tmp_path).create_training_pipeline().run()

    assert result.model_path.exists()
    assert (tmp_path / "metrics.json").exists()
    assert (tmp_path / "features.json").exists()
    for value in result.evaluation.as_dict().values():
        assert 0.0 <= value <= 1.0


def test_predicteur_recharge_le_modele_persiste(tmp_path):
    factory = _factory(tmp_path)
    factory.create_training_pipeline().run()

    result = factory.create_predictor().predict_one(_EXAMPLE_ORDER)

    assert result.decision in {"oui", "non"}
    assert 0.0 <= result.probability <= 1.0
