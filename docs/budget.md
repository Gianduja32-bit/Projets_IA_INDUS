# Estimation des coûts : le détail

Ce document détaille le chiffrage de l'[ADR 0012](adr/0012-estimation-des-couts.md). Il a
été mis à jour après le cours 8 du 10/12/2026.

- Les consommations viennent de **mesures** sur la pile Docker du projet (décembre 2026).
- Les prix **OVHcloud** sont ceux du cours, hors taxes. Le cours précise qu'ils varient d'un
  fournisseur à l'autre.
- Les prix **AWS** sont des **ordres de grandeur non vérifiés** : région Paris (`eu-west-3`),
  à la demande, hors taxes, en dollars puisque AWS facture en dollars. Ils sont à vérifier
  dans AWS Pricing Calculator avant toute décision. Ils sont regroupés au § 4 pour être
  corrigés en un seul endroit.

## 1. Hypothèses

| Hypothèse | Valeur | Source |
|---|---|---|
| Volume actuel | 5 000 commandes par jour | ordre de grandeur de l'[ADR 0010](adr/0010-monitoring-logs.md) |
| Croissance étudiée | 100 000 commandes par jour (× 20) | idem |
| Disponibilité visée | 99,9 % (SLO de l'API), soit 8,8 h d'arrêt par an au plus | [ADR 0008](adr/0008-monitoring-metriques.md) |
| Réentraînement | vérification toutes les heures, entraînement au-delà de 500 nouvelles commandes, soit environ 10 par jour | DAG Airflow |
| Hébergement | production dans le cloud ; développement et tests en local | [ADR 0004](adr/0004-cloud-on-premise-ou-local.md) |
| Durée d'un mois | 730 heures | convention des fournisseurs cloud |
| Coût d'un jour d'ingénieur | 400 € (coût chargé) | hypothèse à discuter |
| Taux de change | 1 $ ≈ 0,90 € | hypothèse |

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
Sans ELK, elle tient en **1,4 Gio**. La supervision (métriques, traces, logs, MLflow) prend
environ 3,3 Gio : **elle consomme plus que l'application qu'elle surveille**.

### CPU

La moyenne reste sous 5 % d'un cœur. On observe des pics brefs de RabbitMQ et de MongoDB
(tâches de fond périodiques). La chaîne temps réel a traité **190 commandes par seconde**
([ADR 0014](adr/0014-temps-reel-file-des-livraisons.md)), soit 16 millions par jour :
le CPU n'est pas la contrainte, la mémoire l'est.

### Stockage

| Donnée | Mesure | 5 000 commandes par jour | 100 000 commandes par jour |
|---|---|---|---|
| MongoDB (compressé, index compris) | 178 octets par commande (19 870 commandes : 2,4 Mo de données et 1,1 Mo d'index) | 0,3 Go par an | 6,5 Go par an |
| Logs techniques, gardés 30 jours ([ADR 0013](adr/0013-donnees-personnelles.md)) | environ 1 350 octets par commande : 3 lignes de 450 octets ([ADR 0010](adr/0010-monitoring-logs.md)) | 0,2 Go | 4 Go |
| Journal des accès, gardé 1 an | environ 450 octets par requête | 0,8 Go | 16 Go |
| Modèle et métadonnées MLflow | 0,9 Mo par version | négligeable | négligeable |
| Métriques Prometheus | rétention de 15 jours | moins de 1 Go | moins de 1 Go |

Le volume `mongo_data` mesure 215 Mo, mais il s'agit surtout de fichiers fixes de MongoDB
(journal, diagnostics), pas des commandes.

## 3. Sources de dépenses (grille du cours)

| Poste | Dans ce projet |
|---|---|
| **Entraînement** : serveurs, CPU, GPU, RAM | Une régression logistique sur CPU, en quelques secondes à quelques minutes, environ 10 fois par jour. Sur AWS Fargate (1 vCPU, 2 Go, 5 minutes par entraînement), cela fait environ 25 heures par mois, soit moins de 2 $. **Aucun GPU** : scikit-learn ne s'en sert pas. Le moins cher du cours (L4, 0,83 €/h) coûterait 606 € par mois allumé en permanence. |
| **Stockage** : données, logs | Moins de 2 Go par an à 5 000 commandes par jour (§ 2). Les durées de conservation bornent les logs. |
| **Exposition** : hébergement, bande passante | Requêtes et réponses de moins de 1 Ko, entre systèmes internes. Le trafic des VPS OVHcloud est illimité ; sur AWS, le trafic sortant est faible. |
| **Infrastructure** : supervision, serveurs | Le premier poste technique : la supervision demande plus de mémoire que l'application (§ 2). |
| **Certification** : ISO 27001 | On choisit un hébergeur déjà certifié ([ADR 0013](adr/0013-donnees-personnelles.md)). Certifier l'entreprise elle-même est un autre projet, sur devis. |
| **Annotation** des données | 0 € : le label `express_eligible` est calculé par une règle métier. Sans cette règle, il faudrait des labels saisis à la main ou observés (délais réels de livraison). |
| **Sécurité** : test d'intrusion | À commander avant toute ouverture hors du réseau interne, sur devis. Dependabot, la CI et les alertes de failles sont gratuits. |
| **Humain** (hors grille du cours) | Exploitation, mises à jour, incidents : le poste qui pèse le plus (§ 8). |

## 4. Prix unitaires

### OVHcloud (cours 8, hors taxes)

| Offre | Caractéristiques | Prix |
|---|---|---|
| VPS-1 | 2 vCores, 4 Go, 40 Go NVMe, 500 Mbit/s | 3,81 € par mois |
| VPS-2 | 4 vCores, 8 Go, 75 Go NVMe, 1 Gbit/s | 7,21 € par mois |
| VPS-3 | 6 vCores, 12 Go, 100 Go NVMe, 2 Gbit/s | 10,40 € par mois |
| VPS-4 | 8 vCores, 24 Go, 200 Go NVMe, 3 Gbit/s | 19,96 € par mois |
| Serveur dédié Advance | 6 à 24 cœurs, 32 Go à 1 To, 2 à 8 disques | à partir de 114,99 € par mois |
| Serveur dédié Scale / High Grade | charges lourdes, très haute résilience | à partir de 539,99 € / 1 254,99 € par mois |
| AI Deploy `ai1-1-cpu` | 1 vCore, 4 Go | 0,03 €/h, soit environ 24,09 € par mois |
| AI Deploy `l4-1-gpu` | GPU L4 24 Go, 20 vCores, 80 Go | 0,83 €/h, soit environ 605,90 € par mois |
| AI Deploy `a100-1-gpu` / `h200-4-gpu` | GPU A100 80 Go / 4 GPU H200 | 3 €/h / 23,12 €/h |
| PostgreSQL managé Production B3-8 | 2 nœuds, 8 Go et 2 vCores chacun | 0,446 €/h, soit environ 325,58 € par mois |
| PostgreSQL managé Production B3-16 | 2 nœuds, 16 Go et 4 vCores chacun | environ 651,31 € par mois |

Les VPS incluent le trafic illimité et une sauvegarde quotidienne des dernières 24 heures.

### AWS (ordres de grandeur, non vérifiés)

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

## 5. Classes de data center et disponibilité

| Tier | Disponibilité | Interruption annuelle | Suffit pour un SLO de 99,9 % (8,8 h) ? |
|---|---|---|---|
| 1 : une seule alimentation | 99,671 % | environ 28,8 h | non |
| 2 : composants doublés, distribution simple | 99,741 % | environ 22 h | non |
| 3 : tout doublé, actif/passif | 99,982 % | environ 1,6 h | oui, il reste 7 h pour nos propres pannes |
| 4 : tout doublé et compartimenté | 99,995 % | environ 0,8 h | oui |

**Pourquoi classer les data centers ?** Pour comparer les offres sur un critère objectif, et
pour payer la redondance dont le service a besoin, pas plus : chaque tier coûte plus cher que
le précédent. Le classement sert aussi de base au contrat (SLA). Une salle sur site de tier 1
ou 2 ne peut pas tenir notre SLO. Une seule machine virtuelle non plus, quel que soit le
data center : il faut deux instances.

## 6. Serveur dédié ou VPS : la différence physique

| | Serveur dédié | VPS (Virtual Private Server) |
|---|---|---|
| Matériel | une machine physique entière, pour un seul client | une machine virtuelle sur un serveur physique partagé |
| Processeur, mémoire, disques | réservés : performances stables | vCores et disques partagés via l'hyperviseur : un voisin très actif peut ralentir la machine |
| Isolation | physique | logicielle (hyperviseur) |
| Panne matérielle | le serveur s'arrête jusqu'à son remplacement | la VM peut être redémarrée sur un autre hôte, selon l'offre |
| Prix d'entrée (cours) | 114,99 € par mois | 3,81 € par mois |
| Usage | charges lourdes ou constantes, exigences d'isolation | développement, recette, petites productions |

## 7. Scénarios détaillés

Les lettres sont celles de l'[ADR 0012](adr/0012-estimation-des-couts.md).

### A. Sur site (on-premise)

Le cours liste les coûts d'un hébergement local :
- le bâtiment ;
- la redondance de l'énergie et du réseau ;
- le matériel : baies, serveurs, cartes graphiques ;
- le refroidissement ;
- le personnel ;
- le système d'accès sécurisé.

Ils dépendent de la taille de la salle et de son tier. Si un hyperviseur existe déjà à côté
de l'ERP, le coût supplémentaire est faible : une VM de 8 Gio. S'il faut acheter un serveur,
il faut chiffrer avec l'entreprise l'achat amorti sur 3 à 5 ans, l'électricité et les
licences. Dans les deux cas, le coût principal est l'exploitation (§ 8), justement ce qui
manque à l'entreprise.

### B. Une machine virtuelle qui exécute le compose de prod

On déploie tel quel `docker-compose.prod.yml`.

| Poste | OVHcloud | AWS (pour comparer) |
|---|---|---|
| Machine | VPS-3 (12 Go : toute la pile, ELK et Airflow compris) : 10,40 € | `t3.large` (8 Gio) : 69 $ |
| Disque | 100 Go inclus | EBS gp3 de 50 Go : 5 $ |
| Sauvegardes | quotidienne incluse (dernières 24 h) | instantanés quotidiens gardés 7 jours : 1 $ |
| Liaison avec l'ERP | tunnel VPN installé sur le VPS (WireGuard) : 0 € et du temps d'exploitation | VPN site-à-site : 36 $ |
| **Total pour une machine** | **≈ 10 € par mois** | **≈ 110 $ par mois** |
| **Deux machines, pour la redondance** | **≈ 21 € par mois**, plus un répartiteur de charge à chiffrer | ≈ 190 $ par mois (un seul VPN), plus un load balancer |

- ➕ C'est le moins cher, et le compose de prod est déjà prêt.
- ➖ Une seule machine ne tient pas le SLO : il en faut deux, et un répartiteur de charge.
- ➖ L'entreprise exploite tout elle-même : système, Docker, sauvegardes. C'est précisément le
  risque identifié dans l'ADR 0004 : il n'y a plus d'administrateur.
- La même machine, en VPS-2 (8 Go, 7,21 € par mois), sert d'**environnement de recette**
  (décision 3 de l'ADR 0012).

### C. Serveurs dédiés OVHcloud

Deux serveurs Advance, à partir de 229,98 € par mois. La puissance est très supérieure au
besoin (4,5 Gio), et l'exploitation est la même que pour B. Ce scénario n'aurait de sens que
pour une charge beaucoup plus lourde, ou si l'isolation physique était exigée.

### D. Cible de l'ADR 0004 : AWS managé

| Poste | Dimensionnement | ≈ $/mois |
|---|---|---|
| API (ECS Fargate) | 2 tâches de 0,5 vCPU et 1 Go, en permanence, dans deux zones | 42 |
| Publisher et logisticien (Fargate) | 2 tâches de 0,25 vCPU et 0,5 Go | 21 |
| Entraînement (Fargate) | tâche ponctuelle de quelques minutes, déclenchée par EventBridge Scheduler | < 2 |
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

### E. OVHcloud managé

| Poste | Dimensionnement | € HT/mois |
|---|---|---|
| API | AI Deploy `ai1-1-cpu`, 2 réplicas | 48,18 |
| Base analytique | base managée en haute disponibilité : le cours donne PostgreSQL Production B3-8 ; l'offre MongoDB est à chiffrer | ≈ 325,58 |
| File, supervision, logs | un VPS-3 : RabbitMQ, Prometheus, Grafana, Jaeger, ELK | 10,40 |
| Entraînement | job à l'usage, quelques minutes par jour | < 2 |
| **Total** | | **≈ 385 € par mois, soit 4 600 € par an** |

La base managée fait 85 % du prix. Une offre plus petite que la gamme Production (un seul
nœud) diviserait ce poste, mais perdrait la haute disponibilité.

## 8. Le coût humain domine

| | A. Sur site | B. VPS | C. Dédiés | D. AWS managé | E. OVHcloud managé |
|---|---|---|---|---|---|
| Exploitation | 3 j/mois : système, matériel, réseau, sauvegardes hors site | 2 j/mois : correctifs du système et de Docker, sauvegardes, supervision | 2 j/mois | 0,5 j/mois : mises à jour de l'image, suivi des alertes | 0,5 j/mois |
| Coût humain annuel | 14 400 € | 9 600 € | 9 600 € | 2 400 € | 2 400 € |
| Infrastructure annuelle | à chiffrer | ≈ 250 € | à partir de 2 760 € | ≈ 3 350 à 3 700 € | ≈ 4 600 € |
| **Coût total annuel (TCO)** | **plus de 14 400 €** | **≈ 9 850 €** | **à partir de 12 360 €** | **≈ 5 750 à 6 100 €** | **≈ 7 000 €** |

L'infrastructure la moins chère (B) coûte au total environ 4 000 € de plus par an que les
services managés (D). **Le coût total favorise les services managés**, ce qui confirme
l'ADR 0004.

## 9. Développement, tests et CI/CD

| Poste | Coût |
|---|---|
| Développement et tests | 0 € : Docker en local (`docker-compose.test.yml`) |
| Recette | un VPS-2 OVHcloud : 7,21 € par mois |
| GitHub Actions | dans le quota gratuit d'un dépôt privé (2 000 minutes par mois sur le plan Free, à vérifier). Une exécution prend environ 2 minutes de bout en bout (mesuré sur GitHub, décembre 2026). Ses 5 jobs (tests sous Python 3.12, 3.13 et 3.14, pipeline de données, image Docker) facturent au plus une dizaine de minutes : environ 200 exécutions par mois restent gratuites. |
| Registre GHCR (image privée, 191 Mo compressés par version, mesuré) | dépend du plan GitHub et de la politique de facturation des paquets : à vérifier dans les réglages de facturation |

## 10. Coût par commande

Avec le scénario D (≈ 325 $ par mois) :

- **0,002 $ par commande** à 5 000 commandes par jour ;
- **0,0001 $ par commande** à 100 000 commandes par jour.

L'infrastructure est presque fixe : la croissance coûte surtout en logs et en stockage
MongoDB, qui restent faibles.

## 11. Leviers d'optimisation (FinOps)

1. **Capacité réservée pour ce qui tourne en continu, facturation à l'usage pour le reste** :
   l'API passe en engagement d'un an (Savings Plans, environ un tiers de remise, à vérifier)
   après trois mois stables ; l'entraînement reste à l'usage.
2. **Pas d'Airflow managé** : EventBridge Scheduler à la place de MWAA, le plus gros poste
   évitable.
3. **Pas de GPU** : le modèle n'en a pas besoin.
4. **Supervision** : ELK est le bloc le plus lourd. Un service de logs managé, ou les seuls
   logs du journal des accès, coûterait moins cher à faible volume.
5. **Processeurs ARM** (Graviton, Fargate ARM) : environ 20 % moins chers à taille égale. Il
   faut publier une image multi-architecture (`docker buildx`, `linux/arm64`).
6. **Logs** : niveau `INFO`, sondes non journalisées, durées de conservation de 30 jours et
   1 an (en place, [ADR 0013](adr/0013-donnees-personnelles.md)).
7. **Suivi** : une alerte de budget à 80 % de 400 $ par mois, et des étiquettes
   `projet=livraison-express` et `env=prod` pour attribuer les coûts.

## 12. Reste à faire

- [ ] Vérifier chaque prix AWS du § 4 dans AWS Pricing Calculator et joindre l'export de
  l'estimation.
- [ ] Demander le prix de l'offre MongoDB managée d'OVHcloud (scénario E).
- [ ] Vérifier le SLA et les certifications de la gamme VPS d'OVHcloud.
- [ ] Mesurer la mémoire d'Airflow (`docker stats`).
- [ ] Confirmer le temps d'exploitation estimé après trois mois de production.
