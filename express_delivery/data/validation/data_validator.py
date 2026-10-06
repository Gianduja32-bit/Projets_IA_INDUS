"""Agrégateur de règles de contrôle qualité."""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd

from express_delivery.data.validation.validation_rule import ValidationRule


class DataValidator:
    """Applique séquentiellement un ensemble de règles de validation.

    Le validateur ne connaît pas le détail des contrôles : il orchestre des
    objets :class:`ValidationRule` qui lui sont injectés. La première règle violée
    interrompt la validation en levant ``DataValidationError``.
    """

    def __init__(self, rules: Sequence[ValidationRule]) -> None:
        self._rules = list(rules)

    def validate(self, df: pd.DataFrame) -> bool:
        """Exécute toutes les règles. Retourne ``True`` si aucune n'a échoué."""
        for rule in self._rules:
            rule.validate(df)
        return True
