# Dossier RGPD et règlement européen sur l'IA

Ce dossier a été mis à jour après le cours 8 du 10/12/2026 (RGPD et coûts).

- Les **décisions d'architecture** sont dans l'[ADR 0013](adr/0013-donnees-personnelles.md) :
  classement des données, retrait des données personnelles avant le traitement, accès,
  durées de conservation. Ce dossier en donne le détail juridique et opérationnel.
- Les **qualifications juridiques** (base légale, article 22, analyse d'impact) sont des
  propositions, à valider avec le délégué à la protection des données (DPO) de l'entreprise.

## 1. Cadre : autorités et textes

| Qui | Rôle |
|---|---|
| CNIL | autorité française de protection des données : veille au respect du RGPD, reçoit les notifications de violation |
| ANSSI | autorité de cybersécurité : recommandations et qualifications, dont SecNumCloud pour les hébergeurs |
| Union européenne | auteur du RGPD et du règlement sur l'IA |
| W3C | standards du web |

| Texte ou certification | S'applique ici ? |
|---|---|
| RGPD (règlement 2016/679) | **oui** : les commandes sont des données personnelles pseudonymisées |
| Règlement sur l'IA (2024/1689) | oui, au niveau **risque minimal** (§ 8) |
| HDS, hébergement de données de santé | non : aucune donnée de santé |
| ISO 27001, sécurité de l'information | exigée de l'hébergeur ([ADR 0013](adr/0013-donnees-personnelles.md)) |

## 2. Le traitement et les rôles

**Finalité** : prédire si une commande peut être livrée en express, et prévenir le
logisticien en temps réel des commandes express à préparer.

| Rôle | Qui |
|---|---|
| Responsable de traitement | l'entreprise qui exploite l'ERP et vend les produits : elle définit la finalité et les moyens |
| Délégué à la protection des données (DPO) | désigné par l'entreprise : alerte, conseille, documente. Son contact est affiché par l'interface du logisticien et par la documentation de l'API (`DPO_EMAIL`). |
| Équipe data | l'équipe du projet : construit, sécurise, trace et conserve |
| Personnes concernées | les clients particuliers (`customer_type = individual`). Les clients professionnels sont des personnes morales, hors RGPD, sauf les entrepreneurs individuels. |
| Utilisateurs | les logisticiens (salariés). L'interface n'a pas de compte et ne journalise pas leurs accès. |
| Sous-traitants (article 28) | l'hébergeur cloud : AWS, région Paris, et MongoDB Atlas, cible de l'[ADR 0004](adr/0004-cloud-on-premise-ou-local.md) ; OVHcloud en alternative souveraine ([ADR 0012](adr/0012-estimation-des-couts.md)) |
| Hors périmètre des données | GitHub : il n'héberge que le code et l'image Docker. Aucune commande réelle n'y passe : la CI travaille sur des commandes générées par le simulateur ERP, et l'image ne contient ni modèle ni données. |

La répartition des tâches (qui réalise, qui approuve, qui est consulté, qui est informé) est
dans la matrice RACI de l'[ADR 0013](adr/0013-donnees-personnelles.md).

## 3. Inventaire des données

### Les commandes

Aucune donnée **directement** identifiante : ni nom, ni adresse, ni e-mail, ni téléphone.
Mais l'ERP sait rattacher `order_id` au client. Ce sont donc des données **pseudonymisées**,
qui restent des données personnelles (considérant 26 du RGPD). Aucune donnée sensible au
sens de l'article 9, aucune donnée de santé.

| Champs | Exemple | Remarque |
|---|---|---|
| `order_id` | `ERP-00012345` | identifiant pseudonyme : la clé de rattachement au client |
| `order_date`, `hour`, `day_of_week`, `weekend` | 2026-12-09, 14 h | |
| `delivery_zone`, `distance_km` | `suburb`, 12,4 km | localisation grossière : 3 zones et une distance à l'entrepôt, pas d'adresse |
| `order_value_eur`, `weight_kg`, `preparation_time_min`, `customer_type` | 89,90 €, 2,1 kg | |
| `stock_available`, `carrier_capacity`, `weather` | 1, 20, `rain` | données logistiques, pas personnelles en elles-mêmes |
| prédiction : `express`, `probability`, `model_version` | `true`, 0,83 | donnée **dérivée**, rattachée à la commande |

Le classement de chaque donnée (personnelle, santé, confidentielle, publique) et ses
conséquences sur l'infrastructure sont dans l'[ADR 0013](adr/0013-donnees-personnelles.md).

### Où ces données sont copiées, et combien de temps

C'est la **politique de conservation** : pourquoi chaque donnée est gardée, et combien de
temps.

| Stockage | Contenu | Pourquoi | Durée | Mécanisme |
|---|---|---|---|---|
| MongoDB `orders` (appartient à l'ERP ; l'application n'a que le droit de lecture) | commandes depuis 2015 | entraîner le modèle, publier les commandes du jour | fixée par l'entreprise ; fenêtre d'entraînement à décider (§ 6) | effacement dans l'ERP, propagé par l'ETL |
| File RabbitMQ `livraisons_du_jour` | sous-ensemble utile au logisticien (ni météo, ni stock, ni capacité du transporteur) | préparer les livraisons du jour | **24 h** par message non lu | propriété `expiration` des messages |
| Tableau du logisticien | les 2 000 dernières livraisons | affichage | jusqu'au redémarrage | en mémoire |
| Checkpoint du publisher | le dernier `order_id` publié | reprendre après un redémarrage | écrasé à chaque commande | fichier |
| Logs techniques (Elasticsearch) | `order_id` (publisher, logisticien), messages d'erreur ; jamais le contenu des commandes ni les clés d'API | diagnostiquer | **30 jours** | politique de cycle de vie `livraison-logs-30j` |
| Journal des accès (Elasticsearch) | requêtes HTTP avec l'adresse IP de l'appelant, refus d'authentification | sécurité : détecter et enquêter | **1 an** : la CNIL recommande de 6 mois à 1 an pour les journaux de sécurité | index mensuels, politique `livraison-acces-1an` |
| Fichiers de logs (volume `app_logs`) | lignes JSON avant leur envoi à Elasticsearch | tampon pour Logstash | 40 Mo au plus par service | rotation par taille |
| Logs des conteneurs Docker | journal des accès nginx : IP, User-Agent, URL | diagnostic du proxy | 30 Mo au plus par conteneur | rotation par taille (`x-logging`) |
| Traces Jaeger | `order.id`, probabilité, durées | diagnostiquer la latence | jusqu'au redémarrage | en mémoire ; 7 jours prévus en production |
| Métriques Prometheus | agrégats (compteurs, latences), sans `order_id` ni adresse IP | SLO, alertes | 15 jours | rétention par défaut |
| Modèle (`model_data`, MLflow) | coefficients d'une régression logistique, métriques | prédire, comparer les versions | jusqu'au remplacement | aucune commande dans le modèle |

La rotation **par taille** borne le volume, pas la durée : plus il y a de trafic, plus les
fichiers tournent vite. La durée garantie vient donc d'Elasticsearch, qui supprime les index
par date.

## 4. Base légale et information

- **Base légale proposée**
  - Livrer la commande relève de l'exécution du contrat de vente (article 6.1.b).
  - Prioriser l'express grâce au modèle relève de l'intérêt légitime de l'entreprise
    (article 6.1.f), à documenter par une mise en balance : données pseudonymisées,
    aucune décision défavorable au client, aucune prospection.
- **Réutilisation pour l'entraînement** : les commandes ont été collectées pour être
  livrées. Les réutiliser pour un modèle qui améliore la livraison semble une finalité
  compatible (article 6.4) : le lien est direct et l'usage conforme aux attentes du client.
  À confirmer par le DPO.
- **Information** (article 13) : la politique de confidentialité de l'entreprise doit
  indiquer qu'un algorithme estime l'éligibilité de la commande à l'express, et reprendre
  les durées du § 3. Elle donne l'adresse du DPO en bas de page.

## 5. Minimisation : ce qui est en place

- L'ETL ne copie de l'ERP que les champs de la commande, jamais l'identité du client.
- L'application ne lit dans MongoDB que les champs de `OrderEntity` (projection) : une colonne
  personnelle ajoutée par l'ERP ne serait jamais chargée.
- Le modèle n'utilise ni `order_id` ni `order_date` : le contrat des variables
  (`FEATURE_COLUMNS`) les exclut.
- Le modèle, une régression logistique, ne mémorise aucune commande. Effacer une commande
  n'oblige pas à le réentraîner en urgence.
- Le message temps réel ne transporte que les champs utiles au logisticien.
- Les logs ne contiennent jamais le contenu des commandes ni les clés d'API. Les sondes
  (`/health`, `/metrics`) ne sont pas journalisées ([ADR 0010](adr/0010-monitoring-logs.md)).
- Les métriques sont des agrégats : c'est le **masquage** du cours, le pilotage voit des
  totaux et des taux, pas les commandes.
- Le développement et la CI utilisent des données synthétiques : aucune donnée réelle hors
  de la production.

## 6. Durées de conservation

**En place** (vérifié dans Docker le 10/12/2026) :

1. **RabbitMQ** : chaque message expire 24 h après sa publication s'il n'a pas été lu
   (`DELIVERY_MESSAGE_TTL_HOURS`, 0 pour désactiver).
2. **Elasticsearch** : le service `elasticsearch-setup` du profil `logs` pose deux politiques
   de cycle de vie et les modèles d'index qui les appliquent : 30 jours pour les logs
   techniques, 1 an pour le journal des accès. Les index créés par une version précédente
   reçoivent la politique de 30 jours. Pour vérifier :

   ```bash
   docker compose -f docker-compose.prod.yml --profile logs exec elasticsearch \
     curl -s 'localhost:9200/livraison-logs-*/_ilm/explain?filter_path=indices.*.policy'
   ```

**Reste à mettre en place** :

1. **Fenêtre d'entraînement** : n'entraîner que sur les N dernières années, par exemple 3.
   Les commandes de 2015 à 2017 ont d'ailleurs des colonnes manquantes (`weekend`,
   `preparation_time_min`) : ici, la minimisation et la qualité du modèle vont dans le même
   sens. La durée est à décider avec l'entreprise, propriétaire des données.
2. **Jaeger** : un stockage persistant avec 7 jours de rétention, au passage en production.

## 7. Droits des personnes

| Droit | Dans ce système |
|---|---|
| Accès (art. 15) | les données sont dans l'ERP et dans MongoDB, retrouvées par `order_id`. Les prédictions ne sont pas historisées (limite connue) : on peut les recalculer avec `/predict`. |
| Rectification (art. 16) | dans l'ERP. MongoDB suit par l'ETL : l'application n'a que le droit de lecture. |
| Effacement (art. 17) | dans l'ERP, puis dans MongoDB par l'ETL. Le prochain entraînement ne verra plus la commande. File, logs et traces expirent d'eux-mêmes (§ 3). |
| Opposition (art. 21) | ouverte, puisque la base est l'intérêt légitime : il faudra pouvoir exclure une commande de l'entraînement (un indicateur dans l'ERP, à prévoir). |
| Décision automatisée (art. 22) | voir § 8. |

Les demandes arrivent au DPO, qui les fait exécuter dans l'ERP.

## 8. Décision automatisée et règlement européen sur l'IA

### Article 22 du RGPD

Il protège contre les décisions **entièrement** automatisées qui produisent un effet
juridique ou un effet **significatif** sur la personne. Ici :

- l'effet sur le client est limité au délai de livraison : ce n'est ni un refus de
  service, ni un refus de crédit, ni une décision d'emploi ;
- le logisticien voit la prédiction et sa probabilité, et c'est lui qui prépare la
  commande : une intervention humaine est possible.

Le traitement semble donc **hors article 22**, à confirmer par le DPO. L'analyse serait à
revoir si l'entreprise automatisait un refus, par exemple en ne proposant plus l'express à
certains clients.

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

## 9. Analyse d'impact (AIPD) : obligatoire ?

Les lignes directrices européennes (WP248) imposent en général une AIPD dès que **deux**
critères sur neuf sont réunis.

| Critère | Ici |
|---|---|
| Évaluation ou notation | faible : on note la commande, pas la personne |
| Décision automatisée à effet juridique ou similaire | non (§ 8) |
| Surveillance systématique | non |
| Données sensibles ou hautement personnelles | non |
| Grande échelle | à apprécier : 5 000 commandes par jour, soit environ 1,8 million par an |
| Croisement de jeux de données | non |
| Personnes vulnérables | non |
| Usage innovant (apprentissage automatique) | oui |
| Exclusion du bénéfice d'un droit ou d'un contrat | non |

Un critère est certain, l'usage innovant ; la grande échelle reste discutable. **Proposition :
pas d'AIPD obligatoire.** On consigne ce raisonnement ici, comme le demande le principe de
responsabilité (article 5.2). Il faudra aussi vérifier que le traitement ne figure pas dans
la liste de la CNIL des traitements soumis à AIPD. Ce raisonnement est à revoir si le
traitement change : refus automatisé de l'express, nouvelles données, localisation plus
précise. Décision à valider par le DPO.

## 10. Sécurité (article 32)

Les mesures en place sont décrites dans
l'[ADR 0007](adr/0007-securite-acces-et-secrets.md) et
l'[ADR 0013](adr/0013-donnees-personnelles.md) :

- clés d'API par client et par rôle, stockées sous forme d'empreinte, qui expirent et
  tournent à chaud ;
- reverse proxy avec limitation de débit ;
- secrets en fichiers, jamais en variables d'environnement ;
- comptes MongoDB au moindre privilège ;
- conteneurs non root en lecture seule ;
- interfaces d'administration liées à `127.0.0.1` ;
- Dependabot et suivi des fins de support ([docs/fins-de-support.md](fins-de-support.md)).

À faire avant une vraie production :

- HTTPS de bout en bout (ALB et certificat ACM) ;
- sécurité d'Elasticsearch (TLS, utilisateurs) ;
- chiffrement au repos des services cloud (S3, Atlas, RDS) ;
- sauvegardes avec leur propre durée de conservation ;
- migration d'Airflow, hors support depuis avril 2026 ([docs/fins-de-support.md](fins-de-support.md)).

## 11. Violation de données : qui fait quoi

Une violation est une destruction, une perte, une altération, une divulgation ou un accès
non autorisé à des données personnelles (article 4.12). Exemples : une clé d'API volée, une
base exposée sur Internet, un export de commandes envoyé à la mauvaise personne.

| Quand | Qui | Quoi |
|---|---|---|
| Dès la détection | équipe data, exploitation | **Contenir** : révoquer la clé (retirer sa ligne de `api_keys.json`, effet immédiat), changer les secrets (`init-secrets.sh` après suppression de l'ancien fichier), isoler le service. **Conserver les preuves** : le journal des accès est gardé 1 an. |
| Dans l'heure | équipe data | **Prévenir le DPO**. Un sous-traitant, comme l'hébergeur, prévient le responsable de traitement dans les meilleurs délais (article 33.2). |
| Dans les 24 h | DPO | **Évaluer** : quelles données, combien de personnes, quelles conséquences possibles. **Inscrire** la violation dans le registre des violations, même sans risque (article 33.5). |
| Dans les 72 h après la prise de connaissance | direction, préparée par le DPO | **Notifier la CNIL** (téléservice), sauf si la violation ne présente aucun risque pour les personnes (article 33). La notification décrit la nature de la violation, les catégories et le nombre approximatif de personnes, le contact du DPO, les conséquences probables et les mesures prises. Elle peut être complétée ensuite. |
| Sans délai excessif | direction | **Informer les personnes** si le risque est élevé (article 34). |
| Après l'incident | équipe data | Corriger la cause, compléter ce dossier et les ADR concernés. |

Ce que le système fournit pour l'enquête : l'alerte `EchecsAuthentificationEleves`, les refus
nommés par client dans le journal des accès, l'identifiant de trace de chaque requête
(`X-Trace-Id`), et des données pseudonymisées, ce qui limite la gravité d'une fuite.

## 12. Hébergement et transferts

- **Pas de données de santé** : la certification HDS n'est pas nécessaire.
- **Données personnelles** : hébergeur certifié ISO 27001, dans l'Union européenne, avec un
  contrat de sous-traitance (article 28). Le contrat fixe la disponibilité (SLA), la
  redondance et la localisation ([ADR 0012](adr/0012-estimation-des-couts.md)).
- **Cible actuelle** : AWS Paris (`eu-west-3`) et MongoDB Atlas sur AWS Paris
  ([ADR 0004](adr/0004-cloud-on-premise-ou-local.md)). AWS et MongoDB Inc. sont des
  sociétés américaines, soumises au droit américain (Cloud Act). Les transferts éventuels
  sont encadrés par le Data Privacy Framework UE–États-Unis (décision d'adéquation de
  juillet 2023) et par les clauses de leurs contrats de sous-traitance.
- **Alternative souveraine** : OVHcloud, environ 1 000 € de plus par an
  ([ADR 0012](adr/0012-estimation-des-couts.md)). Si l'entreprise exige d'échapper aux lois
  extra-européennes, il faut une offre qualifiée SecNumCloud par l'ANSSI. Le compose de prod
  reste déployable tel quel.

## 13. Fiche du registre des traitements (article 30), proposition

| Rubrique | Contenu |
|---|---|
| Nom | Éligibilité des commandes à la livraison express |
| Responsable et DPO | l'entreprise ; DPO : adresse `DPO_EMAIL` |
| Finalité | organiser la préparation et la livraison des commandes ; prioriser l'express |
| Base légale | exécution du contrat (livraison) ; intérêt légitime (optimisation par le modèle) |
| Personnes | clients particuliers ; logisticiens (utilisateurs, sans données collectées) |
| Données | commande pseudonymisée (§ 3), prédiction, adresse IP des appelants dans le journal des accès |
| Destinataires | logisticiens, équipe data, sous-traitants d'hébergement |
| Transferts hors UE | aucun prévu ; sous-traitants américains encadrés (§ 12) |
| Durées | § 3 : 24 h (file), 30 jours (logs techniques), 1 an (journal des accès) |
| Sécurité | § 10, ADR 0007 et ADR 0013 |

## 14. Reste à faire

- [x] Rotation des logs de tous les conteneurs de prod (`x-logging`).
- [x] Rétention Elasticsearch : 30 jours pour les logs techniques, 1 an pour le journal des
  accès.
- [x] Durée de vie de 24 h des messages de la file `livraisons_du_jour`.
- [x] Contact du DPO dans l'interface du logisticien et la documentation de l'API.
- [x] Procédure de violation de données (§ 11).
- [ ] Fenêtre glissante pour les données d'entraînement (durée à décider avec l'entreprise).
- [ ] Rétention de 7 jours pour les traces, au passage en production.
- [ ] Faire valider par le DPO la base légale, l'article 22 et la décision sur l'AIPD.
- [ ] Mention dans la politique de confidentialité et fiche dans le registre.
- [ ] Suivi du taux d'express par zone de livraison (équité).
