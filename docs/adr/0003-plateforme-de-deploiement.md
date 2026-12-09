# ADR 0003 — Plateforme de déploiement et sécurisation

- **Statut** : Accepté, complété par [ADR 0007](0007-securite-acces-et-secrets.md)
- **Date** : 2026-11-17
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Code concerné** : `Dockerfile`, `docker-compose.test.yml`, `docker-compose.prod.yml`,
  `.github/workflows/release.yml`

## Contexte et problème

La plateforme de déploiement dépend du type de projet : une application mobile va sur un
store, une application de bureau sur le poste de l'utilisateur, un plugin dans le logiciel
hôte. Notre projet n'est rien de cela : c'est un **service** (une API HTTP de prédiction)
plus un **job d'entraînement** périodique. Il doit donc tourner sur un serveur, qu'il soit
local, on-premise ou cloud (ce choix fait l'objet de l'[ADR 0004](0004-cloud-on-premise-ou-local.md)).

Reste à décider **sous quelle forme** on livre et exécute l'application, et **comment on la
sécurise** : ses entrées et sorties, l'accès à la donnée, la propriété intellectuelle et les
versions des logiciels.

### Exigences

- **Reproductibilité** : le même livrable en test et en prod.
- **Isolation** : pas de conflit de dépendances avec les autres applications (Airflow
  notamment, qui épingle ses propres versions).
- **Portabilité** : changer de serveur ou passer au cloud sans réécrire le déploiement.
- **Montée en charge** : pouvoir ajouter des instances, et faire tourner deux versions côte à
  côte (stratégie Blue/Green, [ADR 0005](0005-strategie-de-deploiement.md)).

## Options envisagées

### Option A — Installation directe sur un serveur (venv Python + service système)

- ➕ Simple, pas de couche supplémentaire.
- ➖ Environnement non reproductible : il dépend de ce qui est installé sur la machine.
- ➖ Conflits de dépendances entre applications ; montée de version manuelle et risquée.

### Option B — Conteneurs Docker, orchestrés par Docker Compose

- ➕ Le livrable est une **image** versionnée qui contient l'application et son environnement
  d'exécution : identique en test et en prod.
- ➕ Isolation des dépendances ; plusieurs versions peuvent tourner en même temps.
- ➕ Les images sont construites et publiées par la CI (GitHub Container Registry), avec un
  tag SemVer par release.
- ➕ Compose décrit toute la pile (API, base, entraînement, orchestrateur) en un fichier.
- ➖ Compose pilote **un seul hôte** : pas de haute disponibilité native.

### Option C — Kubernetes

- ➕ Plusieurs hôtes, redémarrage automatique, Rolling et Blue/Green intégrés, mise à l'échelle.
- ➖ Complexité d'exploitation forte pour un seul service et une équipe sans administrateur
  système. Surdimensionné à ce stade (YAGNI).

## Décision

**Option B : conteneurs Docker.**

- Le livrable unique est l'image `ghcr.io/gianduja32-bit/projets_ia_indus:<version>`,
  construite en multi-stage et publiée par GitHub Actions à chaque release.
- La même image sert à l'API (`serve`) et à l'entraînement (`train`) ; seule la commande
  change.
- Docker Compose décrit deux environnements : **test** (éphémère) et **prod** (données
  persistantes, profils `train`, `orchestrator` et `erp`).
- En cloud, l'image est exécutée par un service de conteneurs managé (voir ADR 0004) :
  l'image ne change pas, seul l'hôte change.

Kubernetes sera reconsidéré si le service doit tourner sur plusieurs machines.

## Sécurisation

Légende : ✅ en place · 🔜 à faire.

### Entrées et sorties de l'infrastructure

- ✅ Un seul port publié pour l'application : 8000 (API). MongoDB et PostgreSQL ne publient
  **aucun port** en prod : seuls les conteneurs du réseau Docker y accèdent.
- ✅ Aucun port SSH ni accès au code depuis l'extérieur.
- 🔜 Pare-feu : n'autoriser vers l'API que les adresses du réseau interne (l'ERP).
  L'interface Airflow (port 8080) doit être réservée aux administrateurs (VPN ou liste
  blanche d'IP).
- 🔜 Reverse proxy ou API Gateway devant l'API, avec HTTPS et **limitation du débit**
  (rate limiting) : nginx en on-premise, Application Load Balancer en cloud.

### Accès à la donnée

- ✅ Conteneurs exécutés par un utilisateur non-root, système de fichiers en lecture seule,
  aucune capability Linux, `no-new-privileges`.
- ✅ Aucun secret dans le dépôt ni dans l'image : pas de `.env` copié (`.dockerignore`), les
  variables sont injectées à l'exécution.
- ✅ L'API n'accède qu'au modèle, en lecture seule ; seul l'entraînement lit les commandes.
- 🔜 MongoDB est fournie **sans authentification**. Il faut créer un utilisateur dédié à
  l'application, avec le rôle `read` sur `livraison_express` uniquement, et passer son URI par
  un gestionnaire de secrets.
- 🔜 L'API n'est pas authentifiée. Il faut ajouter une **clé d'API** (en-tête `X-API-Key`) liée
  à un utilisateur, avec une date d'expiration (90 jours) et une rotation avant expiration.
  Il faut aussi des rôles : `user` pour `/predict`, `admin` pour l'entraînement et Airflow.

### Propriété intellectuelle

- ✅ Dépôt GitHub et image GHCR **privés**.
- ✅ Le modèle reste dans un volume non exposé ; aucun endpoint ne permet de le télécharger.

### Logiciels et versions

- ✅ Images de base épinglées : `python:3.13-slim`, `mongo:8`, `postgres:17-alpine`,
  `apache/airflow:2.10.5`.
- ✅ Politique de support et de signalement des failles dans `SECURITY.md`.
- 🔜 Les dépendances Python ne sont pas épinglées : il faut un fichier verrouillé
  (`pip-compile`) et des alertes Dependabot.

## Conséquences

**Positives**

- Un livrable unique, reproductible et versionné, du poste de développement à la prod.
- Rollback = redéployer le tag précédent de l'image.
- Le passage au cloud ne change ni le code ni l'image.

**Négatives / coûts**

- Docker Compose ne gère qu'un hôte : la haute disponibilité demandera un service managé ou
  Kubernetes.
- Les mesures 🔜 ci-dessus sont nécessaires avant une vraie mise en production.

**Suivi**

- Mettre en place le reverse proxy, le pare-feu, l'utilisateur MongoDB en lecture et la clé
  d'API.
- Épingler les dépendances Python.

## Note de mise à jour (2026-12-09)

Les mesures 🔜 de la section « Sécurisation » sont en place, sauf HTTPS (à faire au passage au
cloud) et le verrouillage des dépendances. Le détail est dans l'[ADR 0007](0007-securite-acces-et-secrets.md) :

- reverse proxy nginx avec limitation de débit : seul port publié ;
- clés d'API avec rôles, expiration à 90 jours et rotation ;
- MongoDB authentifiée, avec un compte en lecture seule pour l'application ;
- secrets Docker hors du dépôt ;
- Airflow lié à `127.0.0.1` ;
- veille Dependabot.
