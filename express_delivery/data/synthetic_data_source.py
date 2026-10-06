"""Source de données synthétiques (implémentation de :class:`DataSource`)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from express_delivery.data.data_source import DataSource

# Pénalités/bonus simulant une décision métier latente.
_ZONE_PENALTY = {"centre": 0.0, "proche_banlieue": 0.10, "banlieue": 0.25, "rurale": 0.45}
_WEATHER_PENALTY = {"normal": 0.0, "pluie": 0.10, "neige": 0.25, "orage": 0.30}


class SyntheticDataSource(DataSource):
    """Génère un jeu de commandes fictif mais réaliste.

    La cible ``express_eligible`` est tirée d'un score latent connu (voir la
    formule ci-dessous) : le modèle cherche donc à retrouver un processus
    génératif maîtrisé, ce qui rend les résultats reproductibles et explicables.
    """

    def __init__(self, n_rows: int = 6000, random_state: int = 42) -> None:
        self._n_rows = n_rows
        self._random_state = random_state

    def load(self) -> pd.DataFrame:
        rng = np.random.default_rng(self._random_state)
        n = self._n_rows

        order_date = pd.date_range(start="2025-01-01", end="2025-12-31", periods=n)
        day_of_week = pd.Series(order_date).dt.dayofweek.to_numpy()

        data = pd.DataFrame(
            {
                "order_id": [f"CMD-{i:06d}" for i in range(1, n + 1)],
                "order_date": order_date,
                "hour": rng.integers(7, 23, size=n),
                "day_of_week": day_of_week,
                "weekend": (day_of_week >= 5).astype(int),
                "distance_km": np.round(rng.gamma(shape=2.0, scale=4.0, size=n), 2),
                "order_value_eur": np.round(rng.uniform(10, 250, size=n), 2),
                "weight_kg": np.round(rng.uniform(0.2, 25, size=n), 2),
                "stock_available": rng.binomial(1, 0.85, size=n),
                "preparation_time_min": np.round(
                    rng.normal(loc=25, scale=10, size=n).clip(5, 90), 1
                ),
                "carrier_capacity": np.round(rng.uniform(0.2, 1.0, size=n), 2),
                "weather": rng.choice(
                    ["normal", "pluie", "neige", "orage"], size=n, p=[0.65, 0.20, 0.10, 0.05]
                ),
                "delivery_zone": rng.choice(
                    ["centre", "proche_banlieue", "banlieue", "rurale"],
                    size=n,
                    p=[0.30, 0.30, 0.25, 0.15],
                ),
                "customer_type": rng.choice(
                    ["standard", "premium"], size=n, p=[0.80, 0.20]
                ),
            }
        )

        score = (
            2.5
            - 0.18 * data["distance_km"]
            - 0.035 * data["preparation_time_min"]
            - 0.035 * data["weight_kg"]
            - data["delivery_zone"].map(_ZONE_PENALTY)
            - data["weather"].map(_WEATHER_PENALTY)
            + 1.8 * data["stock_available"]
            + 1.3 * data["carrier_capacity"]
            + (data["customer_type"] == "premium").astype(int) * 0.15
            - 0.40 * data["weekend"]
            - 0.08 * np.maximum(data["hour"] - 18, 0)
        )
        probability = 1.0 / (1.0 + np.exp(-score))
        data["express_eligible"] = rng.binomial(1, probability)

        return data
