"""Racine de composition : câblage des dépendances concrètes."""

from __future__ import annotations

from express_delivery.config.settings import AppConfig
from express_delivery.data.data_cleaner import DataCleaner
from express_delivery.data.synthetic_data_source import SyntheticDataSource
from express_delivery.data.validation.allowed_values_rule import AllowedValuesRule
from express_delivery.data.validation.data_validator import DataValidator
from express_delivery.data.validation.no_missing_values_rule import NoMissingValuesRule
from express_delivery.data.validation.non_negative_rule import NonNegativeRule
from express_delivery.data.validation.required_columns_rule import RequiredColumnsRule
from express_delivery.data.validation.unique_values_rule import UniqueValuesRule
from express_delivery.data.validation.value_range_rule import ValueRangeRule
from express_delivery.domain.feature_schema import FeatureSchema
from express_delivery.evaluation.model_evaluator import ModelEvaluator
from express_delivery.features.preprocessor_builder import PreprocessorBuilder
from express_delivery.model.logistic_regression_factory import LogisticRegressionFactory
from express_delivery.model.model_pipeline_builder import ModelPipelineBuilder
from express_delivery.persistence.joblib_model_repository import JoblibModelRepository
from express_delivery.pipeline.training_pipeline import TrainingPipeline
from express_delivery.prediction.eligibility_predictor import EligibilityPredictor
from express_delivery.tracking.experiment_tracker import ExperimentTracker
from express_delivery.training.dataset_splitter import DatasetSplitter
from express_delivery.training.model_trainer import ModelTrainer


class PipelineFactory:
    """Assemble les composants concrets du système.

    Seul endroit qui dépend des implémentations : partout ailleurs le code ne
    manipule que des abstractions. Un traceur d'expériences peut être fourni
    (utile pour les tests) ; sinon MLflow est instancié à la demande afin de ne
    pas l'importer inutilement.
    """

    def __init__(
        self,
        config: AppConfig,
        schema: FeatureSchema,
        tracker: ExperimentTracker | None = None,
    ) -> None:
        self._config = config
        self._schema = schema
        self._tracker = tracker

    def create_repository(self) -> JoblibModelRepository:
        return JoblibModelRepository(
            self._config.artifacts_dir,
            model_filename=self._config.model_filename,
            metrics_filename=self._config.metrics_filename,
            features_filename=self._config.features_filename,
        )

    def create_validator(self) -> DataValidator:
        schema = self._schema
        return DataValidator(
            [
                RequiredColumnsRule(schema.required_columns),
                UniqueValuesRule(schema.identifier),
                NoMissingValuesRule([schema.target]),
                ValueRangeRule("hour", 0, 23),
                NonNegativeRule(["distance_km", "weight_kg", "preparation_time_min"]),
                ValueRangeRule("carrier_capacity", 0, 1),
                AllowedValuesRule("stock_available", {0, 1}),
            ]
        )

    def create_training_pipeline(self) -> TrainingPipeline:
        tracker = self._resolve_tracker()
        pipeline_builder = ModelPipelineBuilder(
            PreprocessorBuilder(self._schema),
            LogisticRegressionFactory(random_state=self._config.random_state),
        )
        return TrainingPipeline(
            data_source=SyntheticDataSource(
                self._config.n_rows, self._config.random_state
            ),
            validator=self.create_validator(),
            cleaner=DataCleaner(self._schema),
            splitter=DatasetSplitter(self._config.test_size, self._config.random_state),
            pipeline_builder=pipeline_builder,
            trainer=ModelTrainer(tracker, ModelEvaluator()),
            repository=self.create_repository(),
            schema=self._schema,
            config=self._config,
        )

    def create_predictor(self) -> EligibilityPredictor:
        repository = self.create_repository()
        if not repository.exists():
            raise FileNotFoundError(
                f"Aucun modèle trouvé à {repository.model_path}. "
                "Lancez d'abord l'entraînement : python -m express_delivery train"
            )
        return EligibilityPredictor(
            repository.load(),
            self._schema,
            self._config.model_version,
            self._config.threshold,
        )

    def _resolve_tracker(self) -> ExperimentTracker:
        if self._tracker is not None:
            return self._tracker
        # Import local : n'impose MLflow qu'au moment de l'entraînement.
        from express_delivery.tracking.mlflow_tracker import MlflowExperimentTracker

        return MlflowExperimentTracker(self._config.experiment_name)
