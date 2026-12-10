"""RabbitMQ : connexion, file `livraisons_du_jour` et publication confirmée (ADR-0014).

Garanties retenues (cours 6) :

- file **quorum** (`x-queue-type: quorum`) : durable et répliquée (sur plusieurs nœuds
  dans un cluster), elle survit au redémarrage du broker ;
- messages **persistants** (`delivery_mode=2`) : écrits sur disque, pas seulement en mémoire ;
- **confirmations de publication** (publisher confirms) : `publish` ne rend la main qu'une
  fois le message accepté par le broker, sinon il lève une exception et le publisher
  réessaie : aucune commande n'est perdue (livraison « au moins une fois ») ;
- côté consommateur, **acquittement manuel** après traitement (voir `logistician.py`).

Conservation limitée (cours 8, ADR-0013) : chaque message porte une **durée de vie**
(propriété AMQP `expiration`, 24 h par défaut). Une commande du jour qu'aucune interface n'a
lue dans ce délai est supprimée par RabbitMQ. La durée est portée par le message et non par
un argument de la file : une file déjà déclarée n'a pas à être recréée.
"""
from __future__ import annotations

import logging
import time

import pika
import pika.exceptions
from pika.adapters.blocking_connection import BlockingChannel

logger = logging.getLogger(__name__)

QUEUE_ARGUMENTS = {"x-queue-type": "quorum"}


def connect(url: str, connection_name: str) -> pika.BlockingConnection:
    """Ouvrir une connexion AMQP ; `url` contient le mot de passe (secret `rabbitmq_url`)."""
    parameters = pika.URLParameters(url)
    parameters.heartbeat = 30
    parameters.blocked_connection_timeout = 60
    # Nom visible dans l'interface de RabbitMQ (onglet Connections).
    parameters.client_properties = {"connection_name": connection_name}
    return pika.BlockingConnection(parameters)


def declare_queue(channel: BlockingChannel, queue: str) -> None:
    """Déclarer la file ; idempotent, donc fait à l'identique par le producteur et le consommateur."""
    channel.queue_declare(queue=queue, durable=True, arguments=QUEUE_ARGUMENTS)


class QueuePublisher:
    """Publie des messages persistants dans une file, avec confirmation du broker.

    La connexion est ouverte au premier envoi puis réutilisée ; après une erreur, `reset()`
    la referme et l'envoi suivant en rouvre une (redémarrage de RabbitMQ par exemple).
    """

    def __init__(self, url: str, queue: str, message_ttl_seconds: float = 0):
        """`message_ttl_seconds` : durée de vie d'un message non lu ; 0 = illimitée."""
        self._url = url
        self._queue = queue
        # RabbitMQ attend la durée de vie en millisecondes, sous forme de texte.
        self._expiration = (
            str(int(message_ttl_seconds * 1000)) if message_ttl_seconds > 0 else None
        )
        self._connection: pika.BlockingConnection | None = None
        self._channel: BlockingChannel | None = None

    def _ready_channel(self) -> BlockingChannel:
        if self._channel is None or self._channel.is_closed:
            self.reset()
            self._connection = connect(self._url, "livraison-publisher")
            self._channel = self._connection.channel()
            declare_queue(self._channel, self._queue)
            self._channel.confirm_delivery()
            logger.info("Connecté à RabbitMQ (file=%s)", self._queue)
        return self._channel

    def publish(self, body: bytes, message_id: str, headers: dict[str, str]) -> None:
        """Publier un message persistant.

        Raises:
            pika.exceptions.AMQPError: message refusé (non confirmé) ou broker injoignable.
        """
        self._ready_channel().basic_publish(
            exchange="",
            routing_key=self._queue,
            body=body,
            mandatory=True,
            properties=pika.BasicProperties(
                content_type="application/json",
                delivery_mode=pika.DeliveryMode.Persistent,
                expiration=self._expiration,
                message_id=message_id,
                timestamp=int(time.time()),
                headers=headers,
            ),
        )

    def sleep(self, seconds: float) -> None:
        """Attendre en entretenant la connexion (les heartbeats AMQP continuent)."""
        if self._connection is not None and self._connection.is_open:
            self._connection.sleep(seconds)
        else:
            time.sleep(seconds)

    def reset(self) -> None:
        """Refermer la connexion, sans erreur si elle est déjà perdue."""
        connection, self._connection, self._channel = self._connection, None, None
        if connection is not None and connection.is_open:
            try:
                connection.close()
            except pika.exceptions.AMQPError:
                pass
