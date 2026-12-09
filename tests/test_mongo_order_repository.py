"""Tests du MongoOrderRepository avec une base simulée en mémoire (mongomock)."""
from datetime import date, datetime

import mongomock
import pytest

from livraison_express_lite.domain.entities import OrderEntity
from livraison_express_lite.infrastructure.implementation import mongo_order_repository
from livraison_express_lite.infrastructure.implementation.mongo_order_repository import (
    MongoOrderRepository,
)


def _order(order_id: str, **overrides) -> OrderEntity:
    values = dict(
        order_id=order_id, hour=10, day_of_week=2, weekend=0, distance_km=5.0,
        order_value_eur=80.0, weight_kg=2.0, stock_available=1, preparation_time_min=15.0,
        carrier_capacity=40.0, weather="clear", delivery_zone="centre", customer_type="business",
    )
    return OrderEntity(**(values | overrides))


@pytest.fixture
def repository(monkeypatch) -> MongoOrderRepository:
    monkeypatch.setattr(mongo_order_repository, "MongoClient", mongomock.MongoClient)
    return MongoOrderRepository("mongodb://test")


def test_save_est_idempotent(repository):
    repository.save(_order("ERP-1"))
    repository.save(_order("ERP-1", distance_km=9.0))
    assert repository.count() == 1
    assert repository.get("ERP-1").distance_km == 9.0


def test_get_inconnu_renvoie_none(repository):
    assert repository.get("ERP-404") is None


def test_ignore_les_champs_hors_entite(repository):
    repository._collection.insert_one({**_order("ERP-2").__dict__, "etl_loaded_at": "2025-01-01"})
    assert repository.get("ERP-2").order_id == "ERP-2"


def test_training_data_alignes(repository):
    for i in range(20):  # bulk_write (save_many) est vérifié sur un vrai MongoDB dans Docker
        repository.save(_order(f"ERP-{i}"))
    orders, labels = repository.get_training_data()
    assert len(orders) == len(labels) == 20
    assert set(labels) <= {0, 1}


def test_date_de_commande_relue_comme_une_date(repository):
    repository._collection.insert_one(
        {**_order("ERP-3").__dict__, "order_date": datetime(2026, 12, 9)}  # format de l'ERP
    )
    assert repository.get("ERP-3").order_date == date(2026, 12, 9)


def test_lecture_incrementale_des_commandes_du_jour(repository):
    today, yesterday = date(2026, 12, 9), date(2026, 12, 8)
    for number, day in [(1, yesterday), (2, today), (3, today), (4, yesterday), (5, today)]:
        repository.save(_order(f"ERP-{number:08d}", order_date=day))
    assert repository.get_last_order_id() == "ERP-00000005"
    new_today = repository.get_orders_after("ERP-00000002", limit=10, since=today)
    assert [o.order_id for o in new_today] == ["ERP-00000003", "ERP-00000005"]
    assert [o.order_id for o in repository.get_orders_after(None, limit=2)] == [
        "ERP-00000001", "ERP-00000002"
    ]
