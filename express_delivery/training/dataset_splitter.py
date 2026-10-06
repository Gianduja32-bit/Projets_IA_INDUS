"""Séparation stratifiée du jeu de données."""

from __future__ import annotations

import pandas as pd
from sklearn.model_selection import train_test_split

from express_delivery.training.train_test_split import TrainTestSplit


class DatasetSplitter:
    """Sépare (X, y) en entraînement/test de façon stratifiée et reproductible."""

    def __init__(self, test_size: float = 0.20, random_state: int = 42) -> None:
        self._test_size = test_size
        self._random_state = random_state

    def split(self, x: pd.DataFrame, y: pd.Series) -> TrainTestSplit:
        x_train, x_test, y_train, y_test = train_test_split(
            x,
            y,
            test_size=self._test_size,
            random_state=self._random_state,
            stratify=y,
        )
        return TrainTestSplit(x_train, x_test, y_train, y_test)
