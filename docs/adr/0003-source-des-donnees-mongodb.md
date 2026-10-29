# ADR 0003 — Source des données d'entraînement : MongoDB (base analytique)

- **Statut** : Accepté (précise et remplace en partie l'ADR 0001)
- **Date** : 2026-10-29
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Code concerné** : `infrastructure/implementation/mongo_order_repository.py`,
  `infrastructure/order_repository_factory.py`, `domain/eligibility_rule.py`

## Contexte et problème

L'ADR 0001 prévoyait PostgreSQL comme source opérationnelle des commandes, sans que la
base existe encore. Elle existe maintenant, en **deux** exemplaires alimentés par l'ERP :

```text
ERP Pro 2015 <──temps réel──> PostgreSQL (production) ──ETL temps réel──> MongoDB (analytique)
```

Il faut choisir laquelle sert à **entraîner et réentraîner** le modèle, en lecture.

| | PostgreSQL | MongoDB |
|---|---|---|
| Rôle | base de **production** de l'ERP | base **analytique**, montée pour les Data Analysts |
| Âge des données | depuis 2015 | depuis 2023, historique antérieur non copié |
| Schéma | modifié en 2015, 2017, 2023 ; `weekend` et `preparation_time_min` nuls avant ces dates | stable, colonnes complètes sur la période |
| Entretien | aucun admin depuis 2023, jamais mise à jour | un alternant, bientôt en fin de contrat |
| Partage | utilisée aussi par une **autre application critique** | réservée aux services Data |
| Accès | utilisateur et mot de passe | aucun |

## Options envisagées

### Option A — Lire PostgreSQL

- ➕ Historique le plus long (2015-2022 en plus).
- ➖ **Risque pour la production** : des lectures lourdes d'entraînement peuvent ralentir
  l'ERP et l'application critique qui partage la base.
- ➖ Données anciennes incomplètes (valeurs nulles), schéma changeant : beaucoup de
  nettoyage, et un modèle entraîné sur des commandes de 2015 qui ne ressemblent plus à celles
  d'aujourd'hui (dérive).
- ➖ Base non maintenue : toute évolution du schéma casserait l'application sans prévenir.

### Option B — Lire MongoDB

- ➕ Conçue pour l'usage Data : **lire dessus ne peut pas casser la production**, et
  inversement une modification dans cette base ne modifie pas la production.
- ➕ Données récentes, **schéma stable et complet** : peu de nettoyage, représentatives du
  métier actuel.
- ➕ Intégration simple (`pymongo`, pas d'authentification), un document par commande qui
  correspond à `OrderEntity`.
- ➖ Historique limité à 2023 : moins de volume qu'avec PostgreSQL.
- ➖ Fraîcheur dépendante de l'ETL ; maintenance fragile (un alternant partant).

## Décision

**MongoDB**, via `MongoOrderRepository` (implémentation de `OrderRepository`).

Le critère déterminant est le **risque** : une application d'IA ne doit jamais lire en
direct la base de production d'un ERP. Les bonnes pratiques de l'intégration de données
vont dans ce sens (base analytique ou réplica de lecture, réservée aux services Data). La
perte d'historique est acceptable : un modèle de livraison doit refléter l'activité
récente, et 2023 jusqu'à aujourd'hui suffit largement à l'entraîner.

Le choix reste **réversible** grâce à `OrderRepository` : passer à PostgreSQL (ou à un
réplica PostgreSQL) revient à écrire une classe et à changer `ORDER_REPOSITORY_URL`, sans
toucher à l'entraînement ni à l'API.

### Le label `express_eligible`

Les commandes de l'ERP **ne contiennent pas la cible**. Elle est produite par
`domain/eligibility_rule.py` : un score métier (distance, préparation, poids, zone, météo,
stock, capacité du transporteur, type de client, week-end, heure) transformé en
probabilité, puis un tirage reproductible initialisé par `order_id`. Les coefficients
reprennent ceux du notebook, adaptés aux unités de l'ERP (capacité de 5 à 50 au lieu de
0 à 1, autres libellés de météo, de zone et de client).

**Limite assumée** : c'est un label de substitution. Le modèle apprend la règle, pas
l'issue réelle des livraisons. En production, on le remplacerait par le résultat constaté
(livraison express effectivement tenue ou non).

## Conséquences

**Positives**

- Aucune charge ni risque sur la base de production.
- Données homogènes, entraînement reproductible.
- `OrderRepository` reste le seul point de contact avec le stockage (inversion de dépendance).

**Négatives / coûts**

- Dépendance à l'ETL : si la synchronisation s'arrête, le modèle s'entraîne sur des données
  vieillissantes. Un contrôle de fraîcheur est à ajouter.
- Dépendance à une base maintenue par une seule personne : à documenter et à transférer.
- Label synthétique tant que l'issue réelle n'est pas collectée.

**Suivi**

- Contrôler la qualité des données avant l'entraînement (valeurs hors bornes, doublons).
- Surveiller la fraîcheur de la base (date de la dernière commande).
- Réentraînement orchestré par Airflow (`orchestrator/`), voir le README.
