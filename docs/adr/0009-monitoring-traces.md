# ADR 0009 — Solution de monitoring : traces

- **Statut** : Accepté
- **Date** : 2026-12-08
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Code concerné** : `observability/tracing.py`, `core/core.py`, `core/learning/ml_trainer.py`,
  `core/learning/ml_predict.py`, `docker-compose.prod.yml` (service `jaeger`)

## Contexte et problème

Une alerte de latence (ADR 0008) dit **que** `/predict` est lent, pas **où** part le temps :
désérialisation, modèle, base de données, réseau ? Avec le streaming (ADR 0014), une
commande traverse plusieurs services : publisher, API, RabbitMQ, interface du logisticien.

Une **trace** suit une requête de bout en bout. Chaque étape est un *span* chronométré,
affiché en diagramme de Gantt : on voit le goulot d'étranglement. Ses causes typiques sont le
matériel, la configuration (index manquant), le code, le volume de données ou l'absence de
répartition de charge.

### Exigences

- Suivre une requête à travers les services (propagation du contexte).
- Ne pas lier le code à un outil : pouvoir changer de backend sans réécrire l'application.
- Coût nul quand les traces sont désactivées (tests, poste de développement).

## Options envisagées

| Option | ➕ | ➖ |
|---|---|---|
| **OpenTelemetry + Jaeger** | OpenTelemetry est le standard ouvert (API, SDK, protocole OTLP) ; Jaeger reçoit l'OTLP nativement et offre la vue Gantt | deux briques à comprendre (instrumentation et backend) |
| **Zipkin** | simple, ancien | protocole propre, moins d'instrumentations automatiques récentes |
| **Elastic APM** | intégré à Kibana (ADR 0010) | agent propriétaire Elastic, pile ELK obligatoire |
| **AWS X-Ray** | managé sur AWS | lié à AWS, inutilisable en local |

## Décision

**Instrumentation OpenTelemetry, export OTLP/HTTP vers Jaeger.**

- Le code ne dépend que de l'API OpenTelemetry. Le backend est choisi par une variable :
  `OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318`. Sans elle, les traces sont désactivées
  et les spans ne coûtent rien.
- Instrumentation automatique :
  - **FastAPI** : un span serveur par requête, qui continue la trace de l'appelant (en-tête
    W3C `traceparent`) ; `/health` et `/metrics` sont exclus ;
  - **pymongo** : un span par requête MongoDB (entraînement, publisher).
- Spans métier ajoutés à la main :
  - `model.predict` dans `MLPredict` : temps du modèle seul, avec la probabilité en attribut ;
  - `train_model` → `load_training_data`, `fit`, `evaluate`, `mlflow.log_model`,
    `quality_gate`, `save_model` : le job d'entraînement se lit aussi en Gantt.
- **Propagation** : le publisher injecte le contexte dans l'appel HTTP à l'API et dans les
  en-têtes du message RabbitMQ ; l'interface du logisticien le reprend (ADR 0014). Une
  commande = une seule trace, du publisher jusqu'à la notification.
- Chaque réponse de l'API porte l'en-tête `X-Trace-Id`, et chaque log le champ `trace_id`
  (ADR 0010) : alerte → trace → logs.
- Échantillonnage : 100 % en démonstration. En production, sans changer le code :
  `OTEL_TRACES_SAMPLER=parentbased_traceidratio` et `OTEL_TRACES_SAMPLER_ARG=0.1`.
- Jaeger (image `jaegertracing/jaeger:2.20.0`) stocke les traces **en mémoire** ; son
  interface est publiée sur `127.0.0.1:16686`. C'est la dernière version qui sert l'API
  HTTP lue par la source de données Jaeger de Grafana.

## Conséquences

**Positives**

- Le goulot d'étranglement d'une requête lente se lit directement dans Jaeger.
- Changer de backend (Tempo, X-Ray via un collecteur, Elastic) ne touche pas au code.
- Une commande se suit de bout en bout à travers quatre services.

**Négatives / coûts**

- Les traces sont perdues au redémarrage de Jaeger (stockage mémoire).
- Les spans ajoutent quelques microsecondes par requête et du trafic réseau vers Jaeger
  (envoi par lots en arrière-plan).
- Le contexte de trace ne traverse pas MongoDB : le lien ERP → publisher n'est pas tracé.

**Suivi**

- En production : stockage persistant (Elasticsearch ou Cassandra) et rétention limitée,
  ou service managé ; échantillonnage à 10 %.
