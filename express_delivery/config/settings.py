"""Configuration centralisée de l'application."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppConfig:
    """Paramètres d'exécution de l'application.

    Objet de configuration immuable injecté dans les composants. Centraliser ces
    valeurs évite de disséminer des constantes « magiques » dans le code.
    """

    project_name: str = "eligibilite-livraison-express"
    model_version: str = "1.0.0"
    random_state: int = 42

    # Données
    n_rows: int = 6000

    # Entraînement
    test_size: float = 0.20
    threshold: float = 0.5

    # Suivi d'expériences (MLflow)
    experiment_name: str = "livraison-express"
    run_name: str = "logistic-regression-baseline"

    # Persistance
    artifacts_dir: Path = Path("artifacts")
    model_filename: str = "express_delivery_model.joblib"
    metrics_filename: str = "metrics.json"
    features_filename: str = "features.json"
