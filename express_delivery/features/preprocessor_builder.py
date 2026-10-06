"""Construction du préprocesseur scikit-learn (patron Builder)."""

from __future__ import annotations

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from express_delivery.domain.feature_schema import FeatureSchema


class PreprocessorBuilder:
    """Assemble le prétraitement des variables à partir du schéma.

    - Numériques : imputation par la médiane puis standardisation.
    - Catégorielles : imputation par le mode puis encodage one-hot
      (``handle_unknown='ignore'`` pour tolérer des modalités inédites en prod).
    """

    def __init__(self, schema: FeatureSchema) -> None:
        self._schema = schema

    def build(self) -> ColumnTransformer:
        numeric_transformer = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
            ]
        )
        categorical_transformer = Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="most_frequent")),
                ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
            ]
        )
        return ColumnTransformer(
            transformers=[
                ("numeric", numeric_transformer, list(self._schema.numeric_features)),
                ("categorical", categorical_transformer, list(self._schema.categorical_features)),
            ]
        )
