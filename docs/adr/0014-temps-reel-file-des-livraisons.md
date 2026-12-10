# ADR 0014 — Temps réel : file des livraisons du jour et interface du logisticien

- **Statut** : Accepté, complété par [ADR 0013](0013-donnees-personnelles.md) (durée de vie
  des messages)
- **Date** : 2026-12-09
- **Numéro** : 0012 jusqu'à la version 0.3.x. Renuméroté 0014 le 2026-12-10 pour suivre la
  numérotation du cours 8, qui réserve 0012 aux coûts et 0013 aux données personnelles. Le
  contenu n'a pas changé.
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Code concerné** : `streaming/` (publisher, broker, logisticien), `docker-compose.prod.yml`
  (profil `streaming`), `monitoring/prometheus/` (groupe d'alertes `temps-reel`)

## Contexte et problème

Le logisticien prépare dans la journée les livraisons des commandes qui arrivent. Il veut :

- voir chaque nouvelle commande **en quelques secondes**, sans recharger sa page ;
- être **notifié quand une commande est express**, pour la préparer en priorité.

« Express » est la décision du modèle (`POST /predict`). Le flux ne doit perdre aucune
commande si l'interface, le broker ou l'API redémarrent. Il doit aussi absorber les pics de
l'ERP sans saturer l'écran du logisticien.

## Options envisagées

### Transport des commandes

| Option | Pour | Contre |
|---|---|---|
| A. La page interroge la base toutes les N secondes | aucun composant en plus | couplage fort de l'interface à la base, charge proportionnelle au nombre d'écrans, pas de tampon |
| **B. File RabbitMQ (AMQP)** | découplage producteur / consommateur, tampon durable, acquittements, outil du cours 6 | un service de plus à opérer |
| C. Kafka (journal distribué) | très haut débit, relecture de l'historique | surdimensionné pour quelques commandes par seconde, plus lourd à opérer |
| D. Redis Pub/Sub | très simple | aucun stockage : un abonné absent perd les messages |

### Type de file RabbitMQ

| Option | Pour | Contre |
|---|---|---|
| File classique | légère | non répliquée, à éviter pour des données importantes |
| **File quorum** (`x-queue-type: quorum`) | durable et répliquée (Raft), limite de redélivrance contre les messages toxiques | un peu plus de disque |
| Stream | relecture, très haut débit | inutile ici : chaque livraison n'est traitée qu'une fois |

### Notification du navigateur

| Option | Pour | Contre |
|---|---|---|
| Interrogation périodique (polling) | simple | délai et requêtes inutiles |
| WebSocket | bidirectionnel | protocole à part, inutile car seul le serveur parle |
| **Server-Sent Events (SSE)** | HTTP simple, reconnexion automatique du navigateur, sens serveur → page | unidirectionnel (suffisant ici) |

## Décision

**RabbitMQ (B), une file quorum durable `livraisons_du_jour`, une prédiction faite par le
producteur, et une interface web qui reçoit les livraisons par SSE.**

```mermaid
flowchart LR
    ERP[ERP simulé] -->|commandes| M[(MongoDB)]
    M -->|nouvelles commandes du jour| P[publisher]
    P -->|POST /predict + clé d'API| A[API de prédiction]
    P -->|message persistant, confirmé| Q[[RabbitMQ<br/>file quorum livraisons_du_jour]]
    Q -->|ack manuel| L[interface du logisticien]
    L -->|SSE : livraison, préparée| N[navigateur<br/>tableau + notifications express]
```

### Rôles

- **Publisher** (`publish-orders`) lit les commandes du jour postérieures à la dernière
  publiée. Il demande la prédiction à l'API, puis publie un message par commande.
  - L'ERP du cours n'émet pas d'événement : le publisher lit donc MongoDB, par l'identifiant
    séquentiel des commandes (`ERP-00000001`…).
  - Il appelle l'API sur le réseau interne, sans passer par la limitation de débit du proxy,
    mais avec sa propre clé d'API (rôle `user`, ADR 0007).
- **Message** (`DeliveryMessage`, `schema_version: 1`) : la commande réduite à ce qu'il faut
  pour préparer le colis, plus la décision, la probabilité et la version du modèle.
  - Minimisation des données : le message ne contient ni la météo, ni le stock, ni la
    capacité du transporteur.
  - Un consommateur ignore les champs qu'il ne connaît pas, donc le schéma peut évoluer.
- **Logisticien** (`logistician`) : un thread consomme la file et une page web affiche le
  tableau en direct.
  - Les lignes express sont mises en évidence.
  - Une notification (bandeau, et notification du système si le logisticien l'a autorisée)
    signale chaque commande express. Les notifications sont regroupées toutes les 2 s pour
    ne pas noyer l'écran lors d'un pic.
  - Le bouton « Marquer préparée » met à jour toutes les pages ouvertes.

### Garanties : livraison « au moins une fois », affichage sans doublon

| Mécanisme | Effet |
|---|---|
| File quorum durable + messages persistants | les messages survivent au redémarrage de RabbitMQ |
| Confirmations de publication (publisher confirms) | le publisher sait que le broker a bien pris le message |
| Checkpoint (fichier, volume `publisher_state`) avancé **après** confirmation | un redémarrage du publisher reprend à la commande suivante, sans trou |
| Acquittement manuel **après** inscription au tableau | un arrêt de l'interface avant l'ack fait redélivrer le message |
| Tableau indexé par `order_id` | une commande redélivrée ou republiée n'apparaît qu'une fois |
| `prefetch_count = 50` | au plus 50 messages en transit vers l'interface |

| Panne | Comportement |
|---|---|
| API arrêtée ou sans modèle | le publisher réessaie (attente doublée jusqu'à 60 s). Les commandes attendent dans MongoDB, rien n'est publié sans prédiction |
| Commande incomplète (422) | publiée sans prédiction (« Non prédite ») : elle reste à préparer |
| RabbitMQ redémarre | les messages en file sont conservés. Publisher et logisticien se reconnectent seuls |
| Interface du logisticien arrêtée | les messages s'accumulent dans la file (alertes `LogisticienDeconnecte`, `FileLivraisonsEngorgee`), puis sont rattrapés au redémarrage |
| Message illisible | rejeté sans remise en file, sinon il bouclerait (`logistician_messages_rejected_total`) |

### Sécurité (ADR 0007)

- Compte RabbitMQ dédié, créé par un secret (`rabbitmq.conf`). L'utilisateur `guest` n'existe
  pas.
- Les clients reçoivent l'URL AMQP par le secret `rabbitmq_url`, et le publisher sa clé d'API
  par le secret `prediction_api_key`.
- L'interface du logisticien et l'administration RabbitMQ sont liées à `127.0.0.1`. AMQP n'est
  joignable que sur le réseau Docker.
- La page affiche les données avec `textContent`, jamais `innerHTML`. Un champ de commande ne
  peut donc pas injecter de script.

### Supervision (ADR 0008 à 0010)

- **Métriques :**
  - RabbitMQ (`/metrics/per-object`) : messages en attente et non acquittés, consommateurs ;
  - logisticien : livraisons reçues (express ou non), à préparer, délai de bout en bout
    (publication → écran), doublons, rejets ;
  - le tableau de bord Grafana leur consacre une rangée « Temps réel ».
- **Alertes `temps-reel` :**
  - `LogisticienDeconnecte` : aucun consommateur pendant 2 min ;
  - `FileLivraisonsEngorgee` : plus de 500 messages en attente pendant 5 min ;
  - `DelaiTempsReelEleve` : p95 du délai au-delà de 5 s.
- **Traces :** le contexte W3C circule dans l'en-tête HTTP vers l'API, puis dans les en-têtes
  AMQP du message. Une seule trace Jaeger montre donc `livraison.publier` (publisher) →
  `POST /predict` → `model.predict` (API) → `livraison.recevoir` (logisticien).

### Résultats mesurés (Docker, poste de développement)

- **Rattrapage :** 15 900 commandes du jour en 83,5 s, soit environ 190 commandes/s. Chaque
  commande compte une prédiction, une publication confirmée et l'écriture du checkpoint.
- **Délai de bout en bout :** environ 1 ms en moyenne entre la publication et l'arrivée chez
  le logisticien.
- **Résilience :**
  - logisticien arrêté : les messages s'accumulent (8, puis 18) ;
  - redémarrage de RabbitMQ : les messages en attente sont conservés ;
  - le publisher se reconnecte seul ;
  - au redémarrage du logisticien, la file est vidée.

## Conséquences

**Positives**

- Le logisticien voit les commandes du jour en direct et repère les express sans chercher.
- Producteur et consommateur sont découplés : chacun peut redémarrer, être mis à jour ou
  tomber en panne sans perte.
- Le flux est observable de bout en bout : métriques, alertes et une trace unique par commande.

**Négatives / coûts**

- Le tableau vit en mémoire : un redémarrage de l'interface le vide, y compris l'état
  « préparée ». Les commandes encore en file sont redélivrées.
- Le publisher lit MongoDB toutes les 2 s : c'est le délai minimal d'apparition d'une
  commande. Il remplace un événement que l'ERP devrait émettre lui-même.
- Le modèle juge 55 à 60 % des commandes éligibles à l'express. La notification est donc
  fréquente : c'est le regroupement qui la rend supportable. Il faudra peut-être un seuil plus
  haut pour le logisticien que pour l'ERP.
- Il n'y a qu'un consommateur et pas d'authentification sur l'interface (accès local).

**Suivi**

- Faire publier l'événement « commande créée » par l'ERP (pattern *outbox*), ou utiliser les
  *change streams* MongoDB (ce qui demande un replica set) à la place de la lecture périodique.
- Garder l'état « préparée » dans une base pour qu'il survive aux redémarrages.
- Ajouter une file de rejets (*dead-letter exchange*) pour analyser les messages illisibles.
- Gérer plusieurs entrepôts avec une file par zone de livraison et plusieurs consommateurs.
- Authentifier le logisticien (SSO de l'entreprise) avant toute exposition hors du poste.
- Migrer vers `pika.Connection` (thread-safe, pika 1.5). `BlockingConnection`, l'API du
  cours, est dépréciée et sera supprimée en pika 2.0 : la dépendance est épinglée `<2`
  d'ici là.
