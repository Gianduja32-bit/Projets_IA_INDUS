"""`ModelRepository` de développement : le `.joblib` du notebook, chargé une fois.

Implémentation de l'abstraction `ModelRepository`.

Le notebook (cellule 41) écrit `express_delivery_model.joblib` dans `artifacts/`.
Cet adaptateur charge ce fichier et le garde en mémoire. C'est exactement ce que fait
un service de production au démarrage, et la cellule 43 du notebook (`joblib.load`)
en montre le code.

Ce fichier illustre deux décisions importantes :

- le modèle est chargé **une fois** au démarrage, pas à chaque requête
- l'absence de modèle n'est pas fatale : elle est signalée, et l'API répond 503 sur les
  prédictions tant qu'il n'y a rien à prédire.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import joblib

from ....domain.entities import ModelEntity
from ...model_repository import ModelRepository

logger = logging.getLogger(__name__)


class FileModelRepository(ModelRepository):
    """Enregistre les artifacts du modèle dans le système de fichiers local."""

    def __init__(self, model_path: str):
        self._model_path = Path(model_path)
        self._card_path = self._model_path.parent / "model_card.json"
        self._model: object | None = None
        self._model_card: ModelEntity | None = None

    def save(self, model: object, model_card: ModelEntity) -> None:
        """Enregistre les artifacts du modèle dans le système de fichiers local.

        Les fiches (métriques, features, model card) sont écrites **avant** le modèle : quand
        l'API voit le nouveau `.joblib` et le recharge, sa fiche est déjà à jour.
        """
        directory = self._model_path.parent
        directory.mkdir(parents=True, exist_ok=True)
        metrics = json.dumps(model_card.metrics, indent=2, sort_keys=True)
        _write_atomically(directory / "metrics.json", metrics)
        _write_atomically(directory / "features.json", json.dumps(model_card.features, indent=2))
        card = json.dumps(asdict(model_card), indent=2, default=_json_default)
        _write_atomically(self._card_path, card)
        # Écriture atomique : l'API qui recharge le modèle ne lit jamais un fichier à moitié écrit.
        temp_path = self._model_path.with_suffix(".tmp")
        joblib.dump(model, temp_path)
        temp_path.replace(self._model_path)
        self._model = model
        self._model_card = model_card

    def load(self, version: str = "") -> object | None:
        """Charge le modèle."""
        if not self._model_path.exists():
            return None
        model = joblib.load(self._model_path)
        self._model = model
        logger.info("Modèle chargé depuis %s", self._model_path)
        return model

    def load_card(self) -> ModelEntity | None:
        """Charge la fiche du modèle enregistré (absente pour un modèle antérieur à 0.3.0)."""
        if not self._card_path.exists():
            return None
        data = json.loads(self._card_path.read_text(encoding="utf-8"))
        if data.get("trained_at"):
            data["trained_at"] = datetime.fromisoformat(data["trained_at"])
        self._model_card = ModelEntity(**data)
        return self._model_card


def _json_default(value: object) -> str:
    """Sérialiser les dates de la model card au format ISO 8601."""
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _write_atomically(path: Path, content: str) -> None:
    """Écrire un fichier texte via un fichier temporaire renommé (opération atomique)."""
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(content, encoding="utf-8")
    temp_path.replace(path)
