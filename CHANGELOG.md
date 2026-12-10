# Changelog

Format [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versionnement [SemVer](https://semver.org/lang/fr/).

## [Unreleased]

### Added
- RGPD et coûts (cours 8) :
  - [ADR 0012](docs/adr/0012-estimation-des-couts.md), estimation des coûts : coût total sur un an de cinq options (sur site, VPS et serveurs dédiés OVHcloud, AWS managé, OVHcloud managé), décision, exigences du contrat d'hébergement ;
  - [ADR 0013](docs/adr/0013-donnees-personnelles.md), données personnelles : classement des données, retrait avant le traitement, moindre privilège et matrice RACI, durées de conservation, procédure en cas de violation ;
  - [docs/fins-de-support.md](docs/fins-de-support.md) : fin de support de chaque composant et processus de mise à jour.
- Un message de la file `livraisons_du_jour` expire 24 h après sa publication s'il n'a pas été lu (`DELIVERY_MESSAGE_TTL_HOURS`).
- Durées de conservation dans Elasticsearch (profil `logs`, service `elasticsearch-setup`) : 30 jours pour les logs techniques, 1 an pour le journal des accès, désormais dans des index mensuels `livraison-logs-acces-*`.
- Contact du délégué à la protection des données (`DPO_EMAIL`) en bas de l'interface du logisticien et dans la documentation de l'API.
- Dependabot suit aussi les images des fichiers compose (Elasticsearch, Logstash et Kibana groupés) et le Dockerfile du simulateur ERP.
- CI : tests aussi sous Python 3.14.

### Changed
- Dépendances proposées par Dependabot et vérifiées par la CI : `actions/checkout` et `actions/setup-python` v7, `pika` ≥ 1.5.1, simulateur ERP (`psycopg` 3.3.9, `pymongo` 4.20.2).
- L'ADR temps réel est renuméroté 0014 (il portait le numéro 0012) : 0012 et 0013 reviennent aux deux ADR demandés au cours 8.
- [docs/rgpd.md](docs/rgpd.md) et [docs/budget.md](docs/budget.md) ne sont plus des brouillons : dossier RGPD (rôles, politique de conservation, analyse d'impact, violation de données) et détail des coûts (prix OVHcloud du cours, AWS, tiers des centres de données, coût total).

## [0.3.1] - 2026-12-10

### Fixed
- `scripts/init-secrets.sh` fonctionne sur une machine qui n'a que Docker (projet récupéré en zip) : sans environnement Python (`.venv`), les clés d'API sont créées avec l'image Docker du projet. Avant, le script s'arrêtait sans message et laissait une clé vide, qu'une relance ne recréait pas ; une clé vide est maintenant recréée.

## [0.3.0] - 2026-12-09

### Added
- Monitoring (cours 7, ADR 0008 à 0011) :
  - métriques Prometheus sur `GET /metrics` (SLI de l'API, modèle en service), node-exporter pour le matériel, règles d'alerte SLO (latence p95 < 0,2 s, disponibilité > 99,9 %) et tableau de bord Grafana provisionné ;
  - traces OpenTelemetry exportées vers Jaeger (API, prédiction, étapes de l'entraînement, MongoDB), en-tête `X-Trace-Id` ;
  - logs JSON corrélés par `trace_id`, centralisés dans Elasticsearch par Logstash et consultés dans Kibana (profil `logs`) ;
  - interface MLflow pour l'historique des entraînements (profil `mlflow`).
- Contrôle qualité avant publication d'un modèle : ROC AUC minimale et non-régression par rapport au modèle en service ; un modèle refusé n'est pas publié (code de sortie 3, tâche Airflow « skipped »).
- Fiche du modèle (`model_card.json`) écrite à côté du modèle.
- Alertes de dérive des prédictions et de modèle périmé.
- Sécurité (cours 2, [ADR 0007](docs/adr/0007-securite-acces-et-secrets.md)) :
  - clés d'API (`X-API-Key`) avec rôles `user` / `admin`, empreintes SHA-256, expiration à 90 jours et rotation à chaud (`create-api-key`) ;
  - route `GET /model` (fiche du modèle, rôle admin) ;
  - reverse proxy nginx avec limitation de débit ;
  - MongoDB authentifiée (comptes `erp_writer` et `app_reader`) ;
  - secrets Docker générés par `scripts/init-secrets.sh` ;
  - alertes et panneaux Grafana sur les refus d'accès et l'expiration des clés ;
  - Dependabot.

- Temps réel (cours 6, [ADR 0012, aujourd'hui 0014](docs/adr/0014-temps-reel-file-des-livraisons.md)), profil `streaming` :
  - le publisher (`publish-orders`) envoie chaque nouvelle commande du jour, avec sa prédiction, dans la file quorum RabbitMQ `livraisons_du_jour` (messages persistants, confirmations, reprise par checkpoint) ;
  - l'interface du logisticien (`logistician`, port 8090) affiche le tableau en direct (SSE), notifie les commandes express et permet de marquer une livraison préparée ;
  - métriques, alertes `temps-reel` et rangée Grafana dédiées ; une trace Jaeger relie publisher, API et logisticien.
- `OrderEntity.order_date` (facultatif, ignoré par le modèle) et lecture incrémentale des commandes (`get_orders_after`, `get_last_order_id`).
- CI ([docs/ci-cd.md](docs/ci-cd.md), schémas du pipeline du code et du modèle) :
  - job `etl` : test du pipeline de données sur de vrais MongoDB et RabbitMQ (ERP → qualité des données → entraînement contrôlé → prédiction) ;
  - job `docker` : tests dans l'image, image de production, validation des fichiers compose.
- Brouillons à compléter après le cours du 10/12 :
  - [docs/rgpd.md](docs/rgpd.md) : inventaire des données, durées de conservation, droits des personnes, article 22, règlement IA, analyse d'impact ;
  - [docs/budget.md](docs/budget.md) : dimensionnement mesuré, scénarios AWS, coût humain, leviers FinOps.

### Changed
- La sortie standard de tous les conteneurs de prod tourne à 10 Mo × 3 (`x-logging`). Le journal des accès nginx, qui contient les adresses IP, était gardé sans limite par Docker.
- La supervision (Prometheus, Grafana, Jaeger, node-exporter) fait partie de la pile de prod par défaut.
- La documentation interactive (`/docs`) n'est plus servie quand `ENVIRONMENT=prod`.
- `mlflow-skinny` est épinglé (3.16.1) pour rester compatible avec le serveur MLflow.
- En prod, l'API n'est plus publiée directement : elle passe par le proxy (`API_PORT`). Elle refuse de démarrer sans `API_KEYS_FILE`.
- Aucun mot de passe en clair dans `docker-compose.prod.yml`. **Migration** : lancez `./scripts/init-secrets.sh`, puis recréez les volumes (`docker compose -f docker-compose.prod.yml down -v`) pour que MongoDB, PostgreSQL et Grafana prennent les nouveaux mots de passe.
- L'application ne crée plus d'index MongoDB : le schéma appartient à l'ERP, et l'application n'a que le droit de lecture.
- Airflow est lié à `127.0.0.1`.
- `scripts/init-secrets.sh` est idempotent : relancé après une mise à jour, il n'ajoute que les secrets manquants.
- L'alerte `ModeleNonCharge` ne porte plus que sur l'API (`job="api"`).
- `pika` est épinglé `<2` : `BlockingConnection`, l'API du cours, est supprimée en pika 2.0.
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

[Unreleased]: https://github.com/Gianduja32-bit/Projets_IA_INDUS/compare/v0.3.1...HEAD
[0.3.1]: https://github.com/Gianduja32-bit/Projets_IA_INDUS/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/Gianduja32-bit/Projets_IA_INDUS/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Gianduja32-bit/Projets_IA_INDUS/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Gianduja32-bit/Projets_IA_INDUS/releases/tag/v0.1.0
