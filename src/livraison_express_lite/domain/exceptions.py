"""Erreurs du domaine : l'application les comprend sans connaître l'infrastructure."""


class ModelRejectedError(Exception):
    """Le modèle entraîné n'a pas passé le contrôle qualité : il n'est pas publié (ADR-0011)."""
