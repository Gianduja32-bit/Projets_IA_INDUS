"""Contrôle qualité d'un modèle avant sa mise en service (ADR-0005, ADR-0011).

Sans contrôle, chaque réentraînement remplacerait le modèle en service quoi qu'il arrive :
un « Big Bang » du modèle. Un nouveau modèle n'est donc publié que s'il est :

1. assez bon dans l'absolu : ROC AUC ≥ `MODEL_MIN_ROC_AUC` ;
2. pas moins bon que le modèle en service : baisse de ROC AUC ≤ `MODEL_MAX_ROC_AUC_DROP`.

La ROC AUC est retenue parce qu'elle ne dépend pas du seuil de décision (réglable sans
réentraîner) : elle mesure la capacité du modèle à classer les commandes éligibles devant les
autres. La tolérance absorbe le bruit : les deux modèles ne sont pas évalués sur le même jeu
de test, puisque de nouvelles commandes sont arrivées entre-temps.
"""

from __future__ import annotations

from collections.abc import Mapping


def check_model_quality(
    new_metrics: Mapping[str, float],
    current_metrics: Mapping[str, float] | None,
    min_roc_auc: float,
    max_roc_auc_drop: float,
) -> str | None:
    """Renvoyer la raison du refus du nouveau modèle, ou `None` s'il peut être publié.

    `current_metrics` vaut `None` pour le tout premier modèle : seul le minimum s'applique.
    """
    new_auc = new_metrics["roc_auc"]
    if new_auc < min_roc_auc:
        return f"ROC AUC {new_auc:.3f} inférieure au minimum {min_roc_auc:.3f}"

    current_auc = (current_metrics or {}).get("roc_auc")
    if current_auc is not None and new_auc < current_auc - max_roc_auc_drop:
        return (
            f"ROC AUC {new_auc:.3f} inférieure à celle du modèle en service "
            f"({current_auc:.3f}, tolérance {max_roc_auc_drop:.3f})"
        )
    return None
