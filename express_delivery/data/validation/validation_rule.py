"""Interface commune des règles de contrôle qualité."""

from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class ValidationRule(ABC):
    """Règle de validation atomique.

    Chaque règle vérifie un invariant précis et lève
    :class:`~express_delivery.exceptions.DataValidationError` s'il est violé.
    Les règles sont composées par :class:`DataValidator` : on enrichit la
    validation en ajoutant une règle, sans modifier l'existant (principe
    ouvert/fermé).
    """

    @abstractmethod
    def validate(self, df: pd.DataFrame) -> None:
        """Valide ``df`` ou lève ``DataValidationError``."""
        raise NotImplementedError
