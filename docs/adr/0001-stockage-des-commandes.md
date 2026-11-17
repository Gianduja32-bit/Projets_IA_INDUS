# ADR 0001 — Stockage des commandes

- **Statut** : Accepté — la source d'entraînement est précisée par l'[ADR 0006](0006-source-des-donnees-mongodb.md)
- **Date** : 2026-10-06
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Code concerné** : `src/livraison_express_lite/infrastructure/` (voir la note de mise à jour)

## Contexte et problème

L'application prédit l'éligibilité des commandes à la livraison express. Les
commandes interviennent à deux titres :

1. **Donnée d'entraînement** — un historique de commandes étiquetées
   (`express_eligible`) pour entraîner et réévaluer le modèle.
2. **Flux d'inférence** — les commandes entrantes à scorer, en **batch**
   (traitement planifié) comme en **temps réel** (une commande à la fois).

Aujourd'hui, les commandes sont générées synthétiquement par
`SyntheticDataSource` : rien n'est réellement persisté. Pour industrialiser la
collecte de données (séance 1) ainsi que les flux batch et temps réel
(séance 5), il faut décider **où et comment stocker les commandes**.

### Exigences

- **Intégrité** : `order_id` unique, types et bornes contrôlés (cohérent avec
  `FeatureSchema` et `DataValidator`).
- **Analytique** : extraction efficace de gros volumes pour constituer les jeux
  d'entraînement.
- **Opérationnel** : écriture/lecture unitaire à faible latence pour le temps réel.
- **Accessibilité** : utilisable par les traitements batch et le service d'inférence.
- **Portabilité dev → prod** : exécutable en local puis dans le cloud sans
  réécrire le code métier.

## Options envisagées

### Option A — Fichiers plats (CSV / Parquet) sur stockage objet

- ➕ Simple et peu coûteux ; Parquet (colonne, compressé) est idéal pour l'entraînement.
- ➕ Découplé du calcul, partitionnable et versionnable par date.
- ➖ Aucune garantie transactionnelle ni d'unicité (risque de doublons d'`order_id`).
- ➖ Inadapté à l'accès unitaire temps réel (latence, pas d'index).

### Option B — Base de données relationnelle (PostgreSQL)

- ➕ Intégrité forte (clé primaire, contraintes, types) alignée sur nos règles de validation.
- ➕ Excellente pour l'opérationnel (écriture/lecture unitaire temps réel).
- ➕ SQL pour extraire et agréger les jeux d'entraînement.
- ➖ Moins performante que le stockage colonne sur de très gros volumes analytiques.
- ➖ Service à administrer.

### Option C — NoSQL documentaire (MongoDB / DynamoDB)

- ➕ Schéma souple, montée en charge horizontale.
- ➖ La souplesse de schéma entre en tension avec notre besoin de schéma **stable et validé**.
- ➖ Agrégations analytiques moins naturelles.

### Option D — Entrepôt de données (BigQuery / Snowflake)

- ➕ Analytique à très grande échelle.
- ➖ Surdimensionné et coûteux pour l'opérationnel et le temps réel à ce stade.

## Décision

Architecture **hybride** :

- **PostgreSQL** comme source de vérité **opérationnelle** des commandes
  (intégrité, `order_id` unique, accès unitaire temps réel).
- **Parquet sur stockage objet** (S3 / GCS en prod, **MinIO** en local) pour les
  **jeux d'entraînement**, exportés et partitionnés par date depuis PostgreSQL.

Le code reste découplé grâce au patron **Strategy** déjà en place : on ajoutera
`PostgresOrderSource` et `ParquetOrderSource` implémentant l'interface
`DataSource`, **sans modifier** le pipeline. `SyntheticDataSource` est conservée
pour les tests et la démonstration.

En local (dev), on peut n'utiliser que PostgreSQL (ou SQLite) pour simplifier ;
la bascule vers le duo PostgreSQL + objet se fait en prod via la configuration.

## Conséquences

**Positives**

- Intégrité et validation renforcées côté opérationnel ; analytique efficace
  côté entraînement.
- Transition dev → prod fluide : seuls les URI/implémentations de `DataSource`
  changent, pas le code métier.

**Négatives / coûts**

- Deux systèmes à exploiter (BDD + stockage objet) et un job d'export
  BDD → Parquet à maintenir.
- Fraîcheur des jeux d'entraînement dépendante de la fréquence d'export.

**Suivi**

- Implémenter les `DataSource` concrètes (`PostgresOrderSource`, `ParquetOrderSource`).
- Définir le job d'export et sa planification.
- Voir l'ADR 0002 pour le stockage des artefacts de modèles.

## Note de mise à jour (2026-11-17)

Le package `express_delivery` a été remplacé par `livraison_express_lite` (correction du
cours). La décision ne change pas ; seuls les noms du code ont changé :

| Nom dans cet ADR | Équivalent actuel |
|---|---|
| `DataSource` (patron Strategy) | `OrderRepository` (`infrastructure/order_repository.py`) |
| `SyntheticDataSource` | `InMemoryOrderRepository` + `order_generator.py` |
| `FeatureSchema` | `core/learning/order_feature.py` (`FEATURE_COLUMNS`) |
| `DataValidator` | pas d'équivalent pour l'instant |
| `PostgresOrderSource` | non implémenté : l'[ADR 0006](0006-source-des-donnees-mongodb.md) a retenu MongoDB (`MongoOrderRepository`) |

