# livraison-express-lite

Prédit si une commande est **éligible à la livraison express** (classification binaire, régression logistique) et sert le modèle par une API FastAPI. Le projet couvre toute la chaîne d'industrialisation :

- données de l'ERP dans MongoDB ;
- entraînement contrôlé et réentraînement orchestré ;
- API sécurisée ;
- supervision (métriques, traces, logs) ;
- flux temps réel pour le logisticien.

Projet du cours *Industrialisation de l'IA dans le cloud* (YNOV Toulouse, M2 Data & IA).

## Architecture

```mermaid
flowchart LR
    subgraph sources[Données]
        erp[ERP<br/>PostgreSQL] -->|ETL| mongo[(MongoDB<br/>base analytique)]
    end
    subgraph ml[Machine Learning]
        airflow[Airflow<br/>réentraînement] --> trainer[trainer<br/>contrôle qualité]
        trainer --> mlflow[(MLflow<br/>runs)]
        trainer --> model[(volume /data<br/>modèle + fiche)]
    end
    subgraph service[Service de prédiction]
        proxy[nginx<br/>limitation de débit] --> api[API FastAPI<br/>clés d'API, rôles]
    end
    subgraph temps_reel[Temps réel]
        publisher[publisher] --> rabbit[[RabbitMQ<br/>livraisons_du_jour]] --> logisticien[interface<br/>du logisticien]
    end
    subgraph supervision[Supervision]
        prometheus[Prometheus<br/>alertes] --> grafana[Grafana]
        jaeger[Jaeger<br/>traces]
        elk[Logstash, Elasticsearch<br/>Kibana : logs]
    end
    mongo --> trainer
    mongo --> publisher
    model --> api
    client[ERP / clients] -->|X-API-Key| proxy
    publisher -->|POST /predict| api
    api -.-> prometheus
    api -.-> jaeger
    api -.-> elk
```

- L'entraînement est un **job**. L'API recharge le nouveau modèle sans redémarrer, et seulement s'il passe le contrôle qualité.
- Conception du code : [ARCHITECTURE-livraison-express-lite.md](ARCHITECTURE-livraison-express-lite.md).
- Décisions d'architecture : [docs/adr/](docs/adr/README.md), de 0001 à 0014.
- Pipeline CI/CD : [docs/ci-cd.md](docs/ci-cd.md).

## Démarrage rapide

Prérequis : Docker avec Compose ; pour la prod, `bash` et `openssl` (présents sur macOS et Linux ; sous Windows, utilisez WSL). Python ne sert qu'à développer sans Docker. Le projet se relance tel quel depuis le zip de GitHub : sans environnement Python, `init-secrets.sh` crée les clés d'API avec l'image Docker du projet.

### Environnement de test (éphémère)

MongoDB en mémoire est remplie avec 2 000 commandes de l'ERP. Le modèle est entraîné puis l'API démarre, sans contrôle d'accès.

```bash
docker compose -f docker-compose.test.yml up --build -d
curl localhost:8001/health/ready
curl -X POST localhost:8001/predict -H "Content-Type: application/json" -d @order.json
docker compose -f docker-compose.test.yml down -v
```

### Environnement de prod

```bash
./scripts/init-secrets.sh                                                   # 1. secrets dans ./secrets/ (une fois)
docker compose -f docker-compose.prod.yml up -d --build                     # 2. MongoDB, API, proxy, supervision
docker compose -f docker-compose.prod.yml --profile erp up -d               # 3. ERP simulé qui alimente MongoDB (démo)
docker compose -f docker-compose.prod.yml --profile train up trainer        # 4. premier entraînement
curl -X POST localhost:8000/predict -H "X-API-Key: $(cat secrets/clients/erp.key)" \
     -H "Content-Type: application/json" -d @order.json
```

`init-secrets.sh` génère les mots de passe (MongoDB, PostgreSQL, RabbitMQ, Grafana) et les clés d'API (`secrets/clients/*.key`). Ce dossier n'est jamais versionné. Relancé après une mise à jour, le script n'ajoute que les secrets manquants. Si le port 8000 est déjà pris, préfixez chaque commande par `API_PORT=8001` et appelez `localhost:8001`.

Les profils s'ajoutent à la pile de base :

| Profil | Ajoute | Commande |
|---|---|---|
| `erp` | ERP simulé (PostgreSQL + écriture dans MongoDB) | `--profile erp up -d` |
| `train` | entraînement manuel | `--profile train up trainer` |
| `orchestrator` | Airflow : réentraînement dès `MIN_NEW_ORDERS` nouvelles commandes | `--profile orchestrator up -d` |
| `streaming` | RabbitMQ, publisher, interface du logisticien | `--profile streaming up -d` |
| `logs` | Logstash, Elasticsearch, Kibana (~2,5 Go de RAM) | `--profile logs up -d` |
| `mlflow` | interface MLflow (historique des entraînements) | `--profile mlflow up -d` |

### Adresses

Seul le proxy de l'API est publié. Les interfaces d'administration sont liées à `127.0.0.1`.

| Service | Adresse | Accès |
|---|---|---|
| API (via nginx) | http://localhost:8000 (`API_PORT`) | en-tête `X-API-Key` |
| Grafana | http://localhost:3000 | `admin` / `secrets/grafana_admin_password` |
| Prometheus | http://localhost:9090 | — |
| Jaeger | http://localhost:16686 | — |
| Interface du logisticien | http://localhost:8090 | profil `streaming` |
| RabbitMQ | http://localhost:15672 | `livraison` / mot de passe dans `secrets/rabbitmq.conf` |
| Kibana | http://localhost:5601 | profil `logs` |
| MLflow | http://localhost:5500 | profil `mlflow` |
| Airflow | http://localhost:8080 | `admin` / mot de passe dans les logs du service `orchestrator` |

### En local, sans Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m livraison_express_lite train          # jeu synthétique en mémoire (ORDER_REPOSITORY_URL=memory://)
python -m livraison_express_lite predict --file order.json
python -m livraison_express_lite serve          # http://127.0.0.1:8000/docs (pas de clé hors prod)
```

## API

| Route | Accès | Rôle | Réponses |
|---|---|---|---|
| `GET /health` | public | le processus répond (sonde de vie) | 200 |
| `GET /health/ready` | public | un modèle est chargé (sonde de disponibilité) | 200, 503 |
| `POST /predict` | rôles `user`, `admin` | prédit une commande ; en-tête `X-Trace-Id` en retour | 200, 401, 403, 422, 429, 503 |
| `GET /model` | rôle `admin` | fiche du modèle en service (version, métriques, date) | 200, 401, 403, 404 |
| `GET /metrics` | réseau interne | métriques Prometheus (bloqué par le proxy) | 200 |

Clés d'API : empreintes SHA-256, expiration à 90 jours, rotation et révocation sans redémarrage ([SECURITY.md](SECURITY.md), [ADR 0007](docs/adr/0007-securite-acces-et-secrets.md)). `/docs` n'est pas servi en prod.

## Temps réel : livraisons du jour

```bash
BATCH_SIZE=2 INTERVAL_SECONDS=5 docker compose -f docker-compose.prod.yml --profile erp --profile streaming up -d
```

Ouvrir ensuite http://localhost:8090. `BATCH_SIZE` et `INTERVAL_SECONDS` ralentissent l'ERP simulé à 2 commandes toutes les 5 s, un rythme lisible à l'écran.

- Le publisher envoie chaque nouvelle commande du jour, avec sa prédiction, dans une file RabbitMQ durable.
- L'interface du logisticien :
  - affiche les livraisons en direct ;
  - met en évidence les commandes express et les notifie ;
  - permet de marquer une livraison préparée.
- Aucune commande n'est perdue si un composant redémarre ([ADR 0014](docs/adr/0014-temps-reel-file-des-livraisons.md)).

## Supervision : d'une alerte à la cause

1. **Grafana**, sur le tableau de bord « livraison-express » :
   - SLO de `/predict` : latence p95 < 0,2 s, disponibilité > 99,9 % ;
   - modèle en service, sécurité, temps réel, matériel ;
   - alertes en cours.
2. **Jaeger** : chaque réponse de l'API porte un en-tête `X-Trace-Id`. La trace montre où le temps est passé (API, modèle, MongoDB), ou suit une commande de bout en bout, du publisher jusqu'au logisticien.
3. **Kibana** (profil `logs`) : filtrer `trace_id : <identifiant>` retrouve les logs JSON de la requête.

Les choix et les seuils sont décrits dans les ADR [0008](docs/adr/0008-monitoring-metriques.md) (métriques), [0009](docs/adr/0009-monitoring-traces.md) (traces), [0010](docs/adr/0010-monitoring-logs.md) (logs) et [0011](docs/adr/0011-monitoring-performance-ml.md) (performance du ML).

## Données personnelles et coûts

- **Données personnelles** ([ADR 0013](docs/adr/0013-donnees-personnelles.md), [dossier RGPD](docs/rgpd.md)) :
  - les commandes sont pseudonymisées : ni nom, ni adresse ;
  - chaque copie a une durée limitée, appliquée par l'outil : 24 h pour un message non lu
    de la file, 30 jours pour les logs techniques, 1 an pour le journal des accès ;
  - le contact du délégué à la protection des données (`DPO_EMAIL`) est affiché par
    l'interface du logisticien et dans la documentation de l'API.
- **Coûts** ([ADR 0012](docs/adr/0012-estimation-des-couts.md), [détail](docs/budget.md)) :
  - en production, AWS en services managés, environ 330 $ par mois ;
  - OVHcloud est l'alternative souveraine, pour environ 1 000 € de plus par an ;
  - l'infrastructure la moins chère n'est pas la solution la moins chère : deux VPS coûtent
    environ 15 fois moins que les services managés, mais leur exploitation, environ 9 600 €
    par an, efface l'écart.
- **Fins de support** ([docs/fins-de-support.md](docs/fins-de-support.md)) : Dependabot suit
  les dépendances Python, les images Docker et les actions GitHub. Airflow 2 n'est plus
  maintenu depuis avril 2026 : c'est la prochaine migration.

## Versions

L'application suit [SemVer](https://semver.org/lang/fr/). L'historique est dans [CHANGELOG.md](CHANGELOG.md). Chaque release publie l'image `ghcr.io/gianduja32-bit/projets_ia_indus:X.Y.Z` (`APP_VERSION`).

| Composant | Version |
|---|---|
| Python (image) | 3.13 (CI : 3.12, 3.13 et 3.14) |
| FastAPI / scikit-learn / pydantic | validé avec 0.142 / 1.9 / 2.13 |
| MLflow (`mlflow-skinny` et serveur) | 3.16.1 (épinglé) |
| pika (client RabbitMQ) | 1.x (`<2`) |
| MongoDB / PostgreSQL | 8 / 17 |
| Airflow | 2.10.5 (hors support depuis le 22/04/2026, voir [fins de support](docs/fins-de-support.md)) |
| RabbitMQ | 4.4 |
| nginx (non root) | 1.30 |
| Prometheus / node-exporter / Grafana | 3.16.0 / 1.13.1 / 13.3.3 |
| Jaeger | 2.20.0 (dernière version compatible avec la source de données Grafana) |
| Elasticsearch / Logstash / Kibana | 9.5.7 |

## Qualité et CI/CD

```bash
ruff check src tests
pytest                                  # tests unitaires ; les tests d'intégration demandent MongoDB et RabbitMQ
```

La CI GitHub Actions exécute à chaque push et pull request trois jobs ([docs/ci-cd.md](docs/ci-cd.md)) :

- lint et tests (Python 3.12, 3.13 et 3.14) ;
- pipeline de données sur de vrais MongoDB et RabbitMQ (ERP → qualité des données → entraînement contrôlé → prédiction) ;
- tests dans l'image Docker.

Une GitHub Release publie l'image sur GHCR.

## Documentation

| Document | Contenu |
|---|---|
| [ARCHITECTURE-livraison-express-lite.md](ARCHITECTURE-livraison-express-lite.md) | couches, objets métier, pipeline ML, API, limites |
| [docs/adr/](docs/adr/README.md) | décisions d'architecture (stockage, déploiement, sécurité, monitoring, coûts, données personnelles, temps réel) |
| [docs/ci-cd.md](docs/ci-cd.md) | environnements, pipeline du code et du modèle, déploiement, retour arrière |
| [docs/rgpd.md](docs/rgpd.md) | dossier RGPD : inventaire et conservation des données, droits, article 22, règlement IA, analyse d'impact, violation de données |
| [docs/budget.md](docs/budget.md) | détail des coûts : dimensionnement mesuré, prix OVHcloud et AWS, scénarios, coût humain, leviers FinOps |
| [docs/fins-de-support.md](docs/fins-de-support.md) | fin de support de chaque composant, processus de mise à jour |
| [SECURITY.md](SECURITY.md) | politique de sécurité, rotation des clés |
| [CONTRIBUTING.md](CONTRIBUTING.md) | GitFlow, Conventional Commits, pull requests |

## Licence

[MIT](LICENSE).
