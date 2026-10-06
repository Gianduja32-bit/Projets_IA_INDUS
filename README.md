# Projets_IA_INDUS

TP d'industrialisation de l'IA (MLOps) : prédire l'éligibilité d'une commande à la
livraison express (`express_eligible`, classification binaire).

Le dépôt propose deux vues du même problème :

- **`express_delivery/`** — l'**application industrialisée** : le notebook refactoré en
  package en couches, respectant les principes SOLID (une classe par fichier) et
  plusieurs patrons de conception (Strategy, Builder, Factory, Repository, Adapter,
  Facade, Null Object).
- **`project_test_v1_final_final2.ipynb`** — le **notebook prototype** d'origine,
  conservé comme référence du travail de modélisation.

## Installation

Python 3.11+ (développé sous 3.14).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Utilisation

```bash
python -m express_delivery train     # génère les données, entraîne, évalue et sauvegarde le modèle
python -m express_delivery predict   # recharge le modèle et prédit sur une commande d'exemple
pytest                               # lance la suite de tests
mlflow ui                            # visualise les expériences (expérience « livraison-express »)
```

L'entraînement écrit le contrat d'artefacts dans `artifacts/` :
`express_delivery_model.joblib`, `metrics.json`, `features.json`.

## Architecture

| Couche | Rôle principal |
|--------|----------------|
| `domain/` | Objets valeur : `FeatureSchema` (contrat des colonnes), `PredictionResult` |
| `config/` | `AppConfig` : paramètres centralisés et immuables |
| `data/` | Sources (`DataSource` → `SyntheticDataSource`), nettoyage, règles de validation |
| `features/`, `model/` | Préprocesseur, fabrique d'estimateur, assemblage du pipeline |
| `training/`, `evaluation/` | Séparation, entraînement, métriques |
| `tracking/` | Suivi d'expériences (port MLflow + traceur nul pour les tests) |
| `persistence/` | Sauvegarde/chargement du modèle (`ModelRepository`) |
| `prediction/` | `EligibilityPredictor` : cœur d'une future API (unitaire + batch) |
| `pipeline/` | `TrainingPipeline` (façade) et `PipelineFactory` (racine de composition) |

Points d'extension : nouvelle source de données → implémenter `DataSource` ; nouveau
modèle → implémenter `EstimatorFactory` ; nouveau contrôle qualité → ajouter une
`ValidationRule`.
