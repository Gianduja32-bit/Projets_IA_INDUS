"""Règle : valeurs restreintes à un ensemble autorisé."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from express_delivery.data.validation.validation_rule import ValidationRule
from express_delivery.exceptions import DataValidationError


class AllowedValuesRule(ValidationRule):
    """Vérifie qu'une colonne ne contient que des valeurs autorisées."""

    def __init__(self, column: str, allowed: Iterable) -> None:
        self._column = column
        self._allowed = set(allowed)

    def validate(self, df: pd.DataFrame) -> None:
        if not df[self._column].isin(self._allowed).all():
            raise DataValidationError(
                f"La colonne '{self._column}' doit contenir uniquement : "
                f"{sorted(self._allowed)}."
            )
