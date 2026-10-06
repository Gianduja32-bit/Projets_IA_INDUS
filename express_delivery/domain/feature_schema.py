"""Schéma des variables : source unique de vérité pour les colonnes du modèle."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FeatureSchema:
    """Décrit les variables consommées par le modèle.

    Ce schéma est partagé par l'entraînement et l'inférence : il garantit que les
    mêmes colonnes, dans le même ordre, sont utilisées partout (principe DRY). Les
    collections sont des tuples pour rester immuables et hachables.
    """

    target: str
    numeric_features: tuple[str, ...]
    categorical_features: tuple[str, ...]
    identifier: str = "order_id"
    timestamp: str = "order_date"

    @property
    def all_features(self) -> list[str]:
        """Variables du modèle, numériques puis catégorielles."""
        return [*self.numeric_features, *self.categorical_features]

    @property
    def required_columns(self) -> set[str]:
        """Colonnes attendues dans un jeu de données brut valide."""
        return {self.identifier, self.timestamp, self.target, *self.all_features}

    @classmethod
    def default(cls) -> "FeatureSchema":
        """Schéma standard du projet d'éligibilité à la livraison express."""
        return cls(
            target="express_eligible",
            numeric_features=(
                "hour",
                "day_of_week",
                "weekend",
                "distance_km",
                "order_value_eur",
                "weight_kg",
                "stock_available",
                "preparation_time_min",
                "carrier_capacity",
            ),
            categorical_features=(
                "weather",
                "delivery_zone",
                "customer_type",
            ),
        )
