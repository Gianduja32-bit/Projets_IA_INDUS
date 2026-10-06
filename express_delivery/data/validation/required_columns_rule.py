"""Règle : présence des colonnes obligatoires."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from express_delivery.data.validation.validation_rule import ValidationRule
from express_delivery.exceptions import DataValidationError


class RequiredColumnsRule(ValidationRule):
    """Vérifie que toutes les colonnes obligatoires sont présentes."""

    def __init__(self, required: Iterable[str]) -> None:
        self._required = set(required)

    def validate(self, df: pd.DataFrame) -> None:
        missing = self._required - set(df.columns)
        if missing:
            raise DataValidationError(
                f"Colonnes obligatoires absentes : {sorted(missing)}"
            )
