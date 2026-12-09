"""Entraînement et évaluation du modèle, suivis dans MLflow (ADR-0002, ADR-0011)."""

import logging
import time
from collections.abc import Sequence

import mlflow
import mlflow.sklearn
from opentelemetry import trace
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import Pipeline

from ...config import Settings
from ...domain.entities import OrderEntity
from .ml_pipeline import MLPipeline
from .order_feature import FEATURE_COLUMNS
from .train_test_splitter import TrainTestSplitter

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class MLTrainer:
    """Entraîne la pipeline scikit-learn et journalise le run dans MLflow.

    Chaque entraînement est un run de l'expérience `livraison-express` : paramètres,
    métriques sur le jeu de test et modèle sérialisé. MLflow garde l'historique des runs :
    c'est le suivi de la performance du modèle dans le temps (ADR-0011).
    """

    def __init__(self, model_pipeline: Pipeline | None = None) -> None:
        mlflow.set_experiment("livraison-express")
        self.model_pipeline = model_pipeline or MLPipeline().get_model_pipeline()
        logger.debug("MLTrainer initialisé (expérience=livraison-express)")

    def train(
        self,
        orders: Sequence[OrderEntity],
        labels: Sequence[int],
        data_splitter: TrainTestSplitter | None = None,
    ) -> tuple[str, dict[str, float], object, object]:
        """Entraîner puis évaluer sur un jeu de test (20 %).

        Retourne `(run_id, métriques, prédictions, probabilités)` du jeu de test. En plus des
        métriques de classement, deux taux servent de référence au monitoring : la part
        d'éligibles réelle (`positive_rate`) et prédite (`predicted_positive_rate`). En
        production, une part de « oui » très différente signale une dérive.
        """
        started_at = time.perf_counter()
        splitter = data_splitter or TrainTestSplitter()
        logger.info("Début du fit du modèle (commandes=%d)", len(orders))
        X_train, X_test, y_train, y_test = splitter.split(orders, labels)

        with mlflow.start_run(run_name="logistic-regression-baseline") as run:
            logger.info("Run MLflow démarré (run_id=%s)", run.info.run_id)
            with tracer.start_as_current_span("fit") as span:
                span.set_attribute("training.rows", len(X_train))
                self.model_pipeline.fit(X_train, y_train)
            logger.info("Pipeline entraîné")

            with tracer.start_as_current_span("evaluate"):
                y_pred = self.model_pipeline.predict(X_test)
                y_proba = self.model_pipeline.predict_proba(X_test)[:, 1]
                metrics = {
                    "accuracy": float(accuracy_score(y_test, y_pred)),
                    "precision": float(precision_score(y_test, y_pred, zero_division=0)),
                    "recall": float(recall_score(y_test, y_pred, zero_division=0)),
                    "f1_score": float(f1_score(y_test, y_pred, zero_division=0)),
                    "roc_auc": float(roc_auc_score(y_test, y_proba)),
                    "positive_rate": float(sum(y_test) / len(y_test)),
                    "predicted_positive_rate": float(y_pred.mean()),
                }

            mlflow.log_param("model_type", "LogisticRegression")
            mlflow.log_param("random_state", Settings().random_seed)
            mlflow.log_param("feature_count", len(FEATURE_COLUMNS))
            mlflow.log_param("training_rows", len(X_train))
            mlflow.log_metrics(metrics)

            logger.info(
                "Métriques calculées: %s",
                ", ".join(f"{name}={value:.4f}" for name, value in metrics.items()),
            )

            with tracer.start_as_current_span("mlflow.log_model"):
                mlflow.sklearn.log_model(
                    self.model_pipeline,
                    name="model",
                    serialization_format="cloudpickle",
                )
            logger.info("Modèle enregistré dans MLflow (name=model)")

            run_id = run.info.run_id

            logger.info(
                "Entraînement ML terminé (run_id=%s, durée=%.2f s)",
                run_id,
                time.perf_counter() - started_at,
            )
            return run_id, metrics, y_pred, y_proba

    @staticmethod
    def tag_run(run_id: str, key: str, value: str) -> None:
        """Étiqueter un run MLflow terminé (ex. résultat du contrôle qualité)."""
        mlflow.MlflowClient().set_tag(run_id, key, value)
