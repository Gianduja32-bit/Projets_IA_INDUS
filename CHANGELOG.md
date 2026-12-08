# Changelog

Format [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versionnement [SemVer](https://semver.org/lang/fr/).

## [Unreleased]

### Added
- Monitoring (cours 7, ADR 0008 à 0011) :
  - métriques Prometheus sur `GET /metrics` (SLI de l'API, modèle en service), node-exporter pour le matériel, règles d'alerte SLO (latence p95 < 0,2 s, disponibilité > 99,9 %) et tableau de bord Grafana provisionné ;
  - traces OpenTelemetry exportées vers Jaeger (API, prédiction, étapes de l'entraînement, MongoDB), en-tête `X-Trace-Id` ;
  - logs JSON corrélés par `trace_id`, centralisés dans Elasticsearch par Logstash et consultés dans Kibana (profil `logs`) ;
  - interface MLflow pour l'historique des entraînements (profil `mlflow`).
- Contrôle qualité avant publication d'un modèle : ROC AUC minimale et non-régression par rapport au modèle en service ; un modèle refusé n'est pas publié (code de sortie 3, tâche Airflow « skipped »).
- Fiche du modèle (`model_card.json`) écrite à côté du modèle.
- Alertes de dérive des prédictions et de modèle périmé.

### Changed
- La supervision (Prometheus, Grafana, Jaeger, node-exporter) fait partie de la pile de prod par défaut.
- La documentation interactive (`/docs`) n'est plus servie quand `ENVIRONMENT=prod`.
- `mlflow-skinny` est épinglé (3.16.1) pour rester compatible avec le serveur MLflow.
- La version du paquet est lue depuis `pyproject.toml` (`__version__`).

## [0.2.0] - 2026-11-17

### Added
- `MongoOrderRepository` : lecture des commandes depuis la base analytique MongoDB, choisie dans l'[ADR 0006](docs/adr/0006-source-des-donnees-mongodb.md), avec une factory pilotée par `ORDER_REPOSITORY_URL`.
- Règle métier `eligibility_rule` qui produit le label `express_eligible` des commandes de l'ERP.
- Simulateur ERP du cours (`erp_simulator/`) et script de remplissage de MongoDB pour les tests.
- `docker-compose.test.yml` (environnement éphémère) et `docker-compose.prod.yml` (données persistantes, profils `train`, `orchestrator`, `erp`).
- Orchestrateur Airflow (`orchestrator/`) : DAG de réentraînement quand assez de nouvelles commandes sont arrivées.
- Commande CLI `count`.
- Rechargement automatique du modèle par l'API quand il est réentraîné.
- ADR 0003 (plateforme de déploiement et sécurisation), 0004 (cloud, on-premise ou local) et 0005 (stratégie de déploiement).

### Changed
- L'entraînement n'est plus fait à la construction de l'image Docker : c'est un job d'exécution (service `trainer` ou Airflow).
- Écriture atomique du fichier modèle.
- `OrderRepository` expose `get_training_data()`.
- Le healthcheck Docker utilise `/health` (liveness) et non `/health/ready`.
- L'ADR sur MongoDB est renuméroté 0006 ; les ADR 0001 et 0002 pointent vers le code actuel.

## [0.1.0] - 2026-10-26

### Added
- Package `livraison_express_lite` : entraînement, prédiction, CLI (`train`, `predict`, `serve`) et API FastAPI (`/health`, `/health/ready`, `/predict`).
- Configuration par environnement (`pydantic-settings`, `.env.example`).
- Tests `pytest`, lint `ruff`.
- Dockerfile multi-stage non-root, `docker-compose.yml`.
- GitHub Actions : CI (lint + tests) et publication de l'image sur GHCR à chaque release.
- Fichiers de collaboration : README, CONTRIBUTING, LICENSE (MIT), SECURITY, CODE_OF_CONDUCT.

### Changed
- Remplacement du package `express_delivery` par la correction du cours (`livraison_express_lite`).

[Unreleased]: https://github.com/Gianduja32-bit/Projets_IA_INDUS/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/Gianduja32-bit/Projets_IA_INDUS/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Gianduja32-bit/Projets_IA_INDUS/releases/tag/v0.1.0
