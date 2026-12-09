# ADR 0011 — Solution de monitoring : performance du Machine Learning

- **Statut** : Accepté
- **Date** : 2026-12-08
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Code concerné** : `core/learning/quality_gate.py`, `core/learning/ml_trainer.py`,
  `core/core.py`, `observability/metrics.py`, `orchestrator/dags/retrain_livraison_express.py`,
  `monitoring/prometheus/alerts.yml`

## Contexte et problème

Une API peut répondre vite et sans erreur tout en prédisant mal. La performance d'un modèle
se dégrade sans bruit :

- **réentraînement raté** : le DAG Airflow (ADR 0005) publiait chaque nouveau modèle sans
  contrôle, même moins bon (« Big Bang » du modèle) ;
- **dérive** : les commandes reçues changent (saison, nouvelles zones), le modèle ne les
  reconnaît plus ;
- **modèle périmé** : le réentraînement ne tourne plus et personne ne le voit.

Difficulté propre au projet : le vrai résultat d'une commande (livrée en express ou non)
n'est connu que plus tard, et le label est dérivé d'une règle métier (ADR 0006). On ne peut
donc pas mesurer l'exactitude en temps réel : on surveille des **indicateurs indirects**.

Piège du cours à éviter : la sur-ingénierie.

## Options envisagées

| Option | ➕ | ➖ |
|---|---|---|
| Rien de plus que MLflow | déjà en place : historique des runs et des métriques | personne n'est alerté ; aucune vue sur la production |
| **MLflow + contrôle qualité + métriques Prometheus** | réutilise MLflow, Prometheus et Grafana (ADR 0008) ; quelques lignes de code | dérive détectée sur la sortie du modèle seulement, pas variable par variable |
| Evidently AI | rapports de dérive détaillés par variable (PSI, tests statistiques) | une brique de plus, jobs de calcul à planifier : surdimensionné pour 12 variables et un consommateur |
| SageMaker Model Monitor | managé | lié à SageMaker, que le projet n'utilise pas |

## Décision

**Trois niveaux, sur les outils déjà en place.**

### 1. À l'entraînement : contrôle qualité avant publication

`check_model_quality()` compare le nouveau modèle à la fiche (`model_card.json`) du modèle en
service. Le nouveau modèle est publié s'il respecte :

- ROC AUC ≥ `MODEL_MIN_ROC_AUC` (0,70 par défaut) ;
- ROC AUC ≥ celle du modèle en service − `MODEL_MAX_ROC_AUC_DROP` (0,02 par défaut). La
  tolérance absorbe le bruit : les deux modèles ne sont pas évalués sur le même jeu de test.

S'il est refusé, rien n'est écrit : l'API garde l'ancien modèle. La CLI sort avec le code 3,
et Airflow marque la tâche `train_model` « skipped » plutôt qu'en échec (`skip_on_exit_code`),
pour ne pas relancer trois fois un entraînement identique. Le run MLflow porte le tag
`quality_gate=accepted|rejected`.

La ROC AUC est retenue parce qu'elle ne dépend pas du seuil de décision, réglable sans
réentraîner.

### 2. Historique des entraînements : MLflow

Chaque run journalise ses paramètres, ses métriques (accuracy, précision, rappel, F1,
ROC AUC, part d'éligibles réelle et prédite) et le modèle. L'interface MLflow (profil
`mlflow`, `127.0.0.1:5500`) compare les runs dans le temps.

### 3. En production : métriques et alertes

L'API expose à Prometheus :

| Métrique | Usage |
|---|---|
| `model_loaded`, `model_info{model_version}` | quel modèle sert, et s'il y en a un |
| `model_evaluation_metric{metric}` | performance mesurée à l'entraînement (ROC AUC...) |
| `model_trained_timestamp_seconds` | âge du modèle |
| `predictions_total{decision}` | part de commandes prédites express |
| `prediction_probability` (histogramme) | distribution des probabilités |

Alertes (`alerts.yml`) :

- `ModeleNonCharge` : l'API répond 503 ;
- `ModeleQualiteInsuffisante` : ROC AUC du modèle en service < 0,7 ;
- `ModelePerime` : modèle entraîné il y a plus de 7 jours ;
- `DeriveDesPredictions` : la part d'express prédite sur une heure s'écarte de plus de
  15 points de celle mesurée à l'entraînement (`predicted_positive_rate`) pendant 30 minutes.
  C'est un indicateur de dérive qui ne demande pas le vrai résultat des commandes.

## Conséquences

**Positives**

- Un modèle moins bon ne remplace plus jamais le modèle en service : la stratégie de l'ADR
  0005 est complétée.
- Dérive et modèle périmé déclenchent une alerte au lieu d'être découverts par les
  utilisateurs.
- Aucun nouvel outil à opérer en dehors de l'interface MLflow, facultative.

**Négatives / coûts**

- La dérive est vue sur la sortie du modèle, pas sur chaque variable : une dérive qui
  laisse la part d'express stable passe inaperçue.
- Pas de mesure de l'exactitude réelle en production tant que le résultat des livraisons
  n'est pas collecté.
- Le seuil de dérive (15 points) est arbitraire et devra être ajusté sur données réelles.

**Suivi**

- Collecter le résultat réel des livraisons pour mesurer l'exactitude en production.
- Si la dérive devient un problème, ajouter un calcul de PSI par variable dans le DAG
  (ou Evidently).
