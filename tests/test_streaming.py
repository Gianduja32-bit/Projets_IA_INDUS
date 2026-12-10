"""Tests du temps réel (ADR-0014) : message, publisher, tableau, consommateur et interface.

RabbitMQ n'est pas nécessaire : la file et le canal sont remplacés par des doublures. Le
fonctionnement avec un vrai broker est vérifié dans Docker (profil `streaming`).
"""
import asyncio
import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from livraison_express_lite.config import Settings
from livraison_express_lite.domain.entities import OrderEntity
from livraison_express_lite.infrastructure.implementation.dev.in_memory_order_repository import (
    InMemoryOrderRepository,
)
from livraison_express_lite.streaming.board import Broadcaster, DeliveryBoard
from livraison_express_lite.streaming.logistician import DeliveryConsumer, create_logistician_app
from livraison_express_lite.streaming.messages import DeliveryMessage
from livraison_express_lite.streaming.publisher import (
    Checkpoint,
    OrderPublisher,
    PredictionClient,
    PredictionUnavailableError,
)

TODAY, YESTERDAY = date(2026, 12, 9), date(2026, 12, 8)
EXPRESS = {"express_eligible": True, "probability": 0.91, "model_version": "1.0.0"}


def _order(number: int, day: date = TODAY) -> OrderEntity:
    return OrderEntity(
        hour=10, day_of_week=2, weekend=0, distance_km=4.2, order_value_eur=80.0, weight_kg=2.0,
        stock_available=1, preparation_time_min=15.0, carrier_capacity=40.0, weather="clear",
        delivery_zone="centre", customer_type="business",
        order_id=f"ERP-{number:08d}", order_date=day,
    )


def _message(number: int, express: bool | None = True) -> DeliveryMessage:
    prediction = None if express is None else EXPRESS | {"express_eligible": express}
    return DeliveryMessage.from_order(_order(number), prediction)


# ---------------------------------------------------------------- message


def test_message_aller_retour_et_champs_inconnus_ignores():
    message = _message(1)
    assert DeliveryMessage.from_json(message.to_json()) == message
    newer = json.loads(message.to_json()) | {"champ_du_schema_2": "x"}
    assert DeliveryMessage.from_json(json.dumps(newer).encode()) == message
    assert message.express is True and message.order_date == "2026-12-09"


@pytest.mark.parametrize("body", [b"pas du json", b'{"order_id": "ERP-1"}', b"[1, 2]"])
def test_message_illisible_refuse(body):
    with pytest.raises(ValueError):
        DeliveryMessage.from_json(body)


# ---------------------------------------------------------------- publisher


class FakePredictor:
    def __init__(self, failing: set[str] = frozenset(), incomplete: set[str] = frozenset()):
        self.failing, self.incomplete = set(failing), set(incomplete)

    def predict(self, order):
        if order.order_id in self.failing:
            raise PredictionUnavailableError("API arrêtée")
        return None if order.order_id in self.incomplete else EXPRESS


class FakeQueue:
    def __init__(self):
        self.messages: list[DeliveryMessage] = []

    def publish(self, body, message_id, headers):
        self.messages.append(DeliveryMessage.from_json(body))

    def sleep(self, seconds):
        pass

    def reset(self):
        pass


def _repository(*orders: OrderEntity) -> InMemoryOrderRepository:
    repository = InMemoryOrderRepository(generated=False)
    for order in orders:
        repository.save(order)
    return repository


def _publisher(repository, predictor=None, queue=None, checkpoint=None) -> OrderPublisher:
    return OrderPublisher(
        repository, predictor or FakePredictor(), queue or FakeQueue(),
        checkpoint or Checkpoint(None), batch_size=10, today=lambda: TODAY,
    )


def test_publie_les_commandes_du_jour_une_seule_fois():
    queue = FakeQueue()
    repository = _repository(_order(1, YESTERDAY), _order(2), _order(3))
    publisher = _publisher(repository, queue=queue)
    assert publisher.run_once() == 2
    assert [m.order_id for m in queue.messages] == ["ERP-00000002", "ERP-00000003"]
    assert publisher.run_once() == 0  # rien de nouveau
    repository.save(_order(4))
    assert publisher.run_once() == 1


def test_api_indisponible_aucune_commande_perdue():
    queue, predictor = FakeQueue(), FakePredictor(failing={"ERP-00000002"})
    publisher = _publisher(_repository(_order(1), _order(2), _order(3)), predictor, queue)
    with pytest.raises(PredictionUnavailableError):
        publisher.run_once()
    assert [m.order_id for m in queue.messages] == ["ERP-00000001"]
    predictor.failing.clear()  # l'API revient
    publisher.run_once()
    assert [m.order_id for m in queue.messages] == ["ERP-00000001", "ERP-00000002", "ERP-00000003"]


def test_reprise_apres_redemarrage_grace_au_checkpoint(tmp_path):
    checkpoint_file = str(tmp_path / "publisher" / "derniere_commande")
    repository = _repository(_order(1), _order(2))
    _publisher(repository, checkpoint=Checkpoint(checkpoint_file)).run_once()
    repository.save(_order(3))
    queue = FakeQueue()  # nouveau processus : seul le fichier est conservé
    _publisher(repository, queue=queue, checkpoint=Checkpoint(checkpoint_file)).run_once()
    assert [m.order_id for m in queue.messages] == ["ERP-00000003"]


def test_commande_incomplete_publiee_sans_prediction():
    queue = FakeQueue()
    _publisher(_repository(_order(1)), FakePredictor(incomplete={"ERP-00000001"}), queue).run_once()
    assert queue.messages[0].express is None


class _FakeApi(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 (nom imposé par http.server)
        self.server.requests.append(self.headers)
        status, body = self.server.reply
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *args):
        pass


@pytest.fixture
def fake_api():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeApi)
    server.requests, server.reply = [], (200, EXPRESS)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


def test_client_de_prediction(fake_api):
    client = PredictionClient(f"http://127.0.0.1:{fake_api.server_port}", "cle-publisher")
    assert client.predict(_order(1)) == EXPRESS
    assert fake_api.requests[0]["X-API-Key"] == "cle-publisher"
    fake_api.reply = (422, {"detail": "champ manquant"})
    assert client.predict(_order(1)) is None
    fake_api.reply = (503, {"detail": "Modèle indisponible"})
    with pytest.raises(PredictionUnavailableError):
        client.predict(_order(1))
    with pytest.raises(PredictionUnavailableError):  # rien n'écoute sur ce port
        PredictionClient("http://127.0.0.1:9", "").predict(_order(1))


# ---------------------------------------------------------------- tableau et diffusion


def test_tableau_sans_doublon_et_compteurs():
    board = DeliveryBoard(max_items=3)
    assert board.add(_message(1)) is not None
    assert board.add(_message(1)) is None  # message redélivré
    board.add(_message(2, express=False))
    assert board.counts() == {"to_prepare": 2, "express_to_prepare": 1, "prepared": 0}
    assert board.mark_prepared("ERP-00000001")["prepared_at"] is not None
    assert board.counts() == {"to_prepare": 1, "express_to_prepare": 0, "prepared": 1}
    assert board.mark_prepared("ERP-404") is None
    for number in (3, 4, 5):  # la plus ancienne sort, les compteurs suivent
        board.add(_message(number))
    assert [d["order_id"] for d in board.snapshot()] == ["ERP-00000005", "ERP-00000004", "ERP-00000003"]
    assert board.counts() == {"to_prepare": 3, "express_to_prepare": 3, "prepared": 0}


def test_diffusion_d_un_thread_vers_asyncio():
    async def scenario():
        broadcaster = Broadcaster(queue_size=2)
        broadcaster.bind(asyncio.get_running_loop())
        queue = broadcaster.subscribe()
        for number in (1, 2, 3):  # depuis un autre thread, comme le consommateur RabbitMQ
            thread = threading.Thread(target=broadcaster.publish, args=("livraison", {"n": number}))
            thread.start()
            thread.join()
        await asyncio.sleep(0.05)
        return [await queue.get(), await queue.get()]

    # file bornée à 2 : le plus ancien événement est oublié
    assert asyncio.run(scenario()) == [("livraison", {"n": 2}), ("livraison", {"n": 3})]


# ---------------------------------------------------------------- consommateur


class FakeChannel:
    def __init__(self):
        self.acked, self.rejected = [], []

    def basic_ack(self, delivery_tag):
        self.acked.append(delivery_tag)

    def basic_reject(self, delivery_tag, requeue):
        self.rejected.append((delivery_tag, requeue))


def _deliver(consumer, channel, body: bytes, tag: int):
    method = SimpleNamespace(delivery_tag=tag)
    consumer.on_message(channel, method, SimpleNamespace(headers={}, message_id="x"), body)


def test_consommateur_acquitte_apres_inscription():
    board, published = DeliveryBoard(), []
    broadcaster = SimpleNamespace(publish=lambda event, data: published.append((event, data)))
    consumer = DeliveryConsumer("amqp://inutilise", "livraisons_du_jour", board, broadcaster)
    channel = FakeChannel()
    _deliver(consumer, channel, _message(1).to_json(), tag=1)
    _deliver(consumer, channel, _message(1).to_json(), tag=2)  # redélivrance
    _deliver(consumer, channel, b"corrompu", tag=3)
    assert channel.acked == [1, 2]
    assert channel.rejected == [(3, False)]  # pas de remise en file : elle bouclerait
    assert [event for event, _ in published] == ["livraison"]
    assert board.counts()["express_to_prepare"] == 1


# ---------------------------------------------------------------- broker : durée de vie


class _FakeConnection:
    """Connexion AMQP factice : enregistre les messages publiés sur son unique canal."""

    is_open = True

    def __init__(self):
        self.published: list[dict] = []
        self._channel = SimpleNamespace(
            is_closed=False,
            queue_declare=lambda **kwargs: None,
            confirm_delivery=lambda: None,
            basic_publish=lambda **kwargs: self.published.append(kwargs),
        )

    def channel(self):
        return self._channel

    def close(self):
        self.is_open = False


@pytest.mark.parametrize(("hours", "expiration"), [(24, "86400000"), (0, None)])
def test_duree_de_vie_des_messages(monkeypatch, hours, expiration):
    """Une livraison non lue expire après 24 h (RGPD, ADR-0013) ; 0 = pas d'expiration."""
    from livraison_express_lite.streaming import broker

    connection = _FakeConnection()
    monkeypatch.setattr(broker, "connect", lambda url, name: connection)
    publisher = broker.QueuePublisher("amqp://test", "file", message_ttl_seconds=hours * 3600)
    publisher.publish(b"{}", message_id="ERP-00000001", headers={})
    assert connection.published[0]["properties"].expiration == expiration


# ---------------------------------------------------------------- interface web


def test_interface_du_logisticien():
    app = create_logistician_app(consume=False)
    app.state.board.add(_message(1))
    with TestClient(app) as client:
        assert "Livraisons du jour" in client.get("/").text
        state = client.get("/api/deliveries").json()
        assert state["counts"]["express_to_prepare"] == 1
        assert state["deliveries"][0]["order_id"] == "ERP-00000001"
        assert client.post("/api/deliveries/ERP-00000001/prepared").json()["prepared_at"]
        assert client.post("/api/deliveries/ERP-404/prepared").status_code == 404
        metrics = client.get("/metrics").text
        assert 'logistician_deliveries_to_prepare{express="true"} 0.0' in metrics
        assert "model_loaded" not in metrics  # registre séparé de celui de l'API


def test_contact_du_dpo_en_bas_de_page():
    """Le contact du DPO est affiché (cours 8) et échappé comme toute valeur insérée."""
    settings = Settings(dpo_email="dpo@exemple.fr<b>")
    with TestClient(create_logistician_app(settings, consume=False)) as client:
        page = client.get("/").text
    assert "mailto:dpo@exemple.fr&lt;b&gt;" in page
    assert "{{DPO_EMAIL}}" not in page and "dpo@exemple.fr<b>" not in page
