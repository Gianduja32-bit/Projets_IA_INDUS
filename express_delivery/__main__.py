"""Point d'entrée en ligne de commande.

Exemples :
    python -m express_delivery train
    python -m express_delivery predict
"""

from __future__ import annotations

import argparse
import json

from express_delivery.config.settings import AppConfig
from express_delivery.domain.feature_schema import FeatureSchema
from express_delivery.pipeline.pipeline_factory import PipelineFactory

_EXAMPLE_ORDER = {
    "hour": 14,
    "day_of_week": 2,
    "weekend": 0,
    "distance_km": 3.5,
    "order_value_eur": 89.90,
    "weight_kg": 2.4,
    "stock_available": 1,
    "preparation_time_min": 18,
    "carrier_capacity": 0.85,
    "weather": "normal",
    "delivery_zone": "centre",
    "customer_type": "premium",
}


def _run_training(factory: PipelineFactory) -> None:
    result = factory.create_training_pipeline().run()
    print("Entraînement terminé.")
    if result.run_id:
        print(f"Run MLflow : {result.run_id}")
    print(f"Modèle sauvegardé : {result.model_path}")
    print("Métriques :")
    for name, value in result.evaluation.as_dict().items():
        print(f"  {name:>10} : {value:.4f}")


def _run_prediction(factory: PipelineFactory) -> None:
    predictor = factory.create_predictor()
    result = predictor.predict_one(_EXAMPLE_ORDER)
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="express-delivery",
        description="Pipeline d'éligibilité à la livraison express.",
    )
    parser.add_argument(
        "command",
        choices=["train", "predict"],
        help="train : entraîne et sauvegarde le modèle ; "
        "predict : prédit sur une commande d'exemple.",
    )
    args = parser.parse_args(argv)

    factory = PipelineFactory(AppConfig(), FeatureSchema.default())
    if args.command == "train":
        _run_training(factory)
    else:
        _run_prediction(factory)


if __name__ == "__main__":
    main()
