"""Interface du logisticien : consomme la file et affiche les livraisons du jour (ADR-0014).

- Un thread consomme `livraisons_du_jour`. L'acquittement est manuel et envoyé APRÈS
  l'inscription au tableau : un arrêt brutal entre les deux fait redélivrer le message,
  sans doublon au tableau.
- `GET /` sert la page web. `GET /events` envoie un flux Server-Sent Events (nouvelle
  livraison, livraison préparée). Une commande express déclenche une notification.
- `POST /api/deliveries/{order_id}/prepared` : le logisticien marque une livraison préparée.
- `GET /metrics` expose les livraisons reçues et à préparer, le délai de bout en bout et
  l'état de la connexion au broker.

Limite : le tableau vit en mémoire. Un redémarrage de l'interface le vide. Les messages non
encore acquittés sont alors redélivrés ; les autres avaient déjà été affichés.
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from html import escape
from importlib import resources
from typing import Any

import pika
import pika.exceptions
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from opentelemetry import trace
from opentelemetry.propagate import extract
from opentelemetry.trace import SpanKind
from pika.adapters.blocking_connection import BlockingChannel
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    ProcessCollector,
    generate_latest,
)

from ..config import Settings
from ..observability.structured_logging import configure_logging
from ..observability.tracing import configure_tracing
from .board import Broadcaster, DeliveryBoard
from .broker import connect, declare_queue
from .messages import DeliveryMessage

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

# Registre propre au logisticien : ses métriques ne se mélangent pas à celles de l'API.
REGISTRY = CollectorRegistry()
ProcessCollector(registry=REGISTRY)
RECEIVED = Counter(
    "logistician_deliveries_received_total",
    "Livraisons reçues par le logisticien (sans les doublons).",
    ["express"],
    registry=REGISTRY,
)
TO_PREPARE = Gauge(
    "logistician_deliveries_to_prepare",
    "Livraisons au tableau qui restent à préparer.",
    ["express"],
    registry=REGISTRY,
)
LATENCY = Histogram(
    "logistician_delivery_latency_seconds",
    "Délai entre la publication d'une commande et son arrivée chez le logisticien.",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60),
    registry=REGISTRY,
)
CONNECTED = Gauge(
    "logistician_broker_connected", "1 si le consommateur est connecté à RabbitMQ.",
    registry=REGISTRY,
)
REJECTED = Counter(
    "logistician_messages_rejected_total", "Messages illisibles, rejetés.", registry=REGISTRY
)
DUPLICATES = Counter(
    "logistician_duplicates_total", "Messages redélivrés déjà au tableau, ignorés.",
    registry=REGISTRY,
)

PAGE = resources.files(__package__).joinpath("static/logistician.html").read_text(encoding="utf-8")


class DeliveryConsumer(threading.Thread):
    """Consommateur RabbitMQ de la file des livraisons ; se reconnecte seul après une panne."""

    def __init__(
        self,
        url: str,
        queue: str,
        board: DeliveryBoard,
        broadcaster: Broadcaster,
        prefetch: int = 50,
    ):
        super().__init__(name="consommateur-livraisons", daemon=True)
        self._url = url
        self._queue = queue
        self._board = board
        self._broadcaster = broadcaster
        self._prefetch = prefetch
        self._stopping = threading.Event()
        self._connection: pika.BlockingConnection | None = None
        self._channel: BlockingChannel | None = None

    @property
    def connected(self) -> bool:
        """Vrai si le consommateur est abonné à la file."""
        return self._channel is not None and self._channel.is_open

    def run(self) -> None:
        retry_seconds = 1.0
        while not self._stopping.is_set():
            try:
                self._connection = connect(self._url, "livraison-logisticien")
                self._channel = self._connection.channel()
                declare_queue(self._channel, self._queue)
                # Au plus `prefetch` messages non acquittés en transit vers ce consommateur.
                self._channel.basic_qos(prefetch_count=self._prefetch)
                self._channel.basic_consume(self._queue, self.on_message)  # acquittement manuel
                CONNECTED.set(1)
                retry_seconds = 1.0
                logger.info("Abonné à la file %s", self._queue)
                self._channel.start_consuming()  # rend la main après stop()
            except (pika.exceptions.AMQPError, OSError) as error:
                if not self._stopping.is_set():
                    logger.warning(
                        "RabbitMQ indisponible (%r) : nouvel essai dans %.0f s", error, retry_seconds
                    )
            except Exception:  # erreur inattendue : le consommateur ne doit pas mourir en silence
                logger.exception("Consommateur interrompu : nouvel essai dans %.0f s", retry_seconds)
            finally:
                CONNECTED.set(0)
                self._close()
            self._stopping.wait(retry_seconds)
            retry_seconds = min(retry_seconds * 2, 30.0)

    def on_message(
        self,
        channel: BlockingChannel,
        method: pika.spec.Basic.Deliver,
        properties: pika.BasicProperties,
        body: bytes,
    ) -> None:
        """Inscrire la livraison au tableau, prévenir les pages, puis acquitter le message."""
        context = extract(properties.headers or {})  # trace commencée par le publisher
        with tracer.start_as_current_span(
            "livraison.recevoir", context=context, kind=SpanKind.CONSUMER
        ) as span:
            try:
                message = DeliveryMessage.from_json(body)
            except ValueError as error:
                # Un message illisible le resterait : le remettre en file bouclerait sans fin.
                logger.error("Message rejeté (message_id=%s) : %s", properties.message_id, error)
                REJECTED.inc()
                channel.basic_reject(method.delivery_tag, requeue=False)
                return
            span.set_attribute("order.id", message.order_id)
            span.set_attribute("order.express", bool(message.express))
            delivery = self._board.add(message)
            if delivery is None:
                DUPLICATES.inc()
            else:
                RECEIVED.labels(express=str(bool(message.express)).lower()).inc()
                LATENCY.observe(_seconds_since(message.published_at))
                self._broadcaster.publish("livraison", delivery)
                if message.express:
                    logger.info("Commande express à préparer : %s", message.order_id)
            channel.basic_ack(method.delivery_tag)

    def stop(self) -> None:
        """Arrêter la consommation (depuis un autre thread) et attendre la fin du thread."""
        self._stopping.set()
        connection, channel = self._connection, self._channel
        if connection is not None and connection.is_open and channel is not None:
            # pika n'est pas thread-safe : on demande au thread du consommateur de s'arrêter.
            connection.add_callback_threadsafe(channel.stop_consuming)
        self.join(timeout=5)

    def _close(self) -> None:
        connection, self._connection, self._channel = self._connection, None, None
        if connection is not None and connection.is_open:
            try:
                connection.close()
            except pika.exceptions.AMQPError:
                pass


def _seconds_since(iso_timestamp: str) -> float:
    try:
        published = datetime.fromisoformat(iso_timestamp)
    except ValueError:
        return 0.0
    return max((datetime.now(timezone.utc) - published).total_seconds(), 0.0)


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def create_logistician_app(settings: Settings | None = None, consume: bool = True) -> FastAPI:
    """Créer l'application du logisticien ; `consume=False` n'ouvre pas RabbitMQ (tests)."""
    settings = settings or Settings()
    configure_logging(settings)
    configure_tracing(settings)
    board = DeliveryBoard()
    broadcaster = Broadcaster()
    consumer = DeliveryConsumer(settings.rabbitmq_url, settings.delivery_queue, board, broadcaster)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        broadcaster.bind(asyncio.get_running_loop())
        if consume:
            consumer.start()
        yield
        if consume:
            consumer.stop()

    app = FastAPI(
        title="Livraisons du jour (logisticien)",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.board = board
    app.state.broadcaster = broadcaster
    app.state.consumer = consumer

    # Contact du DPO en bas de page (RGPD, ADR-0013), échappé comme toute valeur insérée.
    page_html = PAGE.replace("{{DPO_EMAIL}}", escape(settings.dpo_email))

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return page_html

    @app.get("/api/deliveries")
    def deliveries(limit: int = Query(300, ge=1, le=2000)) -> dict[str, Any]:
        """État du tableau : compteurs et livraisons les plus récentes."""
        return {"counts": board.counts(), "deliveries": board.snapshot(limit)}

    @app.post("/api/deliveries/{order_id}/prepared")
    def prepared(order_id: str) -> dict[str, Any]:
        """Marquer une livraison préparée ; toutes les pages ouvertes sont mises à jour."""
        delivery = board.mark_prepared(order_id)
        if delivery is None:
            raise HTTPException(status_code=404, detail="Livraison inconnue")
        broadcaster.publish("preparee", delivery)
        logger.info("Livraison %s préparée", order_id)
        return delivery

    @app.get("/events")
    async def events(request: Request) -> StreamingResponse:
        """Flux Server-Sent Events : le navigateur se reconnecte seul s'il est coupé."""
        queue = broadcaster.subscribe()

        async def stream() -> AsyncIterator[str]:
            try:
                yield "retry: 3000\n\n"
                while not await request.is_disconnected():
                    try:
                        event, data = await asyncio.wait_for(queue.get(), timeout=15)
                    except asyncio.TimeoutError:
                        yield ": maintien de la connexion\n\n"
                        continue
                    yield _sse(event, data | {"counts": board.counts()})
            finally:
                broadcaster.unsubscribe(queue)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "broker_connected": consumer.connected}

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        counts = board.counts()
        TO_PREPARE.labels(express="true").set(counts["express_to_prepare"])
        TO_PREPARE.labels(express="false").set(
            counts["to_prepare"] - counts["express_to_prepare"]
        )
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

    return app
