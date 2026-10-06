"""Objet valeur regroupant les métriques d'évaluation."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class EvaluationReport:
    """Métriques de classification binaire calculées sur le jeu de test."""

    accuracy: float
    precision: float
    recall: float
    f1_score: float
    roc_auc: float

    def as_dict(self) -> dict:
        """Représentation sérialisable (journalisation MLflow, fichier JSON)."""
        return asdict(self)
