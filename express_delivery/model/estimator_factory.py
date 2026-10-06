"""Fabrique d'estimateurs (patron Factory Method)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from sklearn.base import BaseEstimator


class EstimatorFactory(ABC):
    """Produit l'estimateur de classification à placer en fin de pipeline.

    Introduire un nouvel algorithme revient à ajouter une fabrique concrète : le
    reste du pipeline reste inchangé (principe ouvert/fermé).
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Nom lisible de l'estimateur (journalisé comme paramètre d'expérience)."""
        raise NotImplementedError

    @abstractmethod
    def create(self) -> BaseEstimator:
        """Instancie un estimateur non entraîné."""
        raise NotImplementedError
