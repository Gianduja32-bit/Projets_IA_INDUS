"""Port d'accès aux données (patron Strategy)."""

from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class DataSource(ABC):
    """Abstraction d'une source de commandes.

    Les composants en aval dépendent de cette interface, pas d'une implémentation
    concrète (principe d'inversion des dépendances). On peut ainsi substituer la
    source synthétique par un lecteur CSV, une base de données ou une API sans
    modifier le pipeline.
    """

    @abstractmethod
    def load(self) -> pd.DataFrame:
        """Retourne les commandes sous forme de DataFrame."""
        raise NotImplementedError
