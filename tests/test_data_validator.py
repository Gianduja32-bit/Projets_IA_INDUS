"""Tests du validateur de données et de ses règles."""

import pandas as pd
import pytest

from express_delivery.config.settings import AppConfig
from express_delivery.data.synthetic_data_source import SyntheticDataSource
from express_delivery.domain.feature_schema import FeatureSchema
from express_delivery.exceptions import DataValidationError
from express_delivery.pipeline.pipeline_factory import PipelineFactory


@pytest.fixture
def validator():
    factory = PipelineFactory(AppConfig(), FeatureSchema.default())
    return factory.create_validator()


@pytest.fixture
def orders():
    return SyntheticDataSource(n_rows=200, random_state=0).load()


def test_jeu_valide_passe(validator, orders):
    assert validator.validate(orders) is True


def test_doublon_identifiant_rejete(validator, orders):
    corrompu = pd.concat([orders, orders.iloc[[0]]], ignore_index=True)
    with pytest.raises(DataValidationError):
        validator.validate(corrompu)


def test_heure_hors_bornes_rejetee(validator, orders):
    corrompu = orders.copy()
    corrompu.loc[0, "hour"] = 99
    with pytest.raises(DataValidationError):
        validator.validate(corrompu)


def test_colonne_obligatoire_manquante_rejetee(validator, orders):
    with pytest.raises(DataValidationError):
        validator.validate(orders.drop(columns=["distance_km"]))
