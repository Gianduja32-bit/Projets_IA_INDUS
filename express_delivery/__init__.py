"""Application d'éligibilité à la livraison express.

Version industrialisée du notebook de prototypage : le pipeline de bout en bout
(génération/chargement des données -> validation -> nettoyage -> entraînement ->
évaluation -> persistance -> prédiction) est découpé en composants respectant les
principes SOLID (une responsabilité par classe, dépendances injectées via des
abstractions).
"""

__version__ = "1.0.0"
