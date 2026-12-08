"""eligibilite-livraison-express : prédiction d'éligibilité à la livraison express."""

from importlib.metadata import PackageNotFoundError, version

try:
    # Une seule source de vérité pour la version : pyproject.toml.
    __version__ = version("livraison-express-lite")
except PackageNotFoundError:  # code lancé sans `pip install -e .`
    __version__ = "0.0.0"
