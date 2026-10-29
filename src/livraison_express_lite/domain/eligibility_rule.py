"""Règle métier qui produit le label `express_eligible` des commandes de l'ERP.

L'ERP ne fournit pas l'issue réelle des livraisons : les commandes arrivent sans cible.
Ce module en fabrique une, de façon **déterministe et reproductible** (le tirage est
initialisé par `order_id`), à partir d'un score métier inspiré du notebook. C'est un
label de substitution adapté à un jeu pédagogique : en production, il serait remplacé
par l'issue réelle de la livraison (voir ADR-0003).
"""
from __future__ import annotations

import math
import random

from .entities import OrderEntity

_ZONE_PENALTY = {"centre": 0.0, "suburb": 0.25, "rural": 0.45}
_WEATHER_PENALTY = {"clear": 0.0, "rain": 0.10, "wind": 0.15, "snow": 0.25}
_BUSINESS_BONUS = 0.15
_CARRIER_CAPACITY_MAX = 50.0  # l'ERP exprime la capacité sur 5 -> 50, le notebook sur 0 -> 1


def eligibility_probability(order: OrderEntity) -> float:
    """Probabilité qu'une commande soit éligible, selon les règles métier."""
    score = (
        2.5
        - 0.08 * order.distance_km
        - 0.035 * (order.preparation_time_min or 0.0)
        - 0.035 * order.weight_kg
        - _ZONE_PENALTY.get(order.delivery_zone, 0.0)
        - _WEATHER_PENALTY.get(order.weather, 0.0)
        + 1.8 * order.stock_available
        + 1.3 * order.carrier_capacity / _CARRIER_CAPACITY_MAX
        + (_BUSINESS_BONUS if order.customer_type == "business" else 0.0)
        - 0.40 * (order.weekend or 0)
        - 0.08 * max(order.hour - 18, 0)
    )
    return 1.0 / (1.0 + math.exp(-score))


def label_order(order: OrderEntity) -> int:
    """Label 0/1 reproductible : tirage de Bernoulli initialisé par `order_id`."""
    draw = random.Random(order.order_id).random()
    return int(draw < eligibility_probability(order))
