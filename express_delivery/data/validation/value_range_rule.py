"""Règle : valeurs comprises dans un intervalle fermé [min, max]."""

from __future__ import annotations

import pandas as pd

from express_delivery.data.validation.validation_rule import ValidationRule
from express_delivery.exceptions import DataValidationError


class ValueRangeRule(ValidationRule):
    """Vérifie que les valeurs d'une colonne restent dans l'intervalle attendu."""

    def __init__(self, column: str, minimum: float, maximum: float) -> None:
        self._column = column
        self._minimum = minimum
        self._maximum = maximum

    def validate(self, df: pd.DataFrame) -> None:
        if not df[self._column].between(self._minimum, self._maximum).all():
            raise DataValidationError(
                f"La colonne '{self._column}' doit être comprise entre "
                f"{self._minimum} et {self._maximum}."
            )
