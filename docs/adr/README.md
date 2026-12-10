# Journal des décisions d'architecture (ADR)

Un **ADR** (Architecture Decision Record) documente une décision d'architecture
importante : le problème posé, les options étudiées, la décision retenue et ses
conséquences. Chaque décision = un fichier numéroté, immuable une fois accepté
(on ne réécrit pas un ADR : on en publie un nouveau qui le remplace).

## Structure d'un ADR

- **Statut** : Proposé · Accepté · Remplacé par ADR-NNNN
- **Contexte** : le problème et les contraintes
- **Options envisagées** : alternatives, avantages / inconvénients
- **Décision** : l'option retenue et pourquoi
- **Conséquences** : effets positifs, coûts, points de suivi

## Index

| N° | Titre | Cours | Statut |
|----|-------|-------|--------|
| [0001](0001-stockage-des-commandes.md) | Stockage des commandes | 1 | Accepté, précisé par 0006 |
| [0002](0002-stockage-des-artefacts-de-modeles.md) | Stockage des artefacts de modèles | 1 | Accepté |
| [0003](0003-plateforme-de-deploiement.md) | Plateforme de déploiement et sécurisation | 2 | Accepté, complété par 0007 |
| [0004](0004-cloud-on-premise-ou-local.md) | Cloud, on-premise ou local ? | 2 | Accepté, chiffré par 0012 |
| [0005](0005-strategie-de-deploiement.md) | Stratégie de déploiement | 2 | Accepté, complété par 0011 |
| [0006](0006-source-des-donnees-mongodb.md) | Source des données d'entraînement : MongoDB | 4 | Accepté |
| [0007](0007-securite-acces-et-secrets.md) | Sécurité : entrées, sorties, accès aux données et secrets | 2 | Accepté |
| [0008](0008-monitoring-metriques.md) | Monitoring : métriques (Prometheus, Grafana) | 7 | Accepté |
| [0009](0009-monitoring-traces.md) | Monitoring : traces (OpenTelemetry, Jaeger) | 7 | Accepté |
| [0010](0010-monitoring-logs.md) | Monitoring : logs (JSON, ELK) | 7 | Accepté, complété par 0013 |
| [0011](0011-monitoring-performance-ml.md) | Monitoring : performance du Machine Learning | 7 | Accepté |
| [0012](0012-estimation-des-couts.md) | Estimation des coûts | 8 | Accepté |
| [0013](0013-donnees-personnelles.md) | Données personnelles : identification et prise en compte dans l'architecture | 8 | Accepté |
| [0014](0014-temps-reel-file-des-livraisons.md) | Temps réel : file des livraisons du jour (RabbitMQ) | 6 | Accepté, complété par 0013 |

L'ADR temps réel portait le numéro 0012 jusqu'à la version 0.3.x. Il a été renuméroté 0014
pour que les deux ADR demandés au cours 8 gardent les numéros 0012 et 0013 du sujet.
