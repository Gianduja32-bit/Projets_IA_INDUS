"""Pipeline de données sur de vrais services (job `etl` de la CI) : ERP -> MongoDB -> application.

La CI démarre MongoDB et RabbitMQ, charge les commandes de l'ERP avec
`erp_simulator/seed_mongo.py`, puis lance `pytest -m integration`. Sans les variables
`MONGO_TEST_URI` / `RABBITMQ_TEST_URL`, ces tests sont ignorés (poste de développement).
"""
import os
import time
import uuid
from datetime import date, timedelta

import pytest

from livraison_express_lite.core.learning.order_feature import FEATURE_COLUMNS, orders_to_dataframe
from livraison_express_lite.domain.entities import OrderEntity
from livraison_express_lite.infrastructure.implementation.mongo_order_repository import (
    MongoOrderRepository,
)

MONGO_URI = os.getenv("MONGO_TEST_URI")
RABBITMQ_URL = os.getenv("RABBITMQ_TEST_URL")

pytestmark = pytest.mark.integration
needs_mongo = pytest.mark.skipif(not MONGO_URI, reason="MONGO_TEST_URI non défini")
needs_rabbitmq = pytest.mark.skipif(not RABBITMQ_URL, reason="RABBITMQ_TEST_URL non défini")


@pytest.fixture(scope="module")
def repository():
    repository = MongoOrderRepository(MONGO_URI)
    yield repository
    repository.close()


# ---------------------------------------------------------------- MongoDB (extraction)


@needs_mongo
def test_les_commandes_de_l_erp_sont_lisibles(repository):
    assert repository.count() >= 1000


@needs_mongo
def test_qualite_des_donnees_d_entrainement(repository):
    orders, labels = repository.get_training_data()
    frame = orders_to_dataframe(orders)
    assert list(frame.columns) == FEATURE_COLUMNS  # contrat des variables respecté
    assert not frame.isna().any().any()  # historique 2023+ complet
    assert frame["hour"].between(0, 23).all()
    assert frame["distance_km"].between(0, 100).all()
    assert frame["weight_kg"].gt(0).all()
    assert set(frame["delivery_zone"]) <= {"centre", "suburb", "rural"}
    assert set(frame["customer_type"]) <= {"individual", "business"}
    assert len({order.order_id for order in orders}) == len(orders)  # pas de doublon
    assert all(isinstance(order.order_date, date) for order in orders)  # datetime BSON -> date
    positive_rate = sum(labels) / len(labels)
    assert 0.2 < positive_rate < 0.9  # les deux classes sont représentées


@needs_mongo
def test_lecture_incrementale_sur_un_vrai_mongodb(repository):
    last = repository.get_last_order_id()
    assert repository.get_orders_after(last, limit=10) == []
    first = repository.get_orders_after(None, limit=3)
    assert [o.order_id for o in first] == sorted(o.order_id for o in first)
    since = date.today() - timedelta(days=60)
    recent = repository.get_orders_after(None, limit=10_000, since=since)
    assert recent and all(order.order_date >= since for order in recent)


# ---------------------------------------------------------------- RabbitMQ (temps réel)


@needs_rabbitmq
def test_une_livraison_publiee_arrive_chez_le_logisticien():
    from livraison_express_lite.streaming.board import Broadcaster, DeliveryBoard
    from livraison_express_lite.streaming.broker import QueuePublisher, connect
    from livraison_express_lite.streaming.logistician import DeliveryConsumer
    from livraison_express_lite.streaming.messages import DeliveryMessage

    queue = f"test_livraisons_{uuid.uuid4().hex[:8]}"
    board = DeliveryBoard()
    consumer = DeliveryConsumer(RABBITMQ_URL, queue, board, Broadcaster())
    publisher = QueuePublisher(RABBITMQ_URL, queue)
    orders = [
        OrderEntity(
            hour=9, day_of_week=2, weekend=0, distance_km=3.0, order_value_eur=50.0,
            weight_kg=1.0, stock_available=1, preparation_time_min=10.0, carrier_capacity=30.0,
            weather="clear", delivery_zone="centre", customer_type="business",
            order_id=f"ERP-{number:08d}", order_date=date.today(),
        )
        for number in range(1, 6)
    ]
    try:
        consumer.start()
        for order in orders:
            message = DeliveryMessage.from_order(
                order, {"express_eligible": True, "probability": 0.8, "model_version": "test"}
            )
            publisher.publish(message.to_json(), message_id=message.order_id, headers={})
        deadline = time.monotonic() + 15
        while board.counts()["to_prepare"] < len(orders) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert board.counts() == {"to_prepare": 5, "express_to_prepare": 5, "prepared": 0}
    finally:
        consumer.stop()
        publisher.reset()
        connection = connect(RABBITMQ_URL, "nettoyage-tests")
        connection.channel().queue_delete(queue)
        connection.close()
