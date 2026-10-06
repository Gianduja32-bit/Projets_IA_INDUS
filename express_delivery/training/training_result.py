"""Objet valeur résumant une exécution d'entraînement."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from express_delivery.evaluation.evaluation_report import EvaluationReport


@dataclass(frozen=True)
class TrainingResult:
    """Résultat retourné par le pipeline d'entraînement complet."""

    model_path: Path
    evaluation: EvaluationReport
    run_id: str | None = None
