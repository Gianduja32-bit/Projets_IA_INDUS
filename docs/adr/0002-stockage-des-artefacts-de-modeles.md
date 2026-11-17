# ADR 0002 — Stockage des artefacts de modèles

- **Statut** : Accepté
- **Date** : 2026-10-06
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Code concerné** : `src/livraison_express_lite/infrastructure/`, `src/livraison_express_lite/core/learning/ml_trainer.py` (voir la note de mise à jour)

## Contexte et problème

L'entraînement produit des **artefacts** :

- le **modèle sérialisé** (`express_delivery_model.joblib`) ;
- ses **métadonnées** (`metrics.json`, `features.json`) ;
- les **runs MLflow** (paramètres, métriques, modèle journalisé).

Aujourd'hui, `JoblibModelRepository` écrit ces fichiers dans `artifacts/` (disque
local) et `MlflowExperimentTracker` journalise les runs dans `mlruns/` (local).
Pour industrialiser la sauvegarde du modèle (séance 3), l'usage de MLflow
(séance 4) et le déploiement (séance 2), il faut un stockage **durable, versionné
et partagé**, permettant au service de prédiction de charger la **bonne** version
du modèle.

### Exigences

- **Versioning** : plusieurs versions coexistent (cf. `MODEL_VERSION`).
- **Traçabilité** : relier un modèle à son run, ses métriques et ses données.
- **Accessibilité** : lisible par dev/test/prod et par la chaîne CI/CD.
- **Promotion** : faire avancer une version entre étapes (Staging → Production).
- **Reproductibilité** : recharger un modèle à l'identique.

## Options envisagées

### Option A — Disque local (`artifacts/` via joblib) — état actuel

- ➕ Trivial, aucune dépendance.
- ➖ Non partagé, non versionné, perdu avec la machine ou le conteneur. Inadapté à la prod.

### Option B — Stockage objet « brut » (S3 / GCS) + convention de nommage

- ➕ Durable, partagé, peu coûteux ; versioning d'objets possible.
- ➖ Pas de registre : il faut recoder la gestion des versions, des étapes et la traçabilité.

### Option C — MLflow Tracking + Model Registry

- ➕ Registre de modèles : versions, étapes (Staging/Production), alias.
- ➕ Traçabilité native run ↔ métriques ↔ artefact ; **déjà intégré** dans le code.
- ➕ Backend store (métadonnées) et artifact store (objets) séparables et scalables.
- ➖ Nécessite d'opérer un serveur MLflow, une BDD et un stockage objet.

### Option D — Registre managé du cloud (SageMaker / Vertex AI Model Registry)

- ➕ Entièrement managé, intégré au déploiement du fournisseur.
- ➖ Verrouillage fournisseur ; dépasse le périmètre pédagogique.

## Décision

Adopter **MLflow Tracking + Model Registry** (Option C) :

- **Backend store** (métadonnées) : SQLite en local (`mlflow.db`), **PostgreSQL** en prod.
- **Artifact store** (objets) : système de fichiers en local, **stockage objet
  S3 / GCS** en prod (**MinIO** en local si besoin).
- Le modèle est enregistré dans le **Model Registry** sous le nom
  `eligibilite-livraison-express`, versionné, avec promotion par étape ; le
  service d'inférence charge une étape précise (ex. `Production`).
- On **conserve** `JoblibModelRepository` et le contrat `artifacts/` comme format
  d'export/portabilité et pour les tests. Le port `ModelRepository` permettra
  d'ajouter un `MlflowModelRepository` chargeant depuis le registre, **sans
  changer** le reste du code.

> Note technique : la journalisation force `serialization_format="cloudpickle"`
> (MLflow 3.x sérialise par défaut via *skops*, qui rejette `numpy.dtype`).

## Conséquences

**Positives**

- Versioning, étapes et traçabilité « gratuits » ; cohérent avec l'intégration MLflow existante.
- Chargement d'une version/étape précise de façon reproductible par le service de prédiction.
- Transition dev → prod sans changement de code métier : seuls les URI des stores changent.

**Négatives / coûts**

- Infrastructure à opérer (serveur MLflow, PostgreSQL, stockage objet).
- Dépendance au format de sérialisation : recharger un modèle impose de **geler
  les versions des bibliothèques** (reproductibilité).

**Suivi**

- Déployer un serveur MLflow + ses stores ; définir la politique de promotion.
- Implémenter `MlflowModelRepository` (port `ModelRepository`).
- Lié à l'ADR 0001 (stockage des commandes).

## Note de mise à jour (2026-11-17)

Le package `express_delivery` a été remplacé par `livraison_express_lite` (correction du
cours). La décision ne change pas ; seuls les noms du code ont changé :

| Nom dans cet ADR | Équivalent actuel |
|---|---|
| `JoblibModelRepository` | `FileModelRepository` (`infrastructure/implementation/dev/in_memory_model_repository.py`) |
| `MlflowExperimentTracker` | appels MLflow directs dans `MLTrainer` (`core/learning/ml_trainer.py`) |
| dossier `artifacts/` | chemin `MODEL_PATH` ; volume `/data/model` dans Docker |
| `MlflowModelRepository` | non implémenté (suivi toujours ouvert) |

