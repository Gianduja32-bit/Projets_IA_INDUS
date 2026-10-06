"""Règle : unicité des valeurs d'une colonne (ex. identifiant de commande)."""

from __future__ import annotations

import pandas as pd

from express_delivery.data.validation.validation_rule import ValidationRule
from express_delivery.exceptions import DataValidationError


class UniqueValuesRule(ValidationRule):
    """Vérifie l'absence de doublons dans une colonne."""

    def __init__(self, column: str) -> None:
        self._column = column

    def validate(self, df: pd.DataFrame) -> None:
        if df[self._column].duplicated().any():
            raise DataValidationError(
                f"La colonne '{self._column}' contient des valeurs dupliquées."
            )
