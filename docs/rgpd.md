# Conformité : RGPD et règlement européen sur l'IA

> **Brouillon, à compléter après le cours du 10/12 (RGPD et coûts).**
> Ce document applique les principes du RGPD au projet tel qu'il est le 9 décembre 2026.
> Les qualifications juridiques (base légale, article 22, analyse d'impact) sont des
> propositions à valider avec le délégué à la protection des données (DPO) de l'entreprise.

## 1. Le traitement

**Finalité** : prédire si une commande peut être livrée en express, et prévenir le
logisticien en temps réel des commandes express à préparer.

| Rôle | Qui |
|---|---|
| Responsable de traitement | l'entreprise qui exploite l'ERP et vend les produits |
| Personnes concernées | les clients particuliers (`customer_type = individual`). Les clients professionnels sont des personnes morales, hors RGPD, sauf les entrepreneurs individuels. |
| Utilisateurs | les logisticiens (salariés). L'interface n'a pas de compte et ne journalise pas leurs accès. |
| Sous-traitants (cible de l'[ADR 0004](adr/0004-cloud-on-premise-ou-local.md)) | AWS (région Paris), MongoDB Inc. (Atlas, hébergé sur AWS Paris) |
| Hors périmètre des données | GitHub : il n'héberge que le code et l'image Docker. Aucune commande réelle n'y passe : la CI travaille sur des commandes générées par le simulateur ERP, et l'image ne contient ni modèle ni données. |

## 2. Inventaire des données

### Les commandes

Aucune donnée **directement** identifiante : ni nom, ni adresse, ni e-mail, ni téléphone.
Mais l'ERP sait rattacher `order_id` au client. Ce sont donc des données **pseudonymisées**,
qui restent des données personnelles (considérant 26 du RGPD). Aucune donnée sensible au
sens de l'article 9.

| Champs | Exemple | Remarque |
|---|---|---|
| `order_id` | `ERP-00012345` | identifiant pseudonyme : la clé de rattachement au client |
| `order_date`, `hour`, `day_of_week`, `weekend` | 2026-12-09, 14 h | |
| `delivery_zone`, `distance_km` | `suburb`, 12,4 km | localisation grossière : 3 zones et une distance à l'entrepôt, pas d'adresse |
| `order_value_eur`, `weight_kg`, `preparation_time_min`, `customer_type` | 89,90 €, 2,1 kg | |
| `stock_available`, `carrier_capacity`, `weather` | 1, 20, `rain` | données logistiques, pas personnelles en elles-mêmes |
| prédiction : `express`, `probability`, `model_version` | `true`, 0,83 | donnée **dérivée**, rattachée à la commande |

### Où ces données sont copiées, et combien de temps

| Stockage | Contenu | Conservation actuelle | Proposition |
|---|---|---|---|
| MongoDB `orders` (appartient à l'ERP ; l'application n'a que le droit de lecture) | commandes complètes depuis 2015 | illimitée | règle fixée par l'entreprise. Pour l'entraînement : fenêtre glissante (par exemple 3 ans), voir § 5 |
| Modèle (`model_data`, MLflow) | coefficients d'une régression logistique, moyennes et catégories des variables, métriques | jusqu'au remplacement | rien à purger : le modèle ne contient aucune commande individuelle |
| File RabbitMQ `livraisons_du_jour` | sous-ensemble utile au logisticien (ni météo, ni stock, ni capacité du transporteur) | jusqu'à la lecture par le logisticien | durée de vie des messages de 24 h : une commande du jour n'a plus d'intérêt le lendemain |
| Tableau du logisticien | les 2 000 dernières livraisons, en mémoire | jusqu'au redémarrage | inchangé |
| Checkpoint du publisher | le dernier `order_id` publié | écrasé à chaque commande | inchangé |
| Fichiers de logs (`app_logs`, JSON) | `order_id` (publisher, logisticien), adresse IP de l'appelant (API). Jamais le contenu des commandes ni les clés d'API. | rotation par taille : 40 Mo au plus par service, soit environ 3 semaines à 5 000 commandes par jour et environ 1 jour à 100 000 | inchangé (la durée longue est portée par Elasticsearch) |
| Logs des conteneurs Docker | journal des accès nginx : IP, User-Agent, URL | rotation par taille : 30 Mo au plus par conteneur (`x-logging` du compose de prod) | inchangé |
| Elasticsearch (profil `logs`) | copie des fichiers de logs, un index par jour | **illimitée** | 30 jours pour les logs techniques. Pour les accès et les refus d'authentification, la CNIL recommande de garder les journaux de sécurité 6 mois à 1 an (recommandation « journalisation » de 2021, à vérifier). |
| Traces Jaeger | `order.id`, probabilité, durées | en mémoire, perdues au redémarrage | stockage persistant avec 7 jours de rétention |
| Métriques Prometheus | agrégats (compteurs, latences), sans `order_id` ni adresse IP | 15 jours | inchangé |
| MLflow | paramètres et métriques des entraînements, sans données | illimitée | inchangé |

Avant ce document, la sortie standard des conteneurs, dont le journal des accès nginx, était
gardée **sans limite** par Docker (`json-file` sans rotation). La rotation est maintenant
configurée pour tous les services de `docker-compose.prod.yml`.

## 3. Base légale et information

- **Base légale proposée**
  - Livrer la commande relève de l'exécution du contrat de vente (article 6.1.b).
  - Prioriser l'express grâce au modèle relève de l'intérêt légitime de l'entreprise
    (article 6.1.f), à documenter par une mise en balance : données pseudonymisées,
    aucune décision défavorable au client, aucune prospection.
- **Réutilisation pour l'entraînement** : les commandes ont été collectées pour être
  livrées. Les réutiliser pour un modèle qui améliore la livraison semble une finalité
  compatible (article 6.4) : le lien est direct et l'usage conforme aux attentes du client.
  À confirmer.
- **Information** (article 13) : la politique de confidentialité doit indiquer qu'un
  algorithme estime l'éligibilité de la commande à l'express.

## 4. Minimisation : ce qui est déjà en place

- Le modèle n'utilise ni `order_id` ni `order_date` : le contrat des variables
  (`FEATURE_COLUMNS`) les exclut.
- La base analytique ne contient aucune donnée directement identifiante. La localisation se
  limite à 3 zones.
- Le message temps réel ne transporte que les champs utiles au logisticien.
- Les logs ne contiennent jamais le contenu des commandes ni les clés d'API. Les sondes
  (`/health`, `/metrics`) ne sont pas journalisées ([ADR 0010](adr/0010-monitoring-logs.md)).
- Les métriques sont des agrégats.
- Le développement et la CI utilisent des données synthétiques : aucune donnée réelle hors
  de la production.
- Le modèle, une régression logistique, ne mémorise aucune commande. Effacer une commande
  n'oblige pas à le réentraîner en urgence.

## 5. Durées de conservation

La rotation **par taille** borne le volume, pas la durée : plus il y a de trafic, plus les
fichiers tournent vite. La durée garantie doit donc venir d'Elasticsearch (rétention par
date) et non des fichiers.

Restent à mettre en place :

1. **Elasticsearch** : une politique de cycle de vie (ILM) qui supprime les index après
   30 jours, et éventuellement 6 mois pour les index d'accès et de sécurité.
2. **RabbitMQ** : une politique `message-ttl` de 24 h sur `livraisons_du_jour`. Les files
   quorum la prennent en charge.
3. **Fenêtre d'entraînement** : n'entraîner que sur les N dernières années. Les commandes
   de 2015 à 2017 ont d'ailleurs des colonnes manquantes (`weekend`,
   `preparation_time_min`). Ici, la minimisation et la qualité du modèle vont dans le même
   sens.
4. **Jaeger** : un stockage persistant avec une rétention courte, au passage en production.

## 6. Droits des personnes

| Droit | Dans ce système |
|---|---|
| Accès (art. 15) | les données sont dans l'ERP et dans MongoDB, retrouvées par `order_id`. Les prédictions ne sont pas historisées (limite connue) : on peut les recalculer avec `/predict`. |
| Rectification (art. 16) | dans l'ERP. MongoDB suit par l'ETL : l'application n'a que le droit de lecture. |
| Effacement (art. 17) | dans l'ERP, puis dans MongoDB par l'ETL. Le prochain entraînement ne verra plus la commande. Logs, traces et messages expirent d'eux-mêmes (§ 2). |
| Opposition (art. 21) | ouverte, puisque la base est l'intérêt légitime : il faudra pouvoir exclure une commande de l'entraînement (un indicateur dans l'ERP, à prévoir). |
| Décision automatisée (art. 22) | voir § 7. |

## 7. Décision automatisée et règlement européen sur l'IA

### Article 22 du RGPD

Il protège contre les décisions **entièrement** automatisées qui produisent un effet
juridique ou un effet **significatif** sur la personne. Ici :

- l'effet sur le client est limité au délai de livraison : ce n'est ni un refus de
  service, ni un refus de crédit, ni une décision d'emploi ;
- le logisticien voit la prédiction et sa probabilité, et c'est lui qui prépare la
  commande : une intervention humaine est possible.

Le traitement semble donc **hors article 22**, à confirmer. L'analyse serait à revoir si
l'entreprise automatisait un refus, par exemple en ne proposant plus l'express à certains
clients.

**Équité** : le modèle utilise `delivery_zone`. Les clients ruraux pourraient recevoir
moins souvent l'express. Ce n'est pas une discrimination sur un critère protégé, mais c'est
à surveiller : suivre le taux d'express par zone dans Grafana.

### Règlement (UE) 2024/1689 sur l'intelligence artificielle

- Pratique interdite (article 5) : non.
- Haut risque (annexe III) : non. Le système n'est ni biométrique, ni une infrastructure
  critique. Il ne gère pas l'emploi : il trie des commandes, pas des salariés selon leur
  comportement. Il ne conditionne pas l'accès à un service essentiel.
- Obligation de transparence (article 50) : non. Pas d'agent conversationnel ni de contenu
  généré.

Le système relève donc du **risque minimal**. La seule obligation est la **maîtrise de
l'IA** (article 4, applicable depuis le 2 février 2025) : former les logisticiens à lire
la probabilité et à connaître les limites du modèle. Avec une ROC AUC d'environ 0,77, le
modèle se trompe.

Le projet applique quand même des pratiques attendues pour les systèmes à haut risque :

- fiche du modèle (`model_card.json`) ;
- contrôle qualité avant publication ;
- surveillance de la dérive ;
- versions tracées dans MLflow.

## 8. Analyse d'impact (AIPD) : obligatoire ?

Les lignes directrices européennes (WP248) imposent en général une AIPD dès que **deux**
critères sur neuf sont réunis.

| Critère | Ici |
|---|---|
| Évaluation ou notation | faible : on note la commande, pas la personne |
| Décision automatisée à effet juridique ou similaire | non (§ 7) |
| Surveillance systématique | non |
| Données sensibles ou hautement personnelles | non |
| Grande échelle | à apprécier : 5 000 commandes par jour, soit environ 1,8 million par an |
| Croisement de jeux de données | non |
| Personnes vulnérables | non |
| Usage innovant (apprentissage automatique) | oui |
| Exclusion du bénéfice d'un droit ou d'un contrat | non |

Le résultat est un ou deux critères : c'est un **cas limite**. Il faut soit mener une AIPD
légère, soit documenter pourquoi elle n'est pas nécessaire (principe de responsabilité).
**À trancher au cours.**

## 9. Sécurité (article 32)

Les mesures en place sont décrites dans
l'[ADR 0007](adr/0007-securite-acces-et-secrets.md) :

- clés d'API à rôles, stockées sous forme d'empreinte, qui expirent et tournent à chaud ;
- reverse proxy avec limitation de débit ;
- secrets en fichiers, jamais en variables d'environnement ;
- comptes MongoDB au moindre privilège ;
- conteneurs non root en lecture seule ;
- interfaces d'administration liées à `127.0.0.1` ;
- Dependabot.

À faire avant une vraie production :

- HTTPS (ALB et certificat ACM) ;
- sécurité d'Elasticsearch (TLS, utilisateurs) ;
- chiffrement au repos des services cloud (S3, Atlas, RDS) ;
- sauvegardes avec leur propre durée de conservation ;
- procédure de violation de données : notification à la CNIL sous 72 h (article 33).

## 10. Hébergement et transferts

- Les données restent dans l'Union européenne : AWS Paris (`eu-west-3`) et MongoDB Atlas
  sur AWS Paris ([ADR 0004](adr/0004-cloud-on-premise-ou-local.md)).
- AWS et MongoDB Inc. sont des sociétés américaines, soumises au droit américain (Cloud
  Act). Les transferts éventuels sont encadrés par le Data Privacy Framework UE–États-Unis
  (décision d'adéquation de juillet 2023) et par les clauses de leurs contrats de
  sous-traitance (article 28).
- Si l'entreprise exige d'échapper aux lois extra-européennes, il faut un hébergeur
  qualifié SecNumCloud (ANSSI). Le compose de prod reste déployable tel quel.

## 11. Fiche du registre des traitements (article 30), proposition

| Rubrique | Contenu |
|---|---|
| Nom | Éligibilité des commandes à la livraison express |
| Finalité | organiser la préparation et la livraison des commandes ; prioriser l'express |
| Base légale | exécution du contrat (livraison) ; intérêt légitime (optimisation par le modèle) |
| Personnes | clients particuliers ; logisticiens (utilisateurs, sans données collectées) |
| Données | commande pseudonymisée (§ 2), prédiction, adresse IP des appelants dans les logs |
| Destinataires | logisticiens, équipe data, sous-traitants d'hébergement |
| Transferts hors UE | aucun prévu ; sous-traitants américains encadrés (§ 10) |
| Durées | voir § 2 |
| Sécurité | voir § 9 et ADR 0007 |

## 12. Reste à faire

- [x] Rotation des logs de tous les conteneurs de prod (`x-logging`).
- [ ] Rétention Elasticsearch (ILM) : 30 jours pour les logs techniques, 6 mois à
  1 an pour les logs d'accès et de sécurité ?
- [ ] Durée de vie de 24 h sur la file `livraisons_du_jour` (politique RabbitMQ).
- [ ] Fenêtre glissante pour les données d'entraînement.
- [ ] Faire valider la base légale, l'article 22 et la décision sur l'AIPD (cours du
  10/12, DPO).
- [ ] Mention dans la politique de confidentialité et fiche dans le registre.
- [ ] Suivi du taux d'express par zone de livraison (équité).
- [ ] Procédure de violation de données (72 h).
