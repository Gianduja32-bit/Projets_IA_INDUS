"""Tests du schéma de variables."""

from express_delivery.domain.feature_schema import FeatureSchema


def test_all_features_concatene_numeriques_puis_categorielles():
    schema = FeatureSchema.default()
    assert schema.all_features == [
        *schema.numeric_features,
        *schema.categorical_features,
    ]


def test_numeriques_et_categorielles_sont_disjointes():
    schema = FeatureSchema.default()
    assert set(schema.numeric_features).isdisjoint(schema.categorical_features)


def test_required_columns_inclut_identifiant_date_et_cible():
    schema = FeatureSchema.default()
    required = schema.required_columns
    assert {"order_id", "order_date", "express_eligible"} <= required
    assert set(schema.all_features) <= required
