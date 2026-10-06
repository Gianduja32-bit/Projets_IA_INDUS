"""Construction de la fiche descriptive du modèle (model card)."""

from __future__ import annotations

from express_delivery.config.settings import AppConfig
from express_delivery.domain.feature_schema import FeatureSchema
from express_delivery.evaluation.evaluation_report import EvaluationReport


class ModelCardBuilder:
    """Assemble un résumé documentaire du modèle et de ses limites."""

    _LIMITATIONS = (
        "Le jeu de données utilisé est synthétique.",
        "La décision ne doit pas être utilisée sans validation des règles métier.",
        "Les performances peuvent varier sur des données réelles.",
        "Le modèle ne remplace pas une analyse des contraintes opérationnelles.",
    )

    def build(
        self,
        config: AppConfig,
        schema: FeatureSchema,
        evaluation: EvaluationReport,
        estimator_name: str,
        training_rows: int,
        test_rows: int,
    ) -> dict:
        return {
            "project": config.project_name,
            "model_version": config.model_version,
            "model_type": estimator_name,
            "task": "Classification binaire",
            "target": schema.target,
            "positive_class": "Commande éligible à la livraison express",
            "negative_class": "Commande non éligible à la livraison express",
            "features": schema.all_features,
            "threshold": config.threshold,
            "training_rows": training_rows,
            "test_rows": test_rows,
            "metrics": evaluation.as_dict(),
            "limitations": list(self._LIMITATIONS),
        }
