# ADR 0005 — Stratégie de déploiement

- **Statut** : Accepté
- **Date** : 2026-11-17
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Code concerné** : `.github/workflows/release.yml`, `docker-compose.prod.yml`,
  `orchestrator/dags/retrain_livraison_express.py`

## Contexte et problème

Deux types de changements arrivent en production :

1. **Une nouvelle version de l'application** (code, dépendances) : une release GitFlow
   `vX.Y.Z` produit une image Docker taguée sur GHCR.
2. **Un nouveau modèle**, sans changement de code : Airflow réentraîne le modèle quand assez
   de nouvelles commandes sont arrivées, et l'API le recharge automatiquement.

Il faut décider comment ces changements remplacent la version en service.

### Exigences

- **Aucune interruption** : l'ERP interroge l'API en temps réel.
- **Rollback rapide** si la nouvelle version se comporte mal.
- **Simplicité** : une équipe réduite, sans administrateur système.
- Pour le modèle : ne pas mettre en service un modèle moins bon que l'actuel.

### Sur quels critères séparer les utilisateurs ?

Les stratégies progressives (Pilote, Canary) envoient d'abord une partie des utilisateurs vers
la nouvelle version. Critères possibles pour notre API :

- un **pourcentage aléatoire** des requêtes (10 %, puis 50 %, puis 100 %) ;
- la **zone de livraison** (`delivery_zone`) : commencer par `centre` ;
- le **type de client** (`customer_type`) : commencer par `business` ;
- un **système appelant** pilote, si plusieurs systèmes consomment l'API.

Aujourd'hui l'API a **un seul consommateur** (l'ERP) et un faible trafic : un découpage par
utilisateurs mesurerait peu de choses en plusieurs jours. Ces critères restent la base d'un
futur Canary.

## Options envisagées

| Stratégie | ➕ | ➖ |
|---|---|---|
| **Big Bang** | la plus simple | interruption pendant la mise à jour, rollback lent |
| **Par service** | adaptée à plusieurs services | un seul service applicatif ici |
| **Pilote / Canary** | risque limité à une partie du trafic | demande un découpage pondéré du trafic et des métriques de comparaison ; peu utile avec un seul consommateur |
| **Blue / Green** | aucune interruption, **rollback instantané** (on rebascule le trafic) | deux versions tournent pendant la bascule (ressources doublées temporairement) |
| **Rolling** | économe en ressources | deux versions mélangées pendant la mise à jour, rollback plus lent |
| **Shadow (miroir)** | teste la nouvelle version sur le vrai trafic **sans impact** utilisateur | calcul doublé, demande la duplication des requêtes |

## Décision

### Nouvelle version de l'application : Blue / Green

1. La version en service (**blue**) continue de recevoir tout le trafic.
2. On démarre la nouvelle image (**green**, tag `vX.Y.Z`) à côté de l'ancienne.
3. On vérifie la green : `/health/ready` répond 200 et une prédiction de test sur `order.json`
   réussit.
4. Le load balancer (Application Load Balancer en cloud, nginx en on-premise, voir
   [ADR 0004](0004-cloud-on-premise-ou-local.md)) bascule **tout** le trafic vers la green,
   **sans arrêter** la blue.
5. La blue reste disponible quelques heures : en cas de problème, **rollback** = rebasculer le
   trafic vers la blue. Sinon, on l'arrête.

Les correctifs urgents suivent le même chemin : branche `hotfix/`, version patch, Blue/Green.

### Nouveau modèle : promotion conditionnée, puis Shadow pour les changements majeurs

- Un réentraînement ne doit remplacer le modèle en service que s'il est **au moins aussi
  bon**. Il faut ajouter au DAG une étape de contrôle qui compare le ROC AUC du nouveau
  modèle à celui du modèle actuel, avant de le publier.
- Pour un changement majeur (nouvelles variables, autre algorithme), on passe par une
  version de l'application, donc par Blue/Green. On peut aussi d'abord faire tourner le
  nouveau modèle en **Shadow** : il reçoit une copie des requêtes, ses prédictions sont
  enregistrées et comparées, mais seules celles de l'ancien modèle sont renvoyées.

## Conséquences

**Positives**

- Mises à jour sans interruption, rollback en quelques secondes.
- Le tag d'image SemVer identifie exactement ce qui tourne en blue et en green.
- Stratégie compatible avec les services managés retenus (ALB + ECS).

**Négatives / coûts**

- Ressources doublées pendant la bascule.
- Il faut un load balancer : le `docker-compose.prod.yml` actuel (un seul conteneur API)
  ne permet pas encore la bascule.
- Aujourd'hui, un modèle réentraîné est mis en service **sans contrôle** : c'est un Big Bang
  du modèle, à corriger en priorité.

**Suivi**

- Ajouter l'étape de contrôle de qualité (comparaison des métriques) au DAG Airflow.
- Ajouter le reverse proxy nginx et une deuxième instance API (blue/green) en on-premise, ou
  les target groups ALB en cloud.
- Écrire la procédure de déploiement et de rollback dans le README.

## Note de mise à jour (2026-12-08)

Le contrôle qualité demandé dans « Suivi » est en place ([ADR 0011](0011-monitoring-performance-ml.md)) :
un modèle réentraîné n'est publié que si sa ROC AUC atteint 0,70 et ne baisse pas de plus de
0,02 par rapport au modèle en service. Sinon, l'ancien modèle reste en service et la tâche
Airflow `train_model` est marquée « skipped ». Le « Big Bang » du modèle n'existe plus.

## Note de mise à jour (2026-12-09)

Le reverse proxy nginx demandé dans « Suivi » est en place devant l'API
([ADR 0007](0007-securite-acces-et-secrets.md)). Il est le seul point d'entrée et relit l'adresse de
l'API dans le DNS Docker. Le Blue/Green consiste donc à démarrer la nouvelle version à côté de
l'ancienne, à pointer l'upstream de `deploy/nginx/default.conf` vers elle, puis à recharger nginx
(`nginx -s reload`, sans coupure). La deuxième instance permanente reste à ajouter.
