# ADR 0012 — Estimation des coûts

- **Statut** : Accepté
- **Date** : 2026-12-10
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Cours** : 8 (RGPD et coûts)
- **Complète** : [ADR 0004](0004-cloud-on-premise-ou-local.md), qui choisit le cloud sans le
  chiffrer
- **Détail** : [docs/budget.md](../budget.md) (mesures, prix unitaires, calculs)

## Contexte et problème

L'[ADR 0004](0004-cloud-on-premise-ou-local.md) a retenu le cloud AWS avec des services
managés, parce que l'entreprise n'a plus d'administrateur. Il laissait le coût « à
budgéter ». Il faut maintenant le chiffrer et vérifier que le choix tient face aux autres
formules du cours.

### Le besoin, mesuré sur la pile Docker du projet

- **Mémoire** : environ 4,5 Gio pour toute la pile, dont deux tiers pour ELK ; 1,4 Gio sans
  ELK. Airflow n'est pas compté.
- **CPU** : moins de 5 % d'un cœur en moyenne. La chaîne temps réel a traité 190 commandes
  par seconde, très au-dessus des 5 000 commandes par jour actuelles.
- **Stockage** : 178 octets par commande dans MongoDB, soit 0,3 Go par an.
- **Disponibilité** : SLO de 99,9 % sur `/predict` ([ADR 0008](0008-monitoring-metriques.md)),
  soit 8,8 heures d'indisponibilité par an au plus, toutes causes confondues.
- **Entraînement** : une régression logistique, en quelques secondes sur CPU. Une vérification
  par heure, et un entraînement au-delà de 500 nouvelles commandes.

### Les sources de dépenses (grille du cours)

| Poste | Dans ce projet | Poids |
|---|---|---|
| Entraînement : serveurs, CPU, GPU, RAM | un job CPU de quelques minutes, environ 10 fois par jour. **Pas de GPU** : le moins cher du cours (L4, 0,83 €/h) coûterait 606 € par mois s'il restait allumé, pour un modèle qui ne s'en sert pas. | négligeable |
| Stockage : données, logs | 0,3 Go de commandes par an ; logs bornés par leur durée de conservation ([ADR 0013](0013-donnees-personnelles.md)) | quelques euros par mois |
| Exposition : hébergement, bande passante | requêtes de moins de 1 Ko, trafic interne | faible |
| Infrastructure : supervision, serveurs | la supervision prend plus de mémoire que l'application : 3,3 Gio sur 4,5 avec ELK | **poste principal de l'infrastructure** |
| Certification ISO 27001 | on s'appuie sur la certification de l'hébergeur ; certifier l'entreprise est un autre projet, sur devis | 0 pour le projet |
| Annotation des données | 0 : le label est calculé par une règle métier (`eligibility_rule.py`). Des labels saisis à la main coûteraient du temps humain. | 0 |
| Sécurité : test d'intrusion | à commander avant toute ouverture hors du réseau interne, sur devis ; Dependabot et la CI sont gratuits | ponctuel |
| Humain (hors grille du cours) | exploitation : correctifs, sauvegardes, supervision, incidents | **poste principal au total** |

### Classes de data center

Le cours classe les data centers selon leur redondance :

| Tier | Redondance | Disponibilité | Interruption annuelle |
|---|---|---|---|
| 1 | une seule alimentation | 99,671 % | environ 28,8 h |
| 2 | composants électriques doublés, distribution simple | 99,741 % | environ 22 h |
| 3 | tout doublé, distribution actif/passif | 99,982 % | environ 1,6 h |
| 4 | tout doublé et compartimenté, refroidissement continu | 99,995 % | environ 0,8 h |

Ce classement permet de comparer les offres sur un critère objectif et de payer la
redondance dont on a besoin, pas plus. Le SLO de 99,9 % autorise 8,8 h d'arrêt par an,
toutes causes confondues : nos déploiements et nos incidents en consomment aussi. Un tier 1
ou 2 dépasse à lui seul ce budget. Il faut donc un **tier 3 au moins**, ou deux zones
indépendantes.

## Options envisagées

Les prix OVHcloud sont ceux du cours (hors taxes). Les prix AWS sont des ordres de grandeur
**non vérifiés**, à confirmer dans AWS Pricing Calculator ([docs/budget.md](../budget.md)).

| Option | Formule | Infrastructure par mois | Pour | Contre |
|---|---|---|---|---|
| A. Sur site, à côté de l'ERP | achat | bâtiment, énergie et réseau doublés, matériel, refroidissement, accès sécurisé, personnel : selon la taille et le tier | données sur place, latence minimale | personne pour l'exploiter (ADR 0004) ; une salle de tier 1 ou 2 ne tient pas le SLO |
| B. Deux VPS OVHcloud (VPS-3 : 6 vCores, 12 Go) | capacité réservée, au mois | ≈ 21 € | le moins cher ; exécute `docker-compose.prod.yml` tel quel ; sauvegarde quotidienne incluse | machines virtuelles partagées avec d'autres clients ; système, Docker et sauvegardes à notre charge ; répartiteur de charge à ajouter |
| C. Deux serveurs dédiés OVHcloud (gamme Advance) | capacité réservée, au mois | à partir de 230 € | machines physiques entières, performances stables | surdimensionné pour 4,5 Gio ; même charge d'exploitation que B |
| **D. AWS managé (cible de l'ADR 0004), sans Airflow managé** | à l'usage, en partie réservée | ≈ 310 à 340 $ | le fournisseur exploite ; plusieurs zones pour le SLO ; Blue/Green par le load balancer | fournisseur américain (Cloud Act, encadré par le Data Privacy Framework) ; prix à vérifier |
| E. OVHcloud managé : AI Deploy pour l'API, base managée | à l'usage | ≈ 385 € | fournisseur européen ; exploité par le fournisseur | la base managée en haute disponibilité fait 85 % du prix ; offre MongoDB à chiffrer (le cours donne PostgreSQL) |

### Coût total sur un an

L'exploitation est comptée à 400 € par jour d'ingénieur (coût chargé, hypothèse), et le
dollar à 0,90 € (hypothèse).

| Option | Infrastructure par an | Exploitation par an | **Total par an** |
|---|---|---|---|
| A. Sur site | à chiffrer avec l'entreprise | 3 jours par mois : 14 400 € | **plus de 14 400 €** |
| B. Deux VPS OVHcloud | ≈ 250 € | 2 jours par mois : 9 600 € | **≈ 9 850 €** |
| C. Deux serveurs dédiés OVHcloud | à partir de 2 760 € | 2 jours par mois : 9 600 € | **à partir de 12 360 €** |
| D. AWS managé | ≈ 3 350 à 3 700 € | une demi-journée par mois : 2 400 € | **≈ 5 750 à 6 100 €** |
| E. OVHcloud managé | ≈ 4 600 € | une demi-journée par mois : 2 400 € | **≈ 7 000 €** |

**L'infrastructure la moins chère n'est pas la solution la moins chère.** Deux VPS coûtent
environ 15 fois moins que les services managés, mais les 9 600 € d'exploitation effacent
l'écart.

## Décision

1. **Production : AWS managé sans Airflow managé (option D)**, comme dans l'ADR 0004 :
   environ **330 $ par mois**, soit environ 6 000 € par an avec l'exploitation. C'est le
   coût total le plus bas.
2. **Alternative souveraine : OVHcloud managé (option E)**, environ 1 000 € de plus par an,
   si la direction ou le DPO exige un hébergeur européen ([ADR 0013](0013-donnees-personnelles.md)).
   L'écart entre D et E est du même ordre que l'incertitude sur les prix AWS. Le compose de
   production reste déployable sur les deux.
3. **Recette : un VPS OVHcloud** (VPS-2 : 4 vCores, 8 Go, 7,21 € par mois, environ 90 € par
   an). Il exécute `docker-compose.prod.yml` avec des données synthétiques, pour valider une
   version avant la production.
4. **Pas de GPU.** L'entraînement est un job **facturé à l'usage**, de quelques minutes.
   L'API tourne en continu : on passera à la **capacité réservée** (engagement d'un an, par
   exemple les Savings Plans d'AWS) après trois mois de consommation stable.
5. **Pas d'Airflow managé (MWAA)** : il coûterait environ 365 $ par mois, plus que tout le
   reste, pour un DAG qui compte des commandes une fois par heure. EventBridge Scheduler
   déclenche le job d'entraînement pour moins de 1 $ par mois.
6. **Ce que le contrat avec l'hébergeur doit garantir** :
   - un **SLA** d'au moins 99,9 %, ou deux zones de disponibilité ;
   - la **redondance** : deux instances de l'API et des sauvegardes de la base ;
   - la **localisation** des données dans l'UE (Paris) ;
   - la certification ISO 27001 ;
   - un contrat de sous-traitance conforme à l'article 28 du RGPD.
7. **Suivi des dépenses** : alerte de budget à 80 % de 400 $ par mois ; étiquettes
   `projet=livraison-express` et `env=prod` sur chaque ressource ; revue mensuelle.

## Conséquences

**Positives**

- Le budget est connu : environ 330 $ par mois d'infrastructure, soit **0,002 $ par
  commande** à 5 000 commandes par jour.
- Le coût est presque fixe : à 100 000 commandes par jour, seuls les logs et MongoDB
  grossissent, de quelques gigaoctets par an. La commande revient alors à 0,0001 $.
- Le projet n'est pas lié à un fournisseur : les mêmes conteneurs tournent en local, sur un
  VPS, sur AWS ou sur OVHcloud.

**Négatives / coûts**

- Les prix AWS ne sont pas vérifiés : il faut une estimation dans AWS Pricing Calculator
  avant tout engagement.
- Le coût humain repose sur une estimation du temps d'exploitation, à confirmer après
  quelques mois.
- La recette sur un VPS est une machine de plus à mettre à jour.

**Suivi**

- Exporter l'estimation AWS Pricing Calculator et la joindre à [docs/budget.md](../budget.md).
- Mesurer la mémoire d'Airflow.
- Vérifier le SLA et les certifications de la gamme VPS d'OVHcloud dans ses conditions
  particulières.
- Revoir ce chiffrage si le volume est multiplié par 20, ou si ELK est remplacé par un
  service de logs managé.
