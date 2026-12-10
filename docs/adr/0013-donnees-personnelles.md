# ADR 0013 — Données personnelles : identification et prise en compte dans l'architecture

- **Statut** : Accepté
- **Date** : 2026-12-10
- **Décideurs** : équipe projet `eligibilite-livraison-express`, à valider par le DPO
- **Cours** : 8 (RGPD et coûts)
- **Complète** : [ADR 0006](0006-source-des-donnees-mongodb.md) (source des données),
  [ADR 0007](0007-securite-acces-et-secrets.md) (accès), [ADR 0010](0010-monitoring-logs.md)
  (logs), [ADR 0014](0014-temps-reel-file-des-livraisons.md) (file temps réel)
- **Code concerné** : `infrastructure/implementation/mongo_order_repository.py` (projection),
  `core/learning/order_feature.py`, `streaming/messages.py`, `streaming/broker.py` (durée de
  vie des messages), `streaming/static/logistician.html` (contact du DPO),
  `monitoring/logstash/pipeline/`, `docker-compose.prod.yml` (`elasticsearch-setup`),
  `deploy/mongo/init-users.js`
- **Détail** : [docs/rgpd.md](../rgpd.md) (base légale, droits, AIPD, registre, procédure de
  violation)

## Contexte et problème

> « La technologie change, la loi aussi ! Un outil non mis à jour ou une donnée mal traitée
> engage la responsabilité de l'entreprise. » (cours 8)

Le RGPD est un règlement de l'Union européenne ; en France, la **CNIL** veille à son
application. L'**ANSSI** donne les règles de cybersécurité. Le règlement européen sur l'IA
(AI Act) encadre les produits qui contiennent de l'IA. Des certifications attestent le niveau
d'un hébergeur : **HDS** pour les données de santé, **ISO 27001** pour la sécurité de
l'information.

Une **donnée personnelle** permet d'identifier une personne physique :
- **directement** : nom, adresse, téléphone, e-mail, numéro de sécurité sociale, plaque
  d'immatriculation, photo ou voix ;
- **indirectement** : une donnée pseudonymisée reste une donnée personnelle tant que
  quelqu'un peut refaire le lien avec la personne (considérant 26 du RGPD).

**La nature de la donnée définit l'infrastructure** : l'hébergement, les accès et la durée de
conservation en découlent. Il faut donc d'abord classer chaque donnée du projet, puis décider
où et comment l'architecture la protège.

### Qui a la responsabilité ?

| Rôle | Qui, dans ce projet | Ce qu'il fait |
|---|---|---|
| Responsable de traitement | l'entreprise qui vend et livre (sa direction) | définit la finalité et les moyens |
| Sous-traitants | hébergeur cloud ([ADR 0012](0012-estimation-des-couts.md)), MongoDB Atlas | exécutent dans le cadre du contrat (article 28) |
| Délégué à la protection des données (DPO) | désigné par l'entreprise | alerte, conseille et documente |
| Équipe data (nous) | l'équipe du projet | construit, sécurise, trace et conserve : **cet ADR** |

### Cartographie : chaque donnée et sa classe

Les quatre classes du cours : personnelle, santé, confidentielle, publique.

| Donnée | Où elle passe | Classe |
|---|---|---|
| Identité du client : nom, adresse, e-mail, téléphone | ERP seulement (base de production) | personnelle **directe** : n'entre jamais dans le projet |
| `order_id` | MongoDB, file, interface, logs, traces | personnelle **pseudonymisée** : l'ERP sait la rattacher au client |
| Date, heure, zone (3 valeurs), distance, montant, poids, temps de préparation, type de client | MongoDB, file (en partie), interface | personnelle pseudonymisée, car rattachée à `order_id` |
| Stock, capacité du transporteur, météo | MongoDB | logistique, non personnelle |
| Prédiction : express, probabilité, version du modèle | file, interface, traces | personnelle **dérivée** |
| Adresse IP de l'appelant | journal des accès (Elasticsearch, logs de nginx) | personnelle : ici l'IP d'un serveur interne, mais une IP de poste de travail identifierait un salarié |
| Clés d'API, mots de passe | `secrets/`, secrets Docker | **confidentielle** (sécurité), pas personnelle |
| Modèle, fiche du modèle, métriques | volume `/data`, MLflow, Prometheus | confidentielle (savoir-faire de l'entreprise), sans aucune commande |
| Code, image Docker | GitHub et GHCR, privés | confidentielle |
| Données de santé, données sensibles (article 9) | aucune | — |
| Données publiques | aucune | — |

**Conséquence sur l'infrastructure** (cours 8) :

- **Données personnelles** : hébergement sécurisé et certifié, au mieux **ISO 27001**, dans
  l'UE. Pseudonymisation ou anonymisation dès que possible. Accès authentifié : chacun ne voit
  que les données dont il a besoin.
- **Pas de données de santé** : la certification HDS n'est pas nécessaire. Elle le
  deviendrait si l'entreprise livrait par exemple des médicaments sur ordonnance : hébergement
  HDS dans l'UE, accès physique biométrique et journalisé.
- **Données confidentielles** : protégées comme des secrets ([ADR 0007](0007-securite-acces-et-secrets.md)).
  Le niveau le plus haut du cours (centre de données surveillé, accès physique à plusieurs
  facteurs, serveurs isolés d'Internet) vise des données d'État : ce n'est pas notre cas.

## Options envisagées

### Où retirer les données personnelles ?

| Option | Pour | Contre |
|---|---|---|
| A. Copier toute la commande, identité comprise, et filtrer à l'usage | toutes les analyses restent possibles | contraire à la minimisation (article 5.1.c) ; une fuite exposerait des identités |
| **B. Pseudonymiser à la source : seuls `order_id` et les champs utiles quittent l'ERP** | aucune identité dans le projet ; les droits des personnes restent applicables par l'ERP | `order_id` reste une donnée personnelle : sécurité et durées de conservation s'appliquent quand même |
| C. Anonymiser complètement (supprimer `order_id`) | hors RGPD si l'anonymisation est irréversible | impossible : le logisticien doit savoir quelle commande préparer, et l'effacement d'une commande dans l'ERP doit pouvoir se propager |

### Comment limiter la durée de conservation ?

| Option | Pour | Contre |
|---|---|---|
| A. Tout garder | rien à faire | contraire à la limitation de la conservation (article 5.1.e) |
| B. Purges manuelles | simple à décrire | dépend d'une personne : l'entreprise n'a plus d'administrateur ([ADR 0004](0004-cloud-on-premise-ou-local.md)) |
| **C. Durées appliquées par les outils** (cycle de vie Elasticsearch, durée de vie RabbitMQ, rotation) | automatique et vérifiable | à configurer pour chaque stockage |

### Comment segmenter les accès ?

Les trois modèles du cours :

| Option | Principe | Ici |
|---|---|---|
| Par rôle (*role-based*) | un rôle par groupe, les droits vont au groupe | rôles `user` et `admin` de l'API, rôles MongoDB |
| **Par identifiant et par rôle** (*login-based*) | un accès nommé par client | **retenu en plus du rôle** : une clé par client (`erp`, `publisher`, `admin`), révocable seule et nommée dans chaque refus |
| Par attribut (*attribute-based*) | accès si un attribut correspond, par exemple l'entrepôt du logisticien et celui de la commande | inutile aujourd'hui avec un seul entrepôt ; à prévoir s'il y en a plusieurs |

## Décision

**Pseudonymiser à la source, retirer à chaque étape ce qui n'est pas utile, faire appliquer
les durées de conservation par les outils, et donner à chacun le moindre privilège.**

### 1. Retirer les données personnelles avant le traitement

Le cours le résume ainsi : « avant traitement, on retire les colonnes liées aux données
personnelles, puis on fait les calculs ». Le projet le fait à chaque étape :

1. **Extraction** : l'ETL ne copie de l'ERP que les champs de la commande, jamais l'identité
   du client ([ADR 0006](0006-source-des-donnees-mongodb.md)).
2. **Lecture** : `MongoOrderRepository` ne lit que les champs de `OrderEntity` (projection
   MongoDB). Si l'ERP ajoutait un nom ou une adresse à ses documents, l'application ne le
   chargerait jamais.
3. **Modèle** : le contrat des variables (`FEATURE_COLUMNS`) exclut `order_id` et
   `order_date`. Une régression logistique ne garde que des coefficients : aucune commande
   n'est mémorisée dans le modèle.
4. **Temps réel** : le message de la file ne porte que ce qui sert à préparer le colis
   (ni météo, ni stock, ni capacité du transporteur).
5. **Développement et CI** : uniquement des commandes synthétiques générées par le simulateur
   d'ERP. Aucune donnée réelle ne sort de la production.

### 2. Masquage : des agrégats pour le pilotage

Celui qui pilote reçoit des **agrégats**, pas le détail des commandes. Les métriques
Prometheus et les tableaux Grafana ne contiennent ni `order_id` ni adresse IP : seulement des
compteurs, des taux et des distributions.

### 3. Segmentation des accès et moindre privilège

« On ne donne accès aux données que si c'est nécessaire. » Le cours ajoute : même un·e PDG
ne doit pas tout voir, car c'est le compte le plus visé par les attaques.

- **Par métier** : le projet ne traite que des données logistiques. Il ne reçoit ni données
  comptables ni identité des clients. Le logisticien ne voit que ce qui sert à préparer.
- **Bases séparées** (séparation logique) : base de production de l'ERP (PostgreSQL, sur
  site), base analytique `livraison_express` (MongoDB), métadonnées MLflow et Airflow à part.
- **Comptes** : `erp_writer` écrit les commandes, `app_reader` ne peut que les lire, l'API ne
  se connecte pas à la base ([ADR 0007](0007-securite-acces-et-secrets.md)). Aucun compte
  applicatif n'a tous les droits ; le compte `root` de MongoDB sert seulement à
  l'administration.
- **API** : une clé par client et un rôle par clé. Le rôle `admin` ne donne pas plus de
  données : il ouvre seulement la fiche du modèle.
- **Interfaces d'administration** (Airflow, Prometheus, Grafana, Kibana, Jaeger, MLflow,
  RabbitMQ) liées à `127.0.0.1`.

**Matrice RACI des accès** (R : réalise, A : approuve et rend compte, C : consulté,
I : informé) :

| Activité | Direction | DPO | Équipe data | Exploitation | Logistique |
|---|---|---|---|---|---|
| Fixer finalités, base légale et durées de conservation | A | R | C | I | — |
| Copier les commandes de l'ERP vers MongoDB (ETL) | I | C | C | A, R | — |
| Entraîner, contrôler et publier un modèle | I | — | A, R | I | I |
| Préparer les livraisons du jour (interface) | — | — | I | C | A, R |
| Consulter logs et traces lors d'un incident | — | I | R | A | — |
| Créer, faire tourner et révoquer les clés d'API | — | — | C | A, R | — |
| Répondre à une demande d'accès ou d'effacement | A | R | C | C | — |
| Gérer une violation de données | A | R | R | R | I |

### 4. Durées de conservation appliquées par les outils

| Stockage | Durée | Mécanisme | État |
|---|---|---|---|
| File RabbitMQ `livraisons_du_jour` | **24 h** par message non lu | propriété `expiration` de chaque message (`DELIVERY_MESSAGE_TTL_HOURS`) | ✅ |
| Tableau du logisticien | les 2 000 dernières livraisons | en mémoire, vidé au redémarrage | ✅ |
| Logs techniques (Elasticsearch) | **30 jours** | politique de cycle de vie `livraison-logs-30j` | ✅ |
| Journal des accès : requêtes avec IP, refus d'authentification | **1 an** : la CNIL recommande de 6 mois à 1 an pour les journaux de sécurité | index mensuels `livraison-logs-acces-*`, politique `livraison-acces-1an` | ✅ |
| Fichiers de logs, logs des conteneurs | 40 Mo par service, 30 Mo par conteneur | rotation par taille | ✅ |
| Métriques Prometheus | 15 jours | rétention par défaut ; agrégats sans donnée personnelle | ✅ |
| Traces Jaeger | jusqu'au redémarrage | en mémoire ; stockage persistant avec 7 jours de rétention au passage en production | 🔜 |
| Base analytique MongoDB | fixée par l'entreprise, propriétaire des données | l'effacement dans l'ERP se propage par l'ETL ; fenêtre d'entraînement glissante à décider | 🔜 |
| Modèle, MLflow | jusqu'au remplacement | aucune donnée personnelle | ✅ |

Les politiques de cycle de vie sont posées par le service `elasticsearch-setup` du profil
`logs`. Logstash attend qu'il ait fini avant d'écrire.

### 5. Hébergement et contrats

- Pas de données de santé, donc pas d'HDS. Hébergeur dans l'UE, **certifié ISO 27001**, avec
  un contrat de sous-traitance (article 28).
- Le contrat avec l'hébergeur fixe la **disponibilité** (SLA), la **redondance** et la
  **localisation** des données. Le choix et son coût sont dans
  l'[ADR 0012](0012-estimation-des-couts.md).

### 6. Information des personnes et contact du DPO

- **Politique de conservation** : le tableau du § 4 dit pourquoi et combien de temps chaque
  donnée est gardée. La politique de confidentialité de l'entreprise doit mentionner qu'un
  algorithme estime l'éligibilité de la commande à l'express (article 13).
- **Contact du DPO en bas de page** : l'interface du logisticien l'affiche, et la
  documentation de l'API le donne (`DPO_EMAIL`).

### 7. Violation de données : qui fait quoi

1. **L'équipe data ou l'exploitation détecte** la violation : alerte d'échecs
   d'authentification, logs, signalement. Elle la **contient** : révocation de la clé,
   changement des secrets, isolement du service.
2. Elle **prévient le DPO sans attendre**. Un sous-traitant prévient le responsable de
   traitement dans les meilleurs délais (article 33.2).
3. **Le DPO évalue le risque** pour les personnes et **inscrit la violation dans le
   registre**, même si elle ne présente pas de risque (article 33.5).
4. **La direction notifie la CNIL dans les 72 heures**, sauf si la violation ne présente
   aucun risque (article 33).
5. Si le risque est **élevé**, elle informe aussi les personnes concernées (article 34).

La procédure détaillée est dans [docs/rgpd.md](../rgpd.md).

## Conséquences

**Positives**

- Aucune identité de client n'entre dans le projet. Une fuite de la base analytique
  n'exposerait que des commandes pseudonymisées.
- Les durées de conservation ne dépendent de personne : Elasticsearch et RabbitMQ suppriment
  eux-mêmes les données.
- Chaque accès est nommé (une clé par client) et limité au besoin.

**Négatives / coûts**

- `order_id` reste une donnée personnelle : sécurité, durées et droits s'appliquent quand
  même.
- Le journal des accès est gardé un an : environ 0,8 Go par an à 5 000 commandes par jour.
- Un index mensuel est supprimé un an après sa création : ses dernières lignes ont alors 11
  mois. La durée réelle est donc de 11 à 12 mois, dans la fourchette de la CNIL.

**Suivi**

- Fenêtre glissante pour l'entraînement (par exemple 3 ans), à décider avec l'entreprise.
- Rétention de 7 jours pour les traces au passage en production.
- Suivi du taux d'express par zone de livraison (équité, voir [docs/rgpd.md](../rgpd.md)).
- Faire valider par le DPO la base légale, l'analyse de l'article 22 et la décision sur
  l'analyse d'impact (AIPD).
- Au passage en production : TLS et utilisateurs pour Elasticsearch, HTTPS de bout en bout.
