# livraison-express-lite

Prédit si une commande est **éligible à la livraison express** (classification binaire, régression logistique) et expose le modèle via une API FastAPI. Projet du cours *Industrialisation de l'IA dans le cloud* (YNOV Toulouse, M2 Data & IA).

## Fonctionnement en bref

```text
commande JSON ──> OrderEntity ──> pipeline scikit-learn ──> probabilité ──> seuil ──> oui / non
```

L'entraînement (`train`) est un job ; l'API (`serve`) charge un modèle déjà entraîné. Détails : [ARCHITECTURE-livraison-express-lite.md](ARCHITECTURE-livraison-express-lite.md). Décisions d'architecture (plateforme, cloud, stratégie de déploiement, base de données) : [docs/adr/](docs/adr/README.md).

## Démarrage rapide

### Avec Docker (recommandé)

Les commandes viennent de **MongoDB**, la base analytique alimentée par l'ERP ([ADR 0006](docs/adr/0006-source-des-donnees-mongodb.md)).

**Environnement de test** : tout est éphémère. MongoDB est en mémoire, remplie avec 2000 commandes ERP, puis le modèle est entraîné sur ces données et l'API démarre.

```bash
docker compose -f docker-compose.test.yml up --build -d
curl localhost:8001/health/ready
curl -X POST localhost:8001/predict -H "Content-Type: application/json" -d @order.json
docker compose -f docker-compose.test.yml down -v
```

**Environnement de prod** : MongoDB persistante, API toujours démarrée, réentraînement orchestré par Airflow.

```bash
docker compose -f docker-compose.prod.yml up -d --build                 # MongoDB + API (503 tant qu'il n'y a pas de modèle)
docker compose -f docker-compose.prod.yml --profile orchestrator up -d  # + Airflow : http://localhost:8080
docker compose -f docker-compose.prod.yml --profile erp up -d           # + ERP simulé qui alimente MongoDB (démo)
docker compose -f docker-compose.prod.yml --profile train up trainer    # entraînement manuel, sans Airflow
```

Le mot de passe d'Airflow (utilisateur `admin`) est affiché dans les logs : `docker compose -f docker-compose.prod.yml logs orchestrator | grep -i password`.
Les ports sont modifiables : `API_PORT`, `AIRFLOW_PORT`.

**Réentraînement** : le DAG `retrain_livraison_express` ([orchestrator/dags/](orchestrator/dags/retrain_livraison_express.py)) compte les commandes toutes les heures (`RETRAIN_SCHEDULE`) et réentraîne dès que `MIN_NEW_ORDERS` nouvelles commandes sont arrivées. L'API recharge le nouveau modèle toute seule, sans redémarrage.

### En local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m livraison_express_lite train          # sur le jeu synthétique en mémoire (ORDER_REPOSITORY_URL=memory://)
python -m livraison_express_lite predict --file order.json
python -m livraison_express_lite serve          # http://127.0.0.1:8000/docs
```

Pour s'entraîner sur MongoDB en local : `ORDER_REPOSITORY_URL=mongodb://localhost:27017 python -m livraison_express_lite train`.

## API

| Endpoint | Rôle | Erreur |
|---|---|---|
| `GET /health` | le processus répond | — |
| `GET /health/ready` | le modèle est chargé | 503 si absent |
| `POST /predict` | prédit une commande | 503 si modèle absent |

## Configuration

Variables d'environnement (ou fichier `.env`, voir [.env.example](.env.example)) : `ORDER_REPOSITORY_URL`, `MODEL_PATH`, `MODEL_THRESHOLD`, `MODEL_VERSION`, `LOG_LEVEL`, `RANDOM_SEED`. Aucun secret n'est stocké dans l'image Docker.

## Qualité

```bash
ruff check src tests
pytest
```

La CI GitHub Actions exécute ces deux commandes à chaque push et pull request.

## Versions et contribution

- Versionnement [SemVer](https://semver.org/lang/fr/), journal des changements dans [CHANGELOG.md](CHANGELOG.md).
- Organisation des branches (GitFlow) et conventions : [CONTRIBUTING.md](CONTRIBUTING.md).
- Signalement d'une faille : [SECURITY.md](SECURITY.md). Code de conduite : [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Licence

[MIT](LICENSE).
