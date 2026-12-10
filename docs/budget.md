# Estimation budgétaire

> **Brouillon, à compléter après le cours du 10/12 (RGPD et coûts).**
> Les consommations viennent de **mesures** sur la pile Docker du projet (décembre 2026).
> Les prix AWS sont des **ordres de grandeur non vérifiés** : région Paris (`eu-west-3`),
> à la demande, hors taxes, en dollars puisque AWS facture en dollars. **À vérifier dans
> AWS Pricing Calculator** avant toute décision. Ils sont regroupés au § 3 pour être
> corrigés en un seul endroit.

## 1. Hypothèses

| Hypothèse | Valeur | Source |
|---|---|---|
| Volume actuel | 5 000 commandes par jour | ordre de grandeur de l'[ADR 0010](adr/0010-monitoring-logs.md) |
| Croissance étudiée | 100 000 commandes par jour (× 20) | idem |
| Disponibilité visée | 99,9 % (SLO de l'API) | [ADR 0008](adr/0008-monitoring-metriques.md) |
| Réentraînement | vérification toutes les heures, entraînement au-delà de 500 nouvelles commandes | DAG Airflow |
| Hébergement | production sur AWS Paris ; développement et tests en local | [ADR 0004](adr/0004-cloud-on-premise-ou-local.md) |
| Durée d'un mois | 730 heures | convention AWS |

## 2. Dimensionnement mesuré

### Mémoire (`docker stats`, pile de prod en fonctionnement)

| Bloc | Services (mémoire mesurée) | Total |
|---|---|---|
| Socle applicatif | api 182 à 191 Mio, proxy 7 à 10 Mio, mongodb 62 à 68 Mio | ≈ 0,26 Gio |
| Supervision | grafana 218 à 252 Mio, jaeger 142 à 151 Mio, prometheus 63 à 77 Mio, node-exporter 15 Mio | ≈ 0,47 Gio |
| Temps réel (profil `streaming`) | rabbitmq 157 à 162 Mio, logisticien 57 Mio, publisher 44 Mio | ≈ 0,26 Gio |
| Logs (profil `logs`) | Elasticsearch, Logstash, Kibana | ≈ 2,5 à 3 Gio |
| Interface MLflow (profil `mlflow`) | un worker | ≈ 0,4 Gio |
| Orchestration (profil `orchestrator`) | Airflow | non mesuré |
| ERP simulé (profil `erp`) | postgres, simulateur | hors budget : l'ERP existe déjà |

Toute la pile, hors Airflow, tient en **4,5 Gio** environ, dont deux tiers pour ELK.
Sans ELK, elle tient en **1,4 Gio**.

### CPU

La moyenne reste sous 5 % d'un cœur. On observe des pics brefs de RabbitMQ et de MongoDB
(tâches de fond périodiques). La chaîne temps réel a traité **190 commandes par seconde**
([ADR 0014](adr/0014-temps-reel-file-des-livraisons.md)), soit 16 millions par jour :
le CPU n'est pas la contrainte, la mémoire l'est.

### Stockage

| Donnée | Mesure | 5 000 commandes par jour | 100 000 commandes par jour |
|---|---|---|---|
| MongoDB (compressé, index compris) | 178 octets par commande (19 870 commandes : 2,4 Mo de données et 1,1 Mo d'index) | 0,3 Go par an | 6,5 Go par an |
| Logs centralisés | environ 1 350 octets par commande : 3 lignes de 450 octets ([ADR 0010](adr/0010-monitoring-logs.md)) | 2,5 Go par an (0,2 Go avec 30 jours de rétention) | 49 Go par an (4 Go avec 30 jours) |
| Modèle et métadonnées MLflow | 0,9 Mo par version | négligeable | négligeable |
| Métriques Prometheus | rétention de 15 jours | moins de 1 Go | moins de 1 Go |

Le volume `mongo_data` mesure 215 Mo, mais il s'agit surtout de fichiers fixes de MongoDB
(journal, diagnostics), pas des commandes.

## 3. Prix unitaires retenus (à vérifier)

| Ressource | Prix (≈) |
|---|---|
| EC2 `t3.medium` (2 vCPU, 4 Gio) | 0,047 $/h, soit 34 $/mois |
| EC2 `t3.large` (2 vCPU, 8 Gio) | 0,094 $/h, soit 69 $/mois |
| Disque EBS gp3 | 0,09 $/Go-mois |
| Instantanés EBS (sauvegardes) | 0,05 $/Go-mois |
| ECS Fargate | 0,047 $ par vCPU-heure et 0,005 $ par Go-heure |
| Application Load Balancer | 0,025 $/h et des unités de capacité, soit 25 $/mois à faible trafic |
| MongoDB Atlas `M10` (sur AWS Paris) | 0,09 $/h, soit 65 $/mois |
| RDS PostgreSQL `db.t4g.micro` et 20 Go | 15 $/mois |
| Amazon MWAA (Airflow managé), classe `mw1.small` | 0,5 $/h, soit 365 $/mois |
| Amazon MQ (RabbitMQ), un nœud | 25 à 50 $/mois selon l'instance |
| Secrets Manager | 0,40 $ par secret et par mois |
| VPN site-à-site | 0,05 $/h, soit 36 $/mois |
| NAT Gateway | 0,05 $/h, soit 36 $/mois, et le trafic |
| S3 Standard | 0,024 $/Go-mois (le ratio du cours, 0,31 $/Go par an, est cohérent) |
| CloudWatch Logs | 0,5 à 0,6 $ par Go ingéré |

## 4. Scénarios

### A. Une machine virtuelle qui exécute le compose de prod

C'est le plus simple : on déploie tel quel `docker-compose.prod.yml`.

| Poste | Dimensionnement | ≈ $/mois |
|---|---|---|
| EC2 | `t3.large` (8 Gio : toute la pile, ELK compris) | 69 |
| Disque | EBS gp3 de 50 Go | 5 |
| Sauvegardes | instantanés quotidiens gardés 7 jours (incrémentaux) | 1 |
| Liaison avec l'ERP | VPN site-à-site, pour l'ETL vers MongoDB | 36 |
| **Total** | | **≈ 110 $/mois, soit 1 300 $/an** |

- ➕ C'est le moins cher, et le compose de prod est déjà prêt.
- ➖ Une seule machine : le SLA d'une instance EC2 seule (99,5 %) est en dessous du SLO de
  99,9 %. Pas de déploiement Blue/Green sans seconde machine.
- ➖ L'entreprise exploite tout elle-même : système, Docker, sauvegardes. C'est précisément
  le risque identifié dans l'ADR 0004 : plus d'administrateur.

### B. Cible de l'ADR 0004 : services managés

| Poste | Dimensionnement | ≈ $/mois |
|---|---|---|
| API (ECS Fargate) | 2 tâches de 0,5 vCPU et 1 Go, en permanence | 42 |
| Publisher et logisticien (Fargate) | 2 tâches de 0,25 vCPU et 0,5 Go | 21 |
| Entraînement (Fargate) | tâche ponctuelle de quelques minutes | < 1 |
| Load balancer | ALB, HTTPS par un certificat ACM gratuit | 25 |
| Base analytique | MongoDB Atlas `M10` (10 Go inclus : plus d'un an, même à 100 000 commandes par jour) | 65 |
| Métadonnées MLflow | RDS PostgreSQL `db.t4g.micro` | 15 |
| Artefacts | S3, moins de 1 Go | < 1 |
| File des livraisons | Amazon MQ (RabbitMQ), un nœud | 25 à 50 |
| Secrets | Secrets Manager, environ 8 secrets | 3 |
| Logs et alarmes | CloudWatch, quelques Go par mois | 5 |
| Supervision | Prometheus, Grafana et Jaeger sur une `t3.medium` | 36 |
| Réseau | VPN site-à-site et NAT Gateway (téléchargement des images depuis GHCR) | 73 |
| **Total sans orchestrateur managé** | | **≈ 310 à 340 $/mois, soit 3 700 à 4 000 $/an** |
| Orchestration MWAA | classe `mw1.small` | + 365 |
| **Total avec MWAA** | | **≈ 680 à 700 $/mois** |

**MWAA coûterait à lui seul plus que tout le reste**, pour un DAG qui compte des commandes
une fois par heure. Il existe deux alternatives :

- EventBridge Scheduler déclenche chaque heure une tâche Fargate (moins de 1 $/mois). Il
  faut porter dans une commande CLI la logique du DAG : compter les nouvelles commandes,
  puis entraîner au-delà de 500.
- Airflow tourne sur la machine de supervision, passée en `t3.large` (+ 35 $/mois).

**Recommandation : scénario B sans MWAA.**

### C. Sur site (on-premise)

Si un hyperviseur existe déjà à côté de l'ERP, le coût d'infrastructure supplémentaire est
faible : une VM de 8 Gio. S'il faut acheter un serveur, il faut chiffrer avec l'entreprise
l'achat amorti sur 3 à 5 ans, l'électricité et les licences de virtualisation. Dans les
deux cas, le coût principal est l'exploitation (§ 5).

## 5. Le coût humain domine

Hypothèses à discuter : 400 € par jour d'ingénieur (coût chargé), et un temps
d'exploitation estimé pour chaque scénario.

| | A. VM | B. Managé | C. Sur site |
|---|---|---|---|
| Exploitation | 2 j/mois : correctifs du système et de Docker, sauvegardes, supervision | 0,5 j/mois : mises à jour de l'image, suivi des alertes | 3 j/mois : en plus, le matériel, le réseau et les sauvegardes hors site |
| Coût annuel | ≈ 9 600 € | ≈ 2 400 € | ≈ 14 400 € |

L'écart d'infrastructure entre A et B est d'environ 2 500 $ par an. L'écart de temps
d'exploitation est d'environ 7 000 € par an. **Le coût total (TCO) favorise les services
managés**, ce qui confirme l'ADR 0004.

## 6. Développement, tests et CI/CD

| Poste | Coût |
|---|---|
| Développement et tests | 0 : Docker en local (`docker-compose.test.yml`) |
| GitHub Actions | dans le quota gratuit d'un dépôt privé (2 000 minutes par mois sur le plan Free). Une exécution complète prend environ 10 à 15 minutes de runner (estimation, à relever dans l'onglet Actions), soit plus de 100 exécutions par mois. |
| Registre GHCR (image privée, 191 Mo compressés par version, mesuré) | dépend du plan GitHub et de la politique de facturation des paquets : à vérifier dans les réglages de facturation |

## 7. Coût par commande

Avec le scénario B sans MWAA (≈ 325 $/mois) :

- **0,002 $ par commande** à 5 000 commandes par jour ;
- **0,0001 $ par commande** à 100 000 commandes par jour.

L'infrastructure est presque fixe : la croissance coûte surtout en logs (ADR 0010) et en
stockage MongoDB, qui restent faibles.

## 8. Leviers d'optimisation (FinOps)

1. Remplacer MWAA par EventBridge Scheduler : c'est le plus gros poste évitable.
2. Engagement d'un an (Savings Plans) sur Fargate et EC2 : environ un tiers de remise, à
   vérifier.
3. Processeurs ARM (Graviton, Fargate ARM) : environ 20 % moins chers à taille égale. Il
   faut publier une image multi-architecture (`docker buildx`, `linux/arm64`).
4. Logs : niveau `INFO`, sondes non journalisées (déjà fait) ; rétention de 30 jours (à
   faire, voir [rgpd.md](rgpd.md)).
5. Une alerte AWS Budgets, par exemple à 80 % de 400 $/mois, et des tags
   `projet=livraison-express` et `env=prod` pour suivre les coûts.

## 9. À compléter après le cours

- [ ] Vérifier chaque prix du § 3 dans AWS Pricing Calculator et joindre l'export de
  l'estimation.
- [ ] Mesurer la mémoire d'Airflow (`docker stats`) et la durée réelle d'une exécution de
  la CI.
- [ ] Ajouter le coût de construction (jours de développement), si le cours le demande.
- [ ] Valider les hypothèses de coût humain (§ 5) avec l'enseignant.
