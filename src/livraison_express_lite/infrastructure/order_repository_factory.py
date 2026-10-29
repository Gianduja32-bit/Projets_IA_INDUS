"""Choix de l'implémentation d'`OrderRepository` selon la configuration."""
from __future__ import annotations

from ..config import Settings
from .order_repository import OrderRepository


def build_order_repository(settings: Settings) -> OrderRepository:
    """`memory://` -> jeu synthétique en mémoire ; `mongodb://...` -> base MongoDB."""
    url = settings.order_repository_url
    if url.startswith("mongodb"):
        from .implementation.mongo_order_repository import MongoOrderRepository

        return MongoOrderRepository(url, settings.mongo_database, settings.mongo_collection)
    if url == "memory://":
        from .implementation.dev.in_memory_order_repository import InMemoryOrderRepository

        return InMemoryOrderRepository(generated=True)
    raise ValueError(f"ORDER_REPOSITORY_URL non supportée : {url!r}")
