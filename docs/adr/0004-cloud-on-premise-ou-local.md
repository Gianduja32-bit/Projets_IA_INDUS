# ADR 0004 — Cloud, on-premise ou local ?

- **Statut** : Accepté, chiffré par [ADR 0012](0012-estimation-des-couts.md)
- **Date** : 2026-11-17
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Code concerné** : `docker-compose.test.yml`, `docker-compose.prod.yml`

## Contexte et problème

L'application est livrée sous forme d'image Docker ([ADR 0003](0003-plateforme-de-deploiement.md)).
Il faut décider **où** elle s'exécute.

Ce que l'on sait de l'entreprise :

- L'ERP, sa base de production PostgreSQL et la base analytique MongoDB sont hébergés **dans
  l'entreprise** (on-premise).
- Il n'y a **plus d'administrateur** de base de données depuis 2023, et la base MongoDB est
  maintenue par un alternant bientôt en fin de contrat. La capacité d'exploitation interne est
  donc faible.
- L'API est appelée par les systèmes internes, en temps réel ; le réentraînement est
  périodique.
- Les données sont des commandes de l'entreprise : elles doivent rester dans l'Union
  européenne (RGPD).

### Exigences

- Disponibilité de l'API, sans dépendre de la présence d'un administrateur.
- Sauvegardes, mises à jour de sécurité et supervision assurées.
- Un load balancer pour déployer sans interruption ([ADR 0005](0005-strategie-de-deploiement.md)).
- Données hébergées dans l'UE.
- Un environnement de test rapide et gratuit pour les développeurs.

## Options envisagées

### Option A — Local (poste du développeur)

- ➕ Gratuit, immédiat, idéal pour développer et tester (`docker-compose.test.yml`).
- ➖ Aucune disponibilité ni sauvegarde : **inacceptable pour la prod**.

### Option B — On-premise (serveur de l'entreprise, à côté des bases)

- ➕ Les données ne quittent pas l'entreprise ; latence minimale vers MongoDB.
- ➕ Pas de coût d'abonnement si un serveur est disponible.
- ➖ Tout repose sur l'équipe interne : sécurité, sauvegardes, mises à jour, supervision.
  C'est précisément ce qui manque (administrateur parti, alternant sur le départ).
- ➖ Pas de load balancer ni d'élasticité sans investissement matériel.

### Option C — Cloud public avec services managés

- ➕ Le fournisseur assure le matériel, les correctifs, les sauvegardes et la supervision des
  services managés : compense le manque d'administrateurs.
- ➕ Load balancer, secrets, logs et mise à l'échelle disponibles à la demande.
- ➕ Région européenne disponible (Paris).
- ➖ Coût récurrent et dépendance au fournisseur.
- ➖ Les données doivent être répliquées vers le cloud (l'ETL existant PostgreSQL → MongoDB
  peut écrire vers la base cloud), à travers une liaison réseau sécurisée.

## Décision

**Cloud pour la production, local pour le développement et les tests.**

- **Local** : `docker-compose.test.yml` sur le poste des développeurs et en CI.
- **Production : cloud AWS, région Paris (`eu-west-3`)**, avec des services managés.
  - Avec la configuration Compose (`docker-compose.prod.yml`), la prod reste aussi
    déployable sur un serveur on-premise en attendant la migration.
- La base de production PostgreSQL **reste on-premise** : elle appartient à l'ERP et sert
  aussi une autre application critique, elle sort du périmètre du projet.

Le critère déterminant est **l'exploitation** : sans administrateur, une infrastructure
on-premise non entretenue est le premier risque de sécurité et de disponibilité.

### Services cloud retenus

| Besoin | Service | Remarque |
|---|---|---|
| Exécuter l'API (conteneur) | **Amazon ECS sur Fargate** | conteneurs sans serveur à administrer ; même image que GHCR |
| Répartir le trafic, HTTPS | **Application Load Balancer** | bascule Blue/Green, health check `/health/ready` |
| Base analytique | **MongoDB Atlas** (sur AWS, Paris) | MongoDB managée ; remplace la base de l'alternant |
| Artefacts de modèles | **Amazon S3** | artifact store MLflow ([ADR 0002](0002-stockage-des-artefacts-de-modeles.md)) |
| Métadonnées MLflow | **Amazon RDS for PostgreSQL** | backend store MLflow |
| Orchestration | **Amazon MWAA** (Airflow managé) | le DAG `retrain_livraison_express` est réutilisé tel quel |
| Secrets | **AWS Secrets Manager** | URI MongoDB, clés d'API, rotation |
| Réseau | **VPC privé + VPN site-à-site** | liaison avec l'on-premise pour l'ETL ; security groups = pare-feu |
| Logs et alertes | **Amazon CloudWatch** | logs des conteneurs, alertes sur `/health/ready` |

Le code est conçu pour cette bascule : seules les variables d'environnement changent
(`ORDER_REPOSITORY_URL`, `MODEL_PATH`…), sauf pour le stockage du modèle (voir ci-dessous).

## Conséquences

**Positives**

- L'exploitation (correctifs, sauvegardes, supervision) ne dépend plus d'une seule personne.
- Load balancer et secrets managés : la stratégie Blue/Green et les clés d'API deviennent
  simples à mettre en place.
- Les développeurs gardent un environnement local complet et gratuit.

**Négatives / coûts**

- Coût mensuel à budgéter et à surveiller (alertes de facturation).
- Une liaison réseau sécurisée entre l'entreprise et le cloud est à mettre en place.
- Dépendance à AWS, limitée par l'usage de conteneurs standards et d'Airflow.

**Suivi**

- Remplacer le volume partagé `/data` par S3 : implémenter un `ModelRepository` S3 ou MLflow.
- Rediriger l'ETL PostgreSQL → MongoDB vers MongoDB Atlas.
- Écrire l'infrastructure en code (Terraform) au moment de la migration.
