"""Publisher : chaque nouvelle commande du jour part dans la file, avec sa prédiction (ADR-0012).

Boucle : lire les commandes arrivées après la dernière publiée -> demander à l'API si la
commande est express -> publier le message -> mémoriser la commande (checkpoint).

Livraison « au moins une fois » : le checkpoint n'avance qu'après la confirmation du
broker. Un arrêt entre les deux republie la commande au redémarrage, et le tableau du
logisticien ignore les doublons (même `order_id`). Si l'API ou RabbitMQ sont
indisponibles, rien n'est perdu : les commandes attendent dans MongoDB et le publisher
reprend là où il s'était arrêté.

En production, l'ERP publierait lui-même un événement « commande créée ». Le simulateur du
cours n'écrit que dans ses bases : le publisher lit donc MongoDB, par l'identifiant
séquentiel des commandes.
"""
from __future__ import annotations

import json
import logging
import threading
import urllib.error
import urllib.request
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any, Callable

import pika.exceptions
from opentelemetry import trace
from opentelemetry.propagate import inject
from opentelemetry.trace import SpanKind

from ..domain.entities import OrderEntity
from ..infrastructure.order_repository import OrderRepository
from .broker import QueuePublisher
from .messages import DeliveryMessage

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

MAX_RETRY_SECONDS = 60.0


class PredictionUnavailableError(Exception):
    """L'API ne peut pas prédire maintenant (arrêtée, sans modèle, clé refusée) : réessayer."""


class PredictionClient:
    """Client HTTP de `POST /predict`, authentifié par la clé d'API du publisher (rôle user)."""

    def __init__(self, base_url: str, api_key: str, timeout: float = 5.0):
        self._url = base_url.rstrip("/") + "/predict"
        self._api_key = api_key
        self._timeout = timeout

    def predict(self, order: OrderEntity) -> dict[str, Any] | None:
        """Réponse de l'API, ou None si elle refuse la commande (422 : données incomplètes).

        Raises:
            PredictionUnavailableError: API injoignable, sans modèle (503) ou clé refusée.
        """
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["X-API-Key"] = self._api_key
        inject(headers)  # en-tête traceparent : la trace continue dans l'API
        body = json.dumps(asdict(order), default=str).encode("utf-8")
        request = urllib.request.Request(self._url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            if error.code == 422:
                logger.warning("Commande %s refusée par l'API (données incomplètes)", order.order_id)
                return None
            raise PredictionUnavailableError(f"API de prédiction : HTTP {error.code}") from error
        except OSError as error:  # URLError, délai dépassé, connexion refusée
            raise PredictionUnavailableError(f"API de prédiction injoignable : {error}") from error


class Checkpoint:
    """Identifiant de la dernière commande publiée, gardé dans un fichier (écriture atomique).

    Sans fichier (`path` vide), le checkpoint ne vit qu'en mémoire : un redémarrage republie
    les commandes du jour, sans doublon au tableau.
    """

    def __init__(self, path: str | None):
        self._path = Path(path) if path else None
        self.order_id: str | None = None
        if self._path is not None and self._path.exists():
            self.order_id = self._path.read_text(encoding="utf-8").strip() or None

    def save(self, order_id: str) -> None:
        """Mémoriser la dernière commande publiée."""
        self.order_id = order_id
        if self._path is not None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = self._path.with_suffix(".tmp")
            temp_path.write_text(order_id, encoding="utf-8")
            temp_path.replace(self._path)


class OrderPublisher:
    """Publie les nouvelles commandes du jour dans la file des livraisons."""

    def __init__(
        self,
        orders: OrderRepository,
        predictor: PredictionClient,
        queue: QueuePublisher,
        checkpoint: Checkpoint,
        batch_size: int = 50,
        today: Callable[[], date] = date.today,
    ):
        self._orders = orders
        self._predictor = predictor
        self._queue = queue
        self._checkpoint = checkpoint
        self._batch_size = batch_size
        self._today = today

    def run_once(self) -> int:
        """Publier un lot de nouvelles commandes du jour ; renvoie le nombre publié.

        Raises:
            PredictionUnavailableError, pika.exceptions.AMQPError: le lot s'arrête à la
                commande en échec, qui sera retentée (le checkpoint n'a pas avancé).
        """
        orders = self._orders.get_orders_after(
            self._checkpoint.order_id, self._batch_size, since=self._today()
        )
        for order in orders:
            self._publish(order)
            self._checkpoint.save(str(order.order_id))
        if orders:
            logger.info(
                "%d commande(s) publiée(s), dernière : %s", len(orders), self._checkpoint.order_id
            )
        return len(orders)

    def _publish(self, order: OrderEntity) -> None:
        with tracer.start_as_current_span(
            "livraison.publier", kind=SpanKind.PRODUCER, attributes={"order.id": str(order.order_id)}
        ) as span:
            message = DeliveryMessage.from_order(order, self._predictor.predict(order))
            span.set_attribute("order.express", bool(message.express))
            headers: dict[str, str] = {}
            inject(headers)  # le logisticien rattache la réception du message à cette trace
            self._queue.publish(message.to_json(), message_id=message.order_id, headers=headers)

    def run_forever(self, poll_seconds: float, stop: threading.Event | None = None) -> None:
        """Publier en continu ; attendre `poll_seconds` quand il n'y a plus rien de nouveau.

        Une panne (API, RabbitMQ, MongoDB) ne termine pas le processus : on réessaie avec
        une attente qui double à chaque échec, jusqu'à une minute.
        """
        retry_seconds = poll_seconds
        logger.info("Publisher démarré (reprise après la commande %s)", self._checkpoint.order_id)
        while stop is None or not stop.is_set():
            try:
                published = self.run_once()
            except PredictionUnavailableError as error:
                logger.warning("%s : nouvel essai dans %.0f s", error, retry_seconds)
            except pika.exceptions.AMQPError as error:
                logger.warning(
                    "RabbitMQ indisponible (%r) : nouvel essai dans %.0f s", error, retry_seconds
                )
                self._queue.reset()
            except Exception:  # MongoDB indisponible, etc. : le service ne doit pas s'arrêter
                logger.exception("Échec de la publication : nouvel essai dans %.0f s", retry_seconds)
            else:
                retry_seconds = poll_seconds
                if published < self._batch_size:  # à jour : attendre les prochaines commandes
                    self._queue.sleep(poll_seconds)
                continue  # sinon, retard à rattraper : lot suivant tout de suite
            self._queue.sleep(retry_seconds)
            retry_seconds = min(retry_seconds * 2, MAX_RETRY_SECONDS)
