"""Abstraction : où l'application range les commandes qu'elle collecte.

Les implémentations sont dans `infrastructure/`.

Le besoin est simple et la réponse technique ne l'est pas : une commande est écrite
une fois et lue potentiellement plusieurs fois (page de surveillance, ré-exécution du
batch, analyse après incident). Le choix du support (PostgreSQL, Redis, SQLite,
fichiers, API existante) dépend de ce que vous avez, de la fréquence de lecture,
de la durée de conservation et de vos contraintes d'exploitation.

Ne partez pas du choix : partez du besoin.

Ce que la couche application exige d'un support de stockage est listé ci-dessous.
Toute solution qui ne tient pas ces méthodes ne convient pas, quelle qu'elle soit.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from ..domain.entities import OrderEntity


class OrderRepository(ABC):
    """Persistance des commandes.

    Contrat attendu par la couche application :

    - `save` enregistre la même commande sans créer de doublon (grâce à order_id)
    - `get` renvoie `None` pour un identifiant inconnu, et ne lève pas d'exception
    - les noms d'erreurs à lever sont ceux de `domain/exceptions.py`, pas ceux de la
      bibliothèque de stockage utilisée (PostgreSQL, Redis...) : l'application ne
      doit pas connaître l'infrastructure. (pour des questions de sécurités)
    """

    @abstractmethod
    def save(self, order: OrderEntity) -> None:
        """Sauvegarde d'une commande."""
        raise NotImplementedError # L'implémentation se fait dans le dossier infrastructure/

    @abstractmethod
    def get(self, order_id: str) -> OrderEntity | None:
        """Retourne la commande ayant l'identifiant #order_id.
        Retourne None si aucune commande trouvée.
        """
        raise NotImplementedError # L'implémentation se fait dans le dossier infrastructure/

    @abstractmethod
    def get_all(self) -> list[OrderEntity]:
        """Retourne l'ensemble des commandes."""
        raise NotImplementedError # L'implémentation se fait dans le dossier infrastructure/

    @abstractmethod
    def count(self) -> int:
        """Retourne le nombre de commandes."""
        raise NotImplementedError # L'implémentation se fait dans le dossier infrastructure/

    @abstractmethod
    def get_orders_after(
        self, order_id: str | None, limit: int, since: date | None = None
    ) -> list[OrderEntity]:
        """Retourne au plus `limit` commandes d'identifiant strictement supérieur à `order_id`
        (depuis le début si None), datées de `since` ou après (toutes si None), triées par
        identifiant croissant.

        Lecture incrémentale du flux de l'ERP (publisher temps réel, ADR-0014) : les
        identifiants de l'ERP sont séquentiels et de longueur fixe (`ERP-00000001`), donc
        l'ordre alphabétique est l'ordre d'arrivée.
        """
        raise NotImplementedError # L'implémentation se fait dans le dossier infrastructure/

    @abstractmethod
    def get_last_order_id(self) -> str | None:
        """Retourne l'identifiant de la commande la plus récente, None si le dépôt est vide."""
        raise NotImplementedError # L'implémentation se fait dans le dossier infrastructure/

    @abstractmethod
    def get_training_data(self) -> tuple[list[OrderEntity], list[int]]:
        """Retourne les commandes et leur label `express_eligible`, dans le même ordre."""
        raise NotImplementedError # L'implémentation se fait dans le dossier infrastructure/
