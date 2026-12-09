# Pipeline CI/CD : du poste de développement à la production

Deux chaînes cohabitent :

- celle du **code** (application, image Docker) : GitHub Actions, déclenchée par Git ;
- celle du **modèle** (réentraînement) : Airflow, déclenchée par l'arrivée de nouvelles
  commandes ([ADR 0005](adr/0005-strategie-de-deploiement.md), [ADR 0011](adr/0011-monitoring-performance-ml.md)).

## Environnements

| Environnement | Lancement | Données | Usage |
|---|---|---|---|
| dev | `.venv`, `python -m livraison_express_lite ...` | jeu synthétique en mémoire, ou MongoDB locale | développer, déboguer |
| test | `docker compose -f docker-compose.test.yml up --build` | MongoDB éphémère (tmpfs), 2 000 commandes ERP | valider l'image avant une release |
| prod | `docker compose -f docker-compose.prod.yml up -d` | volumes persistants, secrets Docker | service réel, supervisé |

Le même code et la même image servent partout. Seules la configuration (variables
d'environnement, secrets) et les données changent.

## Chaîne du code

```mermaid
flowchart LR
    dev[Poste de dev<br/>feature/sujet] -->|push + pull request| ci
    subgraph ci[CI : ci.yml, chaque push et PR vers develop / main]
        t[test<br/>ruff + pytest<br/>Python 3.12 et 3.13]
        e[etl<br/>MongoDB + RabbitMQ réels<br/>ERP → données → entraînement → prédiction]
        d[docker<br/>tests dans l'image<br/>image runtime, compose]
    end
    ci -->|revue + CI verte| develop[(develop)]
    develop -->|release/X.Y.Z| main[(main + tag vX.Y.Z)]
    main -->|GitHub Release| rel
    subgraph rel[CD : release.yml]
        r1[tests dans l'image] --> r2[build runtime] --> r3[push GHCR<br/>X.Y.Z, X.Y, latest]
    end
    rel --> prod[Prod<br/>APP_VERSION=X.Y.Z<br/>pull + up -d]
    prod --> mon[Supervision<br/>Grafana, alertes, Jaeger, Kibana]
    mon -.->|régression| rb[Rollback<br/>APP_VERSION=version précédente]
```

### Workflows GitHub Actions

| Workflow / job | Déclencheur | Ce qui est vérifié | Échec signifie |
|---|---|---|---|
| `ci.yml` / `test` | push et PR vers `develop`, `main` | lint `ruff`, tests unitaires (Python 3.12 et 3.13) | code non conforme ou régression |
| `ci.yml` / `etl` | idem | voir ci-dessous | données de l'ERP illisibles, qualité des données ou du modèle insuffisante |
| `ci.yml` / `docker` | idem | `docker build --target test` (pytest dans l'image), image de production, fichiers compose | image cassée ou dépendance manquante |
| `release.yml` | publication d'une GitHub Release | tests dans l'image, puis push sur GHCR | l'image n'est pas publiée |
| Dependabot | chaque semaine | PR de mise à jour (pip, Docker, actions) vers `develop` | la CI de la PR décide |

### Test du pipeline de données (job `etl`)

Le job démarre un **vrai MongoDB** et un **vrai RabbitMQ** (conteneurs de service), puis
rejoue la chaîne de production :

1. **Extraction** : le simulateur ERP du cours écrit 2 000 commandes dans MongoDB
   (`erp_simulator/seed_mongo.py`).
2. **Qualité des données** (`pytest -m integration`, `tests/test_integration_pipeline.py`) :
   - colonnes conformes au contrat `FEATURE_COLUMNS` ;
   - aucune valeur manquante ;
   - bornes des heures et des distances, modalités connues ;
   - identifiants uniques, dates converties ;
   - les deux classes sont présentes.
3. **Lecture incrémentale** des nouvelles commandes, et **file temps réel** : un message
   publié dans RabbitMQ arrive au tableau du logisticien.
4. **Transformation et chargement** : `count` doit voir les 2 000 commandes. `train` applique
   la règle métier et les variables, entraîne le modèle et le soumet au contrôle qualité
   (ROC AUC ≥ 0,70, code de sortie 3 sinon). Le job vérifie ensuite que les artefacts et la
   fiche du modèle existent et que `predict` répond.

### Secrets de la CI

La CI n'utilise que le secret `GITHUB_TOKEN`. GitHub le crée pour chaque exécution et il
expire à la fin du job.

- Permissions : `contents: read` pour la CI ; en plus, `packages: write` pour la release.
- Aucun jeton personnel ni mot de passe n'est stocké dans le dépôt
  ([ADR 0007](adr/0007-securite-acces-et-secrets.md)).
- Les tests utilisent des services éphémères sans données réelles.

## Déploiement et retour arrière

```bash
# Première installation du serveur
./scripts/init-secrets.sh                        # secrets/ (mots de passe, clés d'API)
APP_VERSION=0.3.0 docker compose -f docker-compose.prod.yml pull api
APP_VERSION=0.3.0 docker compose -f docker-compose.prod.yml up -d
APP_VERSION=0.3.0 docker compose -f docker-compose.prod.yml --profile train up trainer   # 1er modèle

# Nouvelle version
APP_VERSION=0.3.1 docker compose -f docker-compose.prod.yml pull api
APP_VERSION=0.3.1 docker compose -f docker-compose.prod.yml up -d api

# Retour arrière : redéployer le tag précédent (l'image de chaque version reste sur GHCR)
APP_VERSION=0.3.0 docker compose -f docker-compose.prod.yml up -d api
```

Après chaque déploiement, on surveille le tableau de bord Grafana :

- les SLO (latence p95 < 0,2 s, disponibilité > 99,9 %) ;
- les erreurs ;
- le modèle en service.

Une alerte déclenchée après une mise en production justifie le retour arrière. La stratégie
Blue/Green avec le reverse proxy est décrite dans l'[ADR 0005](adr/0005-strategie-de-deploiement.md).

## Chaîne du modèle (entraînement continu)

```mermaid
flowchart LR
    erp[ERP] -->|nouvelles commandes| mongo[(MongoDB)]
    mongo --> count[Airflow : count_orders]
    count --> check{assez de nouvelles<br/>commandes ?}
    check -->|non| stop[fin, rien à faire]
    check -->|oui| train[train_model<br/>entraînement + MLflow]
    train --> gate{contrôle qualité<br/>ROC AUC ≥ 0,70<br/>baisse ≤ 0,02}
    gate -->|refusé : code 3| keep[ancien modèle conservé<br/>tâche « skipped »]
    gate -->|accepté| save[modèle + fiche<br/>publiés dans /data]
    save --> api[API : rechargement à chaud<br/>sans redémarrage]
    api --> watch[Supervision du modèle<br/>dérive, qualité, âge]
```

Chaque entraînement est tracé dans MLflow (paramètres, métriques, tag `quality_gate`).
L'API recharge le nouveau modèle dès que le fichier change. Les alertes
`ModeleQualiteInsuffisante`, `DeriveDesPredictions` et `ModelePerime` surveillent ensuite le
modèle en service.
