"""Objet valeur représentant le résultat d'une prédiction unitaire."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class PredictionResult:
    """Résultat d'une prédiction d'éligibilité pour une commande.

    Objet valeur immuable : il transporte la décision et sa traçabilité (version
    du modèle, horodatage) jusqu'à l'appelant (API, traitement batch, etc.).
    """

    express_eligible: bool
    decision: str
    probability: float
    model_version: str
    prediction_timestamp: str

    def to_dict(self) -> dict:
        """Sérialise le résultat en dictionnaire (réponse API, journalisation)."""
        return asdict(self)
