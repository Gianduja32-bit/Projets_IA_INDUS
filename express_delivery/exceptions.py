"""Exceptions métier de l'application."""


class DataValidationError(Exception):
    """Levée lorsqu'un contrôle qualité des données échoue."""


class MissingFeaturesError(ValueError):
    """Levée lorsqu'une commande ne contient pas toutes les variables attendues.

    Hérite de :class:`ValueError` pour conserver le contrat d'erreur historique
    du prototype (les appelants attrapaient ``ValueError``).
    """
