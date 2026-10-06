"""Évaluation d'un modèle entraîné."""

from __future__ import annotations

import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline

from express_delivery.evaluation.evaluation_report import EvaluationReport


class ModelEvaluator:
    """Calcule les métriques standard à partir des prédictions du modèle.

    Responsabilité unique : transformer (modèle, jeu de test) en
    :class:`EvaluationReport`. Les valeurs sont converties en ``float`` natif pour
    rester sérialisables en JSON.
    """

    def evaluate(
        self, model: Pipeline, x_test: pd.DataFrame, y_test: pd.Series
    ) -> EvaluationReport:
        y_pred = model.predict(x_test)
        y_proba = model.predict_proba(x_test)[:, 1]
        return EvaluationReport(
            accuracy=float(accuracy_score(y_test, y_pred)),
            precision=float(precision_score(y_test, y_pred, zero_division=0)),
            recall=float(recall_score(y_test, y_pred, zero_division=0)),
            f1_score=float(f1_score(y_test, y_pred, zero_division=0)),
            roc_auc=float(roc_auc_score(y_test, y_proba)),
        )
