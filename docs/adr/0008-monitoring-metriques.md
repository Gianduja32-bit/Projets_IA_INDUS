# ADR 0008 — Solution de monitoring : métriques

- **Statut** : Accepté
- **Date** : 2026-12-08
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Code concerné** : `observability/metrics.py`, `api/app.py` (`GET /metrics`),
  `monitoring/prometheus/`, `monitoring/grafana/`, `docker-compose.prod.yml`

## Contexte et problème

L'API répond à l'ERP en temps réel et un modèle réentraîné peut être mis en service à tout
moment. Sans mesure, on apprend une panne ou une lenteur par les utilisateurs. Il faut
observer le système entier :

- **matériel** : CPU, mémoire, disque, réseau ;
- **logiciel** : réponses de l'API (disponibilité, latence, erreurs) et état du modèle ;
- **middleware** : connexions entre services (MongoDB, RabbitMQ).

Les métriques sont des nombres agrégés dans le temps. Elles sont peu précises (on sait que
la latence monte, pas pourquoi) mais peu coûteuses : c'est l'outil de l'**alerte**. Le
« pourquoi » vient des traces (ADR 0009) et des logs (ADR 0010).

### SLO retenus (accord de niveau de service interne)

Deux SLO seulement, sur `POST /predict`, la seule route qui a un impact utilisateur :

| SLI | Calcul | SLO |
|---|---|---|
| Latence | p95 de `http_request_duration_seconds` sur 5 min | < 0,2 s |
| Disponibilité | 1 − requêtes 5xx / requêtes totales sur 1 h | > 99,9 % |

Deux SLI complémentaires sont suivis sans SLO : le débit (requêtes par minute) et le taux
d'erreurs 4xx + 5xx. Les pièges évités : trop de SLO, SLO sans impact utilisateur (`/health`),
SLO non mesurables.

## Options envisagées

| Option | ➕ | ➖ |
|---|---|---|
| **Zabbix** | supervision complète des machines, agents, alertes intégrées | pensé pour les serveurs plus que pour les métriques applicatives ; base SQL à administrer |
| **Prometheus + Grafana** | standard des conteneurs ; l'application expose ses propres métriques en quelques lignes (`prometheus-client`) ; langage PromQL ; règles d'alerte versionnées dans le dépôt | pas de stockage longue durée natif ; une brique de plus à opérer |
| **Amazon CloudWatch** (ADR 0004) | managé, rien à opérer sur AWS | lié à AWS, inutilisable en local et en test ; métriques personnalisées payantes |
| **Datadog** (SaaS) | tout-en-un, rapide à mettre en place | coût par hôte, données hors de l'entreprise |

## Décision

**Prometheus pour collecter et alerter, Grafana pour afficher.**

- L'API expose `GET /metrics` (format Prometheus) :
  - SLI : `http_requests_total{method, route, status}` et l'histogramme
    `http_request_duration_seconds` (bornes resserrées autour de 0,2 s) ;
  - modèle : voir ADR 0011 ;
  - processus : CPU et mémoire de l'API (fournis par `prometheus-client`).
- Le label `route` vaut le modèle de route (`/predict`), jamais le chemin brut : un client ne
  peut pas créer de nouvelles séries en appelant des URL inventées.
- **node-exporter** fournit les métriques matérielles de l'hôte Docker.
- Prometheus lit les cibles toutes les 15 s, garde 15 jours d'historique et évalue
  `monitoring/prometheus/alerts.yml` : règles d'enregistrement des SLI, alertes SLO
  (`SloLatenceDepasse`, `SloDisponibiliteDepasse`), panne (`ApiIndisponible`) et matériel
  (CPU, mémoire, disque).
- Grafana est provisionné depuis le dépôt (sources de données et tableau de bord
  « Livraison Express : santé du système ») : rien n'est configuré à la main.
- En prod, la supervision fait partie de la pile de base : elle démarre avec l'API.
- Les interfaces (Prometheus, Grafana) ne sont publiées que sur `127.0.0.1` (ADR 0007).
- `/metrics` n'est pas exposé à l'extérieur : le reverse proxy le bloque, Prometheus le lit
  sur le réseau Docker interne.

En cloud (ADR 0004), la même configuration tourne dans **Amazon Managed Service for
Prometheus** et **Amazon Managed Grafana**, sans changer l'application.

## Conséquences

**Positives**

- Une alerte se déclenche quand un SLO est menacé, avant que l'ERP ne s'en plaigne.
- Tableau de bord unique pour l'API, le modèle, le matériel et la sécurité.
- Configuration versionnée et reproductible (`docker compose up` suffit).

**Négatives / coûts**

- Trois conteneurs de plus (Prometheus, Grafana, node-exporter), environ 400 Mo de RAM.
- Les alertes sont visibles (Prometheus `/alerts`, Grafana) mais **pas envoyées** : il
  manque Alertmanager et un canal (e-mail, Teams, Slack).
- node-exporter mesure l'hôte, pas chaque conteneur (cAdvisor le ferait).

**Suivi**

- Ajouter Alertmanager avec un canal de notification et une astreinte.
- Remplacer les fenêtres fixes des SLO par des alertes sur la consommation du budget
  d'erreur (*burn rate*) quand le trafic sera significatif.
