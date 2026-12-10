# Fins de support et mises à jour

> « La technologie change, la loi aussi ! Un outil non mis à jour ou une donnée mal traitée
> engage la responsabilité de l'entreprise. » (cours 8)

Chaque logiciel annonce la date de sortie de ses versions, et aussi la date à laquelle il
cesse de les corriger. Après cette date, une faille découverte n'est plus corrigée. Ce
document suit les composants du projet et leurs dates, pour anticiper les mises à jour au
lieu de les subir.

## 1. Comment le projet anticipe

1. **Dependabot** ouvre chaque semaine une pull request vers `develop` pour chaque nouvelle
   version ([.github/dependabot.yml](../.github/dependabot.yml)) :

   | Écosystème | Ce qui est surveillé |
   |---|---|
   | `pip` | bibliothèques Python (`requirements.txt`) |
   | `docker` | images de base des Dockerfiles : application, Airflow, simulateur ERP |
   | `docker-compose` | images des services : MongoDB, RabbitMQ, Prometheus, Grafana, ELK… Elasticsearch, Logstash et Kibana arrivent dans une seule PR. |
   | `github-actions` | actions de la CI et de la publication |

   La CI valide chaque PR avant la fusion.
2. **Les montées majeures sont planifiées à la main.** Pour une base de données ou pour
   Airflow, une version majeure demande de migrer des données ou du code. Dependabot les
   ignore pour MongoDB et PostgreSQL, et on les prépare en recette
   ([ADR 0012](adr/0012-estimation-des-couts.md)).
3. **La CI teste la version suivante de Python** : 3.14, en plus des 3.12 et 3.13.
4. **Ce tableau est revu chaque trimestre et à chaque release.** Source des dates :
   [endoflife.date](https://endoflife.date).
5. **Un composant hors support se traite comme un bug de sécurité** : il passe avant les
   nouvelles fonctionnalités.

## 2. État des composants

Dates relevées le **10/12/2026** sur endoflife.date.

| Composant | Version du projet | Fin de support | État | Action |
|---|---|---|---|---|
| **Apache Airflow** (orchestrateur) | **2.10.5** | **série 2 : 22/04/2026** | 🔴 **plus aucun correctif, même de sécurité, depuis 8 mois** | migrer vers Airflow 3.4 (PR Dependabot #4) : DAG et services à adapter. **Priorité 1.** |
| Prometheus | 3.16.0 | 16/12/2026 | 🟠 dans 6 jours | prendre la version suivante dès sa sortie (Dependabot). Une version de Prometheus n'est maintenue qu'environ six semaines, sauf exception : la 3.13 l'est jusqu'au 31/07/2027. |
| Python (image de l'application et du simulateur ERP) | 3.13 | corrections jusqu'au 01/10/2026, sécurité jusqu'au 31/10/2029 | 🟡 correctifs de sécurité seulement | passer l'image en 3.14 en 2027 : la CI la teste déjà |
| Python (CI) | 3.12, 3.13, 3.14 | 3.12 : 31/10/2028 | 🟢 | retirer 3.12 de la CI à sa fin de support |
| Python (image Airflow) | 3.12 | 31/10/2028 | 🟢 | suivra la migration d'Airflow |
| RabbitMQ | 4.4 (4.4.1 mesuré) | 31/07/2027 | 🟢 | suivre les versions 4.x (Dependabot) |
| Grafana | 13.3.3 | 20/07/2027 | 🟢 | — |
| MongoDB | 8 (8.3.17 mesuré) | 31/10/2029 | 🟢 | la 9.0 est sortie le 30/09/2026 : planifier la montée majeure (migration du volume) avant 2029 |
| PostgreSQL (simulateur ERP) | 17 | 08/11/2029 | 🟢 | — |
| Elasticsearch, Logstash, Kibana | 9.5.7 | aucune date annoncée pour la 9.5 | 🟢 | montées groupées (Dependabot) |
| nginx (proxy, non root) | 1.30 | aucune date annoncée | 🟢 | — |
| Jaeger | 2.20.0 | pas de calendrier publié | 🟢 | figé : dernière version compatible avec la source de données Grafana. À revoir à chaque version de Grafana. |
| MLflow (serveur et `mlflow-skinny`) | 3.16.1 | pas de calendrier publié | 🟢 | monter les deux ensemble (PR Dependabot #5), avec `mlflow db upgrade` |
| node-exporter, curl | 1.13.1, 8.17.0 | pas de calendrier publié | 🟢 | Dependabot |
| Bibliothèques Python (FastAPI, scikit-learn, pymongo, pika, OpenTelemetry…) | voir `requirements.txt` | — | 🟢 | Dependabot, chaque semaine |

**Le cas d'Airflow** montre pourquoi il faut anticiper :
- Airflow 3.0 est sorti le 22/04/2025. La série 2 a encore reçu des corrections jusqu'au
  22/10/2025, puis seulement des correctifs de sécurité ;
- depuis le 22/04/2026, elle ne reçoit plus rien ;
- depuis la série 3, seule la dernière version mineure est maintenue : la 3.3 a perdu son
  support le jour de la sortie de la 3.4, le 07/11/2026.

Une fois migré, l'orchestrateur devra donc suivre chaque version mineure.

**Le rythme de Python** : depuis la 3.13, une version reçoit deux ans de corrections, puis des
correctifs de sécurité jusqu'à cinq ans après sa sortie. Une nouvelle version sort chaque
mois d'octobre.

## 3. Pull requests Dependabot en attente

| PR | Mise à jour | Pourquoi elle attend |
|---|---|---|
| #4 | Airflow 3.4 | le DAG et les services Airflow sont à adapter (voir ci-dessus) |
| #5 | `mlflow-skinny` 3.18 | à monter en même temps que l'image du serveur MLflow, avec `mlflow db upgrade` |
| #6 à #8 | actions `docker/metadata-action` v6, `docker/build-push-action` v7, `docker/setup-buildx-action` v4 | utilisées seulement à la publication d'une release : à vérifier sur la prochaine |
