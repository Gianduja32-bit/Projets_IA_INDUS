"""Règle : absence de valeurs manquantes sur des colonnes données."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from express_delivery.data.validation.validation_rule import ValidationRule
from express_delivery.exceptions import DataValidationError


class NoMissingValuesRule(ValidationRule):
    """Vérifie que les colonnes indiquées ne contiennent aucune valeur manquante."""

    def __init__(self, columns: Iterable[str]) -> None:
        self._columns = list(columns)

    def validate(self, df: pd.DataFrame) -> None:
        for column in self._columns:
            if df[column].isna().any():
                raise DataValidationError(
                    f"La colonne '{column}' contient des valeurs manquantes."
                )
