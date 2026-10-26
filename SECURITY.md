# Politique de sécurité

## Versions supportées

| Version | Supportée |
|---|---|
| dernière version `0.x` publiée | oui |
| versions antérieures | non |

Les cycles de vie des dépendances (Python, images de base) sont à suivre sur [endoflife.date](https://endoflife.date).

## Signaler une vulnérabilité

**N'ouvrez pas d'issue publique.** Utilisez le signalement privé de GitHub : onglet *Security* → *Report a vulnerability* du dépôt.

Merci d'indiquer : la version concernée, les étapes de reproduction, l'impact estimé.

## Délais visés

| Étape | Délai |
|---|---|
| Accusé de réception | 5 jours ouvrés |
| Évaluation et sévérité | 10 jours ouvrés |
| Correctif pour une faille critique ou haute | 30 jours |

Une faille confirmée donne lieu à un correctif en `hotfix/`, une nouvelle version patch, une mention dans [CHANGELOG.md](CHANGELOG.md) et, si pertinent, une demande d'identifiant [CVE](https://www.cve.org/).

## Bonnes pratiques du projet

- Aucun secret dans le dépôt ni dans l'image Docker : variables d'environnement injectées à l'exécution.
- Conteneur exécuté par un utilisateur non-root, système de fichiers en lecture seule, un seul port exposé (8000).
