"""Racine de composition : le seul endroit qui connaît les classes concrètes.

Ce module assemble les couches :

```text
abstractions/OrderStore            ← implémenté par → infrastructure/…
abstractions/ModelRepository       ← implémenté par → infrastructure/…
      ↓                                        ↓
application/PredictEligibility  ← reçoit des abstractions, pas des classes
      ↓
api/routers/predictions      ← reçoit les cas d'usage via Depends
```

Conséquence : `api/` n'importent **jamais** la couche des implémentations.
Changer de base de données, c'est modifier ce fichier, et un seul test.
Principe SOLID.
"""
import logging
from datetime import datetime, timezone
from pathlib import Path

from opentelemetry import trace

from ..config import Settings
from ..domain.entities import ModelEntity
from ..domain.exceptions import ModelRejectedError
from ..infrastructure.implementation.dev.in_memory_model_repository import FileModelRepository
from ..infrastructure.model_repository import ModelRepository
from ..infrastructure.order_repository import OrderRepository
from ..infrastructure.order_repository_factory import build_order_repository
from ..observability.structured_logging import configure_logging
from .learning.ml_pipeline import MLPipeline
from .learning.ml_predict import MLPredict
from .learning.ml_trainer import MLTrainer
from .learning.order_feature import FEATURE_COLUMNS
from .learning.quality_gate import check_model_quality

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class Core:
    """Assemblage des objets de l'application.

    Une dataclass simple : l'ensemble d'objets devient explicite, lisible en un
    écran, et les tests peuvent en construire un différent de la production.
    """

    _instance = None
    _settings: Settings

    order_repository: OrderRepository
    model_repository: ModelRepository
    model_trainer: MLTrainer
    model_pipeline: MLPipeline
    predict_service: MLPredict
    model_card: ModelEntity | None

    # Singleton
    def __new__(cls, load_model: bool = False) -> "Core":
        if cls._instance is None:
            cls._instance = super(Core, cls).__new__(cls)
            cls._settings = Settings()
        return cls._instance

    # Constructeur
    def __init__(self, load_model: bool = False):
        """Initialise la classe.

        Ici, on devrait implémenter un Design Pattern **Factory** pour choisir les implémentations.
        Pour faciliter la lecture, l'implémentation est développée en dure.
        """
        if getattr(self, "_initialized", False) and self._load_model == load_model:
            return

        configure_logging(self._settings)
        logger.info("Initialisation du contexte d'exécution")

        self.model_repository = FileModelRepository(self._settings.model_path)
        if load_model:
            # Le service de prédiction n'a pas besoin des commandes : pas de connexion à la base.
            self.order_repository = None
            self.model_pipeline = self.model_repository.load(self._settings.model_version)
            if self.model_pipeline is None:
                logger.warning("Aucun modèle disponible pour la prédiction")
            self.model_card = (
                self.model_repository.load_card() if self.model_pipeline is not None else None
            )
            self.model_trainer = None
            self.predict_service = (
                MLPredict(self.model_pipeline) if self.model_pipeline is not None else None
            )
            self._model_mtime = self._read_model_mtime()
        else:
            self.order_repository = build_order_repository(self._settings)
            self.model_pipeline = MLPipeline().get_model_pipeline()
            self.model_trainer = MLTrainer(self.model_pipeline)
            self.predict_service = MLPredict(self.model_pipeline)
            self.model_card = None
        self._load_model = load_model
        self._initialized = True
        logger.info(
            "Contexte initialisé (load_model=%s, model_path=%s, random_seed=%s)",
            load_model,
            self._settings.model_path,
            self._settings.random_seed,
        )

    def _read_model_mtime(self) -> float | None:
        path = Path(self._settings.model_path)
        return path.stat().st_mtime if path.exists() else None

    def reload_model_if_updated(self) -> None:
        """Recharge le modèle si son fichier a changé (réentraînement par l'orchestrateur).

        Le service de prédiction ne réentraîne jamais : il suit l'artefact produit ailleurs.
        """
        mtime = self._read_model_mtime()
        if mtime is None or mtime == self._model_mtime or self.model_trainer is not None:
            return
        pipeline = self.model_repository.load(self._settings.model_version)
        if pipeline is not None:
            self.model_pipeline = pipeline
            self.model_card = self.model_repository.load_card()
            self.predict_service = MLPredict(pipeline)
            self._model_mtime = mtime
            logger.info("Nouveau modèle chargé (mtime=%s)", mtime)

    def get_settings(self) -> Settings:
        return self._settings

    def get_order_repository(self) -> OrderRepository | None:
        return self.order_repository

    def get_model_repository(self) -> ModelRepository:
        return self.model_repository

    def get_model_trainer(self) -> MLTrainer | None:
        return self.model_trainer

    def get_model_pipeline(self) -> MLPipeline:
        return self.model_pipeline

    def get_predict_service(self) -> MLPredict | None:
        return self.predict_service

    def get_model_card(self) -> ModelEntity | None:
        """Fiche du modèle en service (version, métriques, date d'entraînement)."""
        return self.model_card

    def train_model(self) -> None:
        """Entraîner, contrôler la qualité puis publier le modèle (job `train`).

        Le modèle n'est écrit dans le `ModelRepository` (donc mis en service : l'API le
        recharge) que s'il passe le contrôle qualité ; sinon `ModelRejectedError` est levée
        et le modèle en service reste en place (ADR-0011).
        """
        with tracer.start_as_current_span("train_model") as span:
            with tracer.start_as_current_span("load_training_data"):
                logger.info("Récupération des données d'entraînement")
                orders, labels = self.order_repository.get_training_data()
            logger.info("Données prêtes (commandes=%d, labels=%d)", len(orders), len(labels))
            span.set_attribute("training.orders", len(orders))
            run_id, metrics, y_pred, y_proba = self.model_trainer.train(orders, labels)

            with tracer.start_as_current_span("quality_gate") as gate_span:
                current_card = self.model_repository.load_card()
                failure = check_model_quality(
                    metrics,
                    current_card.metrics if current_card else None,
                    min_roc_auc=self._settings.model_min_roc_auc,
                    max_roc_auc_drop=self._settings.model_max_roc_auc_drop,
                )
                gate_span.set_attribute("quality_gate.accepted", failure is None)
            self.model_trainer.tag_run(run_id, "quality_gate", "rejected" if failure else "accepted")
            if failure:
                logger.warning("Modèle refusé par le contrôle qualité : %s (run_id=%s)", failure, run_id)
                raise ModelRejectedError(failure)

            model_card = ModelEntity(
                project="livraison-express-lite",
                model_version=self._settings.model_version,
                model_type="LogisticRegression",
                task="classification binaire",
                target="express_eligible",
                threshold=self._settings.model_threshold,
                features=list(FEATURE_COLUMNS),
                metrics=metrics,
                trained_at=datetime.now(timezone.utc),
                limitations=[
                    "Label express_eligible dérivé d'une règle métier, pas observé (ADR-0006).",
                ],
            )
            with tracer.start_as_current_span("save_model"):
                self.model_repository.save(self.model_pipeline, model_card)
            logger.info(
                "Modèle publié au format joblib (path=%s, run_id=%s, roc_auc=%.3f)",
                self._settings.model_path,
                run_id,
                metrics["roc_auc"],
            )
        return run_id, metrics, y_pred, y_proba
