"""Tests du contrôle qualité avant publication d'un modèle (ADR-0011)."""
from livraison_express_lite.core.learning.quality_gate import check_model_quality

GATE = {"min_roc_auc": 0.70, "max_roc_auc_drop": 0.02}


def test_premier_modele_accepte_au_dessus_du_minimum():
    assert check_model_quality({"roc_auc": 0.80}, None, **GATE) is None


def test_modele_refuse_sous_le_minimum():
    assert "minimum" in check_model_quality({"roc_auc": 0.65}, None, **GATE)


def test_modele_refuse_s_il_regresse_au_dela_de_la_tolerance():
    reason = check_model_quality({"roc_auc": 0.75}, {"roc_auc": 0.80}, **GATE)
    assert "modèle en service" in reason


def test_petite_baisse_toleree():
    assert check_model_quality({"roc_auc": 0.79}, {"roc_auc": 0.80}, **GATE) is None
