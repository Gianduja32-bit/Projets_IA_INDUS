"""Nettoyage des données brutes avant entraînement/inférence."""

from __future__ import annotations

import pandas as pd

from express_delivery.domain.feature_schema import FeatureSchema


class DataCleaner:
    """Nettoie un jeu de commandes : dédoublonnage, typage des dates, bornage.

    Responsabilité unique : produire un DataFrame cohérent. La validation (lever
    une erreur en cas d'anomalie) est, elle, déléguée au :class:`DataValidator`.
    """

    def __init__(
        self,
        schema: FeatureSchema,
        essential_columns: tuple[str, ...] | None = None,
    ) -> None:
        self._schema = schema
        self._essential_columns = essential_columns or (
            schema.identifier,
            "distance_km",
            "weight_kg",
            "stock_available",
            "preparation_time_min",
            "carrier_capacity",
            schema.target,
        )

    def clean(self, df: pd.DataFrame) -> pd.DataFrame:
        cleaned = df.copy()

        cleaned = cleaned.drop_duplicates(subset=[self._schema.identifier], keep="last")
        cleaned[self._schema.timestamp] = pd.to_datetime(
            cleaned[self._schema.timestamp], errors="coerce"
        )
        cleaned = cleaned.dropna(subset=list(self._essential_columns))

        cleaned = cleaned[cleaned["distance_km"] >= 0]
        cleaned = cleaned[cleaned["weight_kg"] >= 0]
        cleaned = cleaned[cleaned["preparation_time_min"] >= 0]
        cleaned = cleaned[cleaned["carrier_capacity"].between(0, 1)]
        cleaned = cleaned[cleaned["stock_available"].isin([0, 1])]

        return cleaned.reset_index(drop=True)
