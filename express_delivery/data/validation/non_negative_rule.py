"""Règle : valeurs positives ou nulles sur des colonnes données."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from express_delivery.data.validation.validation_rule import ValidationRule
from express_delivery.exceptions import DataValidationError


class NonNegativeRule(ValidationRule):
    """Vérifie que les colonnes indiquées ne contiennent pas de valeur négative."""

    def __init__(self, columns: Iterable[str]) -> None:
        self._columns = list(columns)

    def validate(self, df: pd.DataFrame) -> None:
        for column in self._columns:
            if not df[column].ge(0).all():
                raise DataValidationError(
                    f"La colonne '{column}' ne peut pas être négative."
                )
