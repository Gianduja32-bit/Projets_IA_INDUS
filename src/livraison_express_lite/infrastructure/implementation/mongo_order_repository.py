"""`OrderRepository` branché sur la base analytique MongoDB (ADR-0006).

Lit la collection `orders` alimentée par l'ERP via l'ETL. Les documents sont convertis
en `OrderEntity` : aucun type MongoDB ne sort de cette classe.
"""
from __future__ import annotations

import logging
from dataclasses import asdict, fields
from datetime import date, datetime, time
from typing import Any

from pymongo import MongoClient, ReplaceOne

from ...domain.eligibility_rule import label_order
from ...domain.entities import OrderEntity
from ..order_repository import OrderRepository

logger = logging.getLogger(__name__)

_ORDER_FIELDS = [field.name for field in fields(OrderEntity)]
_PROJECTION = {name: 1 for name in _ORDER_FIELDS} | {"_id": 0}


class MongoOrderRepository(OrderRepository):
    """Commandes stockées dans une collection MongoDB, `order_id` unique."""

    def __init__(self, uri: str, database: str = "livraison_express", collection: str = "orders"):
        # Pas de create_index ici : l'index unique sur `order_id` appartient à l'ERP, propriétaire
        # du schéma. L'application n'a que le droit de lecture (utilisateur app_reader, ADR-0007).
        self._client: MongoClient[Any] = MongoClient(uri, serverSelectionTimeoutMS=5000)
        self._collection = self._client[database][collection]
        logger.info("Connecté à MongoDB (base=%s, collection=%s)", database, collection)

    @staticmethod
    def _to_entity(document: dict[str, Any]) -> OrderEntity:
        values = {name: document.get(name) for name in _ORDER_FIELDS}
        if isinstance(values["order_date"], datetime):
            values["order_date"] = values["order_date"].date()
        return OrderEntity(**values)

    @staticmethod
    def _to_document(order: OrderEntity) -> dict[str, Any]:
        document = asdict(order)
        if document["order_date"] is not None:
            document["order_date"] = _as_datetime(document["order_date"])
        return document

    def save(self, order: OrderEntity) -> None:
        self._collection.replace_one(
            {"order_id": order.order_id}, self._to_document(order), upsert=True
        )

    def save_many(self, orders: list[OrderEntity]) -> None:
        if orders:
            self._collection.bulk_write(
                [
                    ReplaceOne({"order_id": o.order_id}, self._to_document(o), upsert=True)
                    for o in orders
                ]
            )

    def get(self, order_id: str) -> OrderEntity | None:
        document = self._collection.find_one({"order_id": order_id}, _PROJECTION)
        return self._to_entity(document) if document else None

    def get_all(self) -> list[OrderEntity]:
        return [self._to_entity(d) for d in self._collection.find({}, _PROJECTION)]

    def get_orders_after(
        self, order_id: str | None, limit: int, since: date | None = None
    ) -> list[OrderEntity]:
        query: dict[str, Any] = {}
        if order_id is not None:
            query["order_id"] = {"$gt": order_id}
        if since is not None:
            query["order_date"] = {"$gte": _as_datetime(since)}
        cursor = self._collection.find(query, _PROJECTION).sort("order_id", 1).limit(limit)
        return [self._to_entity(document) for document in cursor]

    def get_last_order_id(self) -> str | None:
        document = self._collection.find_one(
            {}, {"order_id": 1, "_id": 0}, sort=[("order_id", -1)]
        )
        return document["order_id"] if document else None

    def get_training_data(self) -> tuple[list[OrderEntity], list[int]]:
        orders = self.get_all()
        labels = [label_order(order) for order in orders]
        logger.info("Données d'entraînement lues depuis MongoDB (commandes=%d)", len(orders))
        return orders, labels

    def count(self) -> int:
        return self._collection.count_documents({})

    def close(self) -> None:
        self._client.close()


def _as_datetime(day: date) -> datetime:
    """Date -> datetime à minuit : la représentation BSON utilisée par l'ERP."""
    return day if isinstance(day, datetime) else datetime.combine(day, time.min)
