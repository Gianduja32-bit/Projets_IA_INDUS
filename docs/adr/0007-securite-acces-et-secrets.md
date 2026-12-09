# ADR 0007 — Sécurité : entrées, sorties, accès aux données et secrets

- **Statut** : Accepté
- **Date** : 2026-12-09
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Complète** : [ADR 0003](0003-plateforme-de-deploiement.md) (section « Sécurisation », mesures 🔜)
- **Code concerné** : `api/security.py`, `api/app.py`, `config.py`, `deploy/nginx/`,
  `deploy/mongo/`, `scripts/init-secrets.sh`, `docker-compose.prod.yml`,
  `.github/dependabot.yml`

## Contexte et problème

L'ADR 0003 a listé les mesures de sécurité du cours 2 et en a laissé plusieurs « à faire » :

- l'API était ouverte : n'importe qui sur le réseau pouvait consommer le CPU du service ;
- MongoDB était sans authentification, et l'application pouvait y écrire ;
- les mots de passe et URI étaient écrits en clair dans `docker-compose.prod.yml` ;
- pas de reverse proxy, donc pas de limitation de débit ;
- pas de veille automatique sur les dépendances.

Il faut fermer ces accès sans compliquer l'usage du service. Le client principal est l'ERP :
c'est un programme qui appelle l'API, pas une personne qui se connecte.

### Surface d'attaque

| Entrée | Qui l'utilise | Risque |
|---|---|---|
| `POST /predict` | l'ERP (et demain le publisher temps réel) | usage abusif, saturation, données invalides |
| `GET /model`, interfaces d'administration | l'équipe | fuite d'informations sur le modèle |
| MongoDB | ERP (écriture), entraînement (lecture) | lecture ou modification des commandes |
| Fichiers de configuration, image, dépôt | CI, développeurs | fuite de mots de passe |

## Options envisagées

### Authentification des clients de l'API

| Option | Pour | Contre |
|---|---|---|
| A. Réseau seul (pare-feu) | rien à coder | aucun contrôle par client, pas de rôles, pas de traçabilité |
| **B. Clé d'API par client** (`X-API-Key`) | simple pour un programme, rôles, expiration | rotation à organiser |
| C. OAuth2 / JWT avec un fournisseur d'identité (Keycloak, Cognito) | standard, jetons courts | un service de plus à opérer, surdimensionné pour 1 à 3 clients machines |

### Stockage des secrets

| Option | Pour | Contre |
|---|---|---|
| A. Variables d'environnement (`.env`, compose) | simple | visibles par `docker inspect` et dans les logs de crash, faciles à versionner par erreur |
| **B. Secrets Docker Compose** (fichiers montés dans `/run/secrets/`) | chaque service ne reçoit que ses secrets, invisibles dans `docker inspect` | fichiers à générer sur l'hôte |
| C. Coffre (HashiCorp Vault, AWS Secrets Manager) | rotation, audit, chiffrement | service à opérer ou cloud requis |

### Point d'entrée

| Option | Pour | Contre |
|---|---|---|
| A. API publiée directement (uvicorn) | rien à ajouter | pas de limitation de débit, `/metrics` et `/docs` exposés |
| **B. Reverse proxy nginx** | limitation de débit, filtrage, prépare le Blue/Green | un conteneur de plus |
| C. Application Load Balancer + AWS WAF | managé, HTTPS | cloud seulement |

## Décision

**Clés d'API (B), secrets Docker (B) et reverse proxy nginx (B) en local et on-premise.**
En cloud, les mêmes rôles sont joués par AWS Secrets Manager et ALB + WAF (ADR 0004). Le code
ne change pas : il lit des fichiers dans `/run/secrets/`, quelle que soit leur origine.

### 1. Entrées et sorties de l'infrastructure

- **Un seul port publié** : le proxy (`API_PORT`, 8000 par défaut). L'API, MongoDB,
  PostgreSQL, Prometheus (côté collecte) et Jaeger (côté réception) ne sont joignables que sur
  le réseau Docker interne.
- Les interfaces d'administration (Grafana, Prometheus, Jaeger, Kibana, MLflow, Airflow) sont
  liées à `127.0.0.1` : on y accède depuis la machine, ou par tunnel SSH / VPN.
- Le proxy nginx (`deploy/nginx/default.conf`) :
  - limite le débit à 20 requêtes/s par adresse IP, avec une rafale de 40, puis répond 429 ;
  - refuse les corps de plus de 16 Ko (une commande fait moins de 1 Ko) ;
  - bloque `/metrics` (404) : Prometheus le lit en interne, sans passer par le proxy ;
  - masque sa version et ajoute `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` ;
  - transmet l'IP réelle du client (`X-Forwarded-For`) : elle apparaît dans les logs d'accès ;
  - relit l'adresse de l'API dans le DNS Docker : un conteneur recréé reste joignable.
- **Entrées validées** : le corps de `/predict` est validé par le schéma Pydantic
  `OrderEntity` (types, champs obligatoires). Une commande invalide reçoit 422 et n'atteint
  jamais le modèle.
- **Sorties minimales** : `/predict` ne renvoie que la décision, la probabilité et la version
  du modèle. Les erreurs ne contiennent pas de trace Python. `/docs` et `/openapi.json` sont
  désactivés en prod.

### 2. Accès à l'API : clés, rôles, expiration, rotation

| Route | Accès |
|---|---|
| `GET /health`, `GET /health/ready` | public (sondes : aucune donnée) |
| `POST /predict` | rôles `user` et `admin` |
| `GET /model` (fiche du modèle) | rôle `admin` |
| `GET /metrics` | réseau interne uniquement (bloqué par le proxy) |

- Chaque client reçoit sa propre clé (`erp`, `publisher`, `admin`), générée par
  `secrets.token_urlsafe(32)` (256 bits).
- Le serveur ne stocke que l'**empreinte SHA-256** de la clé, avec son nom, son rôle et sa
  date d'expiration (`secrets/api-keys/api_keys.json`). Une fuite de ce fichier ne révèle
  aucune clé.
- **Expiration à 90 jours.** Pour la rotation, `create-api-key` ajoute une nouvelle clé sans
  supprimer l'ancienne. L'API relit le fichier dès qu'il change, sans redémarrage. Le client
  bascule sur la nouvelle clé, et l'ancienne cesse de fonctionner à sa date d'expiration.
  Retirer une ligne du fichier **révoque** la clé immédiatement.
- Le fichier est monté avec son **dossier** (`./secrets/api-keys:/run/api-keys:ro`), et non
  comme un secret Docker. Un fichier monté seul reste figé sur sa version de départ : le
  remplacement atomique fait par `create-api-key` y apparaissait tronqué, et la rotation
  échouait. L'API garde aussi les clés connues si le fichier devient illisible, au lieu de
  répondre 500. Rotation et révocation à chaud ont été vérifiées dans Docker.
- Les réponses distinguent 401 (clé absente, inconnue ou expirée) et 403 (rôle insuffisant).
- **Supervision** (ADR 0008) :
  - `api_auth_failures_total{reason}` compte les refus ;
  - `api_key_expiry_days{name,role}` donne le nombre de jours restants par clé ;
  - l'alerte `CleApiBientotExpiree` se déclenche 7 jours avant l'expiration ;
  - l'alerte `EchecsAuthentificationEleves` signale plus de 10 refus par minute.
- **Fermé par défaut** : en prod (`ENVIRONMENT=prod`), l'API refuse de démarrer sans fichier de
  clés. Le contrôle n'est désactivable qu'en développement et en test.

### 3. Accès à la donnée : moindre privilège

| Compte | Utilisé par | Droits |
|---|---|---|
| `admin` (root MongoDB) | administration seulement | tous |
| `erp_writer` | ERP / ETL | `readWrite` sur `livraison_express` |
| `app_reader` | entraînement (trainer, Airflow) | `read` sur `livraison_express` |
| aucun | API de prédiction | ne se connecte pas à la base |

- Les comptes sont créés au premier démarrage par `deploy/mongo/init-users.js`, qui lit les
  mots de passe dans les secrets.
- L'application ne crée plus d'index : le schéma appartient à l'ERP.
- L'API lit le modèle dans un volume monté en lecture seule. Seul l'entraînement y écrit.

### 4. Secrets

`scripts/init-secrets.sh` génère une fois les mots de passe (`openssl rand`), les URI de
connexion et les clés d'API dans `./secrets/`.

- Ce dossier n'est jamais versionné (`.gitignore`) ni copié dans l'image (`.dockerignore`).
- Compose monte chaque fichier en lecture seule dans `/run/secrets/` des **seuls services qui
  en ont besoin**.

| Secret | Services |
|---|---|
| `mongo_root_password`, `mongo_app_password`, `mongo_erp_password` | mongodb (création des comptes) |
| `order_repository_url` (compte `app_reader`) | trainer, orchestrator |
| `erp_mongo_uri`, `erp_postgres_dsn` | erp-simulator |
| `postgres_password` | postgres |
| `secrets/api-keys/` (empreintes, dossier monté en lecture seule) | api |
| `grafana_admin_password` | grafana |
| `rabbitmq_conf` (compte du broker) | rabbitmq |
| `rabbitmq_url` | publisher, logistician (ADR 0012) |
| `prediction_api_key` (clé du client `publisher`) | publisher |

Chaque service lit ses secrets à sa façon :

- L'application lit `/run/secrets/<champ>` grâce à `secrets_dir` de pydantic-settings, par
  exemple le champ `order_repository_url`.
- Les images tierces utilisent leur variable `_FILE` : MongoDB, PostgreSQL, et Grafana avec
  `__FILE`.
- Le simulateur ERP du cours lit ses secrets dans son `entrypoint`.

Aucun mot de passe n'apparaît dans `docker-compose.prod.yml` ni dans `docker inspect`.

**Secrets GitHub.** La CI n'utilise que le secret `GITHUB_TOKEN`. GitHub le crée pour chaque
exécution et il expire à la fin du job : aucun jeton personnel n'est stocké.

- Ses permissions sont minimales : `contents: read` pour la CI, et en plus `packages: write`
  pour la release, qui pousse l'image sur GHCR.
- Un futur déploiement cloud utilisera la fédération OIDC GitHub → AWS plutôt que des clés
  d'accès stockées dans les secrets du dépôt.

### 5. Conteneurs et logiciels

- Comme dans l'ADR 0003, les conteneurs tournent :
  - avec un utilisateur non root (uid 10001) ;
  - sur un système de fichiers en lecture seule ;
  - avec `cap_drop: ALL`, `no-new-privileges` et des limites mémoire.
- Le proxy utilise l'image `nginx-unprivileged`.
- Les versions des images sont épinglées.
- **Dependabot** (`.github/dependabot.yml`) ouvre chaque semaine, vers `develop`, des
  pull requests de mise à jour pour les dépendances Python, les images Docker et les actions
  GitHub. La CI les valide avant fusion.

## Conséquences

**Positives**

- Chaque client est identifié, limité et révocable. Ses refus sont mesurés et alertés.
- Une fuite du dépôt, de l'image ou de `docker inspect` ne révèle aucun mot de passe.
- L'application ne peut plus modifier les commandes : une faille de l'API n'atteint pas la base.
- Le proxy est le point de bascule du Blue/Green (ADR 0005) : changer de version revient à
  changer l'upstream.

**Négatives / coûts**

- Il n'y a pas de HTTPS en local. En prod, le TLS est terminé par l'ALB en cloud, ou par nginx
  avec un certificat de l'entreprise on-premise. D'ici là, les clés circulent en clair sur le
  réseau interne.
- La rotation des clés reste manuelle. L'alerte à J-7 la rappelle.
- Un fichier JSON suffit pour quelques clients machines. Au-delà, ou pour des utilisateurs
  humains, il faudra passer à OAuth2 / OIDC (option C).
- `/metrics` n'est pas authentifié sur le réseau interne, et Elasticsearch tourne sans
  sécurité dans la démo (port non publié).
- Activer l'authentification MongoDB sur une base existante demande de recréer le volume. Les
  scripts d'initialisation ne s'exécutent que sur un volume vide.

**Suivi**

- HTTPS de bout en bout, AWS WAF et Secrets Manager lors du passage au cloud.
- Fichier de dépendances verrouillé (`pip-compile`) et analyse de l'image (Trivy) dans la CI.
- Rotation automatique des mots de passe MongoDB avec un coffre.
