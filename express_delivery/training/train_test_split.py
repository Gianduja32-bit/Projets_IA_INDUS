"""Objet valeur transportant une séparation entraînement/test."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class TrainTestSplit:
    """Jeux d'entraînement et de test issus d'une même séparation.

    Nommer explicitement les quatre composantes évite les erreurs d'ordre des
    arguments lorsqu'on les passe entre composants.
    """

    x_train: pd.DataFrame
    x_test: pd.DataFrame
    y_train: pd.Series
    y_test: pd.Series
