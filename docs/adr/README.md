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
| [0003](0003-plateforme-de-deploiement.md) | Plateforme de déploiement et sécurisation | 2 | Accepté |
| [0004](0004-cloud-on-premise-ou-local.md) | Cloud, on-premise ou local ? | 2 | Accepté |
| [0005](0005-strategie-de-deploiement.md) | Stratégie de déploiement | 2 | Accepté |
| [0006](0006-source-des-donnees-mongodb.md) | Source des données d'entraînement : MongoDB | 4 | Accepté |
