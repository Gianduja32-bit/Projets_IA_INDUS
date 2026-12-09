"""Tableau des livraisons du jour et diffusion en direct vers les navigateurs (ADR-0012).

Le consommateur RabbitMQ (un thread) écrit dans le tableau ; les pages web (boucle asyncio
de FastAPI) le lisent et reçoivent les nouveautés par Server-Sent Events. D'où un verrou
autour du tableau, et `call_soon_threadsafe` pour passer d'un thread à la boucle asyncio.
"""
from __future__ import annotations

import asyncio
import threading
from collections import OrderedDict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from .messages import DeliveryMessage

Event = tuple[str, dict[str, Any]]  # (type d'événement, données JSON)


def _now_iso(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).isoformat()


@dataclass
class Delivery:
    """Une ligne du tableau : le message reçu et son état de préparation."""

    message: DeliveryMessage
    received_at: str
    prepared_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Représentation JSON envoyée à la page web."""
        return asdict(self.message) | {
            "received_at": self.received_at,
            "prepared_at": self.prepared_at,
        }


class DeliveryBoard:
    """Livraisons reçues, indexées par `order_id` : un message reçu deux fois compte une fois.

    Borné à `max_items` lignes (les plus anciennes sortent) : la mémoire reste constante
    quel que soit le débit de l'ERP. Les compteurs sont tenus à jour à chaque changement.
    """

    def __init__(self, max_items: int = 2000):
        self._items: OrderedDict[str, Delivery] = OrderedDict()
        self._max_items = max_items
        self._lock = threading.Lock()
        self._pending = 0
        self._pending_express = 0

    def add(self, message: DeliveryMessage, now: datetime | None = None) -> dict[str, Any] | None:
        """Inscrire une livraison ; None si elle est déjà au tableau (message redélivré)."""
        with self._lock:
            if message.order_id in self._items:
                return None
            delivery = Delivery(message, received_at=_now_iso(now))
            self._items[message.order_id] = delivery
            self._count(delivery, +1)
            while len(self._items) > self._max_items:
                _, evicted = self._items.popitem(last=False)
                self._count(evicted, -1)
            return delivery.to_dict()

    def mark_prepared(self, order_id: str, now: datetime | None = None) -> dict[str, Any] | None:
        """Marquer une livraison préparée (sans effet si elle l'est déjà) ; None si inconnue."""
        with self._lock:
            delivery = self._items.get(order_id)
            if delivery is None:
                return None
            if delivery.prepared_at is None:
                self._count(delivery, -1)
                delivery.prepared_at = _now_iso(now)
            return delivery.to_dict()

    def _count(self, delivery: Delivery, step: int) -> None:
        if delivery.prepared_at is None:
            self._pending += step
            if delivery.message.express:
                self._pending_express += step

    def counts(self) -> dict[str, int]:
        """Livraisons à préparer (dont express) et préparées, parmi celles du tableau."""
        with self._lock:
            return {
                "to_prepare": self._pending,
                "express_to_prepare": self._pending_express,
                "prepared": len(self._items) - self._pending,
            }

    def snapshot(self, limit: int = 300) -> list[dict[str, Any]]:
        """Les `limit` livraisons les plus récentes, la plus récente d'abord."""
        with self._lock:
            recent = list(self._items.values())[-limit:]
            return [delivery.to_dict() for delivery in reversed(recent)]


class Broadcaster:
    """Diffuse les événements du consommateur (thread) aux pages connectées (asyncio).

    Chaque page a sa propre file bornée : une page trop lente perd ses plus anciens
    événements au lieu de faire grossir la mémoire (elle peut recharger le tableau).
    """

    def __init__(self, queue_size: int = 500):
        self._loop: asyncio.AbstractEventLoop | None = None
        self._subscribers: set[asyncio.Queue[Event]] = set()
        self._lock = threading.Lock()
        self._queue_size = queue_size

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        """Retenir la boucle asyncio du serveur web (au démarrage de l'application)."""
        self._loop = loop

    def subscribe(self) -> asyncio.Queue[Event]:
        """Ouvrir la file d'événements d'une page qui se connecte."""
        queue: asyncio.Queue[Event] = asyncio.Queue(self._queue_size)
        with self._lock:
            self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Event]) -> None:
        """Fermer la file d'une page déconnectée."""
        with self._lock:
            self._subscribers.discard(queue)

    @property
    def subscribers(self) -> int:
        """Nombre de pages connectées."""
        with self._lock:
            return len(self._subscribers)

    def publish(self, event: str, data: dict[str, Any]) -> None:
        """Envoyer un événement à toutes les pages ; appelable depuis n'importe quel thread."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        with self._lock:
            subscribers = list(self._subscribers)
        for queue in subscribers:
            loop.call_soon_threadsafe(_offer, queue, (event, data))


def _offer(queue: asyncio.Queue[Event], item: Event) -> None:
    if queue.full():
        queue.get_nowait()  # on oublie le plus ancien événement
    queue.put_nowait(item)
