"""Tests du nettoyage des données."""

import pandas as pd

from express_delivery.data.data_cleaner import DataCleaner
from express_delivery.data.synthetic_data_source import SyntheticDataSource
from express_delivery.domain.feature_schema import FeatureSchema


def test_supprime_les_doublons_d_identifiant():
    schema = FeatureSchema.default()
    orders = SyntheticDataSource(n_rows=100, random_state=0).load()
    avec_doublon = pd.concat([orders, orders.iloc[[0]]], ignore_index=True)

    cleaned = DataCleaner(schema).clean(avec_doublon)

    assert not cleaned["order_id"].duplicated().any()
    assert len(cleaned) == 100


def test_filtre_les_valeurs_hors_bornes():
    schema = FeatureSchema.default()
    orders = SyntheticDataSource(n_rows=100, random_state=1).load()
    orders.loc[0, "carrier_capacity"] = 5.0  # hors [0, 1]
    orders.loc[1, "distance_km"] = -3.0  # négatif

    cleaned = DataCleaner(schema).clean(orders)

    assert cleaned["carrier_capacity"].between(0, 1).all()
    assert (cleaned["distance_km"] >= 0).all()
    assert len(cleaned) == 98
