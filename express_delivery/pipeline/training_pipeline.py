"""Façade orchestrant l'entraînement de bout en bout."""

from __future__ import annotations

from express_delivery.config.settings import AppConfig
from express_delivery.data.data_cleaner import DataCleaner
from express_delivery.data.data_source import DataSource
from express_delivery.data.validation.data_validator import DataValidator
from express_delivery.domain.feature_schema import FeatureSchema
from express_delivery.model.model_pipeline_builder import ModelPipelineBuilder
from express_delivery.persistence.model_repository import ModelRepository
from express_delivery.training.dataset_splitter import DatasetSplitter
from express_delivery.training.model_trainer import ModelTrainer
from express_delivery.training.training_result import TrainingResult


class TrainingPipeline:
    """Coordonne les étapes de l'entraînement (patron Facade).

    Chargement -> validation -> nettoyage -> séparation -> construction du modèle
    -> entraînement/journalisation -> persistance. Tous les collaborateurs sont
    injectés : la façade orchestre sans connaître leurs implémentations.
    """

    def __init__(
        self,
        data_source: DataSource,
        validator: DataValidator,
        cleaner: DataCleaner,
        splitter: DatasetSplitter,
        pipeline_builder: ModelPipelineBuilder,
        trainer: ModelTrainer,
        repository: ModelRepository,
        schema: FeatureSchema,
        config: AppConfig,
    ) -> None:
        self._data_source = data_source
        self._validator = validator
        self._cleaner = cleaner
        self._splitter = splitter
        self._pipeline_builder = pipeline_builder
        self._trainer = trainer
        self._repository = repository
        self._schema = schema
        self._config = config

    def run(self) -> TrainingResult:
        raw = self._data_source.load()
        self._validator.validate(raw)
        clean = self._cleaner.clean(raw)

        x = clean[self._schema.all_features]
        y = clean[self._schema.target]
        split = self._splitter.split(x, y)

        pipeline = self._pipeline_builder.build()
        params = {
            "model_type": self._pipeline_builder.estimator_name,
            "random_state": self._config.random_state,
            "feature_count": len(self._schema.all_features),
        }
        model, report = self._trainer.train(
            pipeline, split, self._config.run_name, params
        )

        self._repository.save(
            model,
            metrics=report.as_dict(),
            schema=self._schema,
            model_version=self._config.model_version,
        )
        return TrainingResult(
            model_path=self._repository.model_path,
            evaluation=report,
            run_id=self._trainer.last_run_id,
        )
