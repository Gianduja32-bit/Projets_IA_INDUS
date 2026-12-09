"""Message de la file `livraisons_du_jour` : une livraison à préparer (ADR-0012).

Le message ne transporte que ce dont le logisticien a besoin pour préparer le colis, pas
toutes les variables du modèle (minimisation des données). Il porte un numéro de version
de schéma : un consommateur ignore les champs qu'il ne connaît pas, donc le producteur peut
en ajouter sans casser un consommateur plus ancien.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from typing import Any

from ..domain.entities import OrderEntity

SCHEMA_VERSION = 1


@dataclass(frozen=True)
class DeliveryMessage:
    """Une commande à préparer, enrichie de la prédiction « express » du modèle.

    `express`, `probability` et `model_version` valent None quand l'API n'a pas pu prédire
    (commande incomplète) : la livraison reste à préparer, sans priorité.
    """

    order_id: str
    order_date: str | None
    hour: int
    delivery_zone: str
    customer_type: str
    distance_km: float
    weight_kg: float
    order_value_eur: float
    preparation_time_min: float | None
    express: bool | None
    probability: float | None
    model_version: str | None
    published_at: str
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def from_order(
        cls,
        order: OrderEntity,
        prediction: dict[str, Any] | None,
        published_at: datetime | None = None,
    ) -> DeliveryMessage:
        """Construire le message d'une commande et de la réponse de `POST /predict`."""
        prediction = prediction or {}
        return cls(
            order_id=str(order.order_id),
            order_date=order.order_date.isoformat() if order.order_date else None,
            hour=order.hour,
            delivery_zone=order.delivery_zone,
            customer_type=order.customer_type,
            distance_km=order.distance_km,
            weight_kg=order.weight_kg,
            order_value_eur=order.order_value_eur,
            preparation_time_min=order.preparation_time_min,
            express=prediction.get("express_eligible"),
            probability=prediction.get("probability"),
            model_version=prediction.get("model_version"),
            published_at=(published_at or datetime.now(timezone.utc)).isoformat(),
        )

    def to_json(self) -> bytes:
        """Corps du message AMQP (JSON UTF-8)."""
        return json.dumps(asdict(self), ensure_ascii=False).encode("utf-8")

    @classmethod
    def from_json(cls, body: bytes) -> DeliveryMessage:
        """Lire un corps de message ; les champs inconnus (schéma plus récent) sont ignorés.

        Raises:
            ValueError: corps illisible ou champ obligatoire manquant (message rejeté).
        """
        try:
            data = json.loads(body)
            known = {field.name for field in fields(cls)}
            return cls(**{key: value for key, value in data.items() if key in known})
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError, AttributeError) as error:
            raise ValueError(f"message illisible : {error}") from error
