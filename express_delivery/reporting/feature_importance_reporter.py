"""Extraction de l'importance des variables d'un modèle linéaire."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline


class FeatureImportanceReporter:
    """Produit un tableau d'importance à partir des coefficients du modèle.

    Pour une régression logistique, le coefficient associé à chaque variable
    (après prétraitement) indique le sens et l'intensité de son influence.
    """

    def report(self, model: Pipeline) -> pd.DataFrame:
        preprocessor = model.named_steps["preprocessor"]
        classifier = model.named_steps["classifier"]

        feature_names = preprocessor.get_feature_names_out()
        coefficients = classifier.coef_[0]

        return (
            pd.DataFrame(
                {
                    "feature": feature_names,
                    "coefficient": coefficients,
                    "absolute_coefficient": np.abs(coefficients),
                }
            )
            .sort_values("absolute_coefficient", ascending=False)
            .reset_index(drop=True)
        )
