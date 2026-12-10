# Politique de sécurité

## Versions supportées

| Version | Supportée |
|---|---|
| dernière version `0.x` publiée | oui |
| versions antérieures | non |

Les fins de support des dépendances (Python, Airflow, images de base) sont suivies dans [docs/fins-de-support.md](docs/fins-de-support.md), à partir d'[endoflife.date](https://endoflife.date).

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

Détail et justification : [ADR 0007](docs/adr/0007-securite-acces-et-secrets.md).

- Aucun secret dans le dépôt ni dans l'image Docker. En prod, les mots de passe, URI et empreintes de clés sont des secrets Docker générés par `scripts/init-secrets.sh` (`secrets/`, ignoré par Git). Ils sont montés dans `/run/secrets/` des seuls services concernés.
- Le seul port publié est celui du reverse proxy nginx :
  - limitation de débit (429) ;
  - corps de requête limité à 16 Ko ;
  - `/metrics` bloqué.
- L'API exige une clé d'API (`X-API-Key`) :
  - seule l'empreinte SHA-256 est stockée ;
  - rôles `user` (prédiction) et `admin` (fiche du modèle) ;
  - expiration à 90 jours et rotation sans redémarrage ;
  - en prod, l'API refuse de démarrer sans fichier de clés.
- MongoDB est authentifiée selon le moindre privilège :
  - l'application lit avec un compte en lecture seule ;
  - seul l'ERP écrit ;
  - l'API ne se connecte pas à la base.
- Les conteneurs tournent :
  - avec un utilisateur non root ;
  - sur un système de fichiers en lecture seule ;
  - sans capability Linux ;
  - avec des limites mémoire.
- Les interfaces d'administration sont liées à `127.0.0.1`.
- La CI n'utilise que le jeton éphémère `GITHUB_TOKEN`, avec des permissions minimales. Dependabot propose chaque semaine les mises à jour des dépendances, des images et des actions.

### Renouveler une clé d'API (rotation)

```bash
.venv/bin/python -m livraison_express_lite create-api-key --name erp --role user --keys-file secrets/api-keys/api_keys.json > secrets/clients/erp.key
```

L'API relit le fichier sans redémarrage. Remettez la nouvelle clé au client : l'ancienne reste valide jusqu'à sa date d'expiration. L'alerte `CleApiBientotExpiree` prévient 7 jours avant.

En cas de fuite, révoquez la clé en retirant sa ligne de `secrets/api-keys/api_keys.json` : le refus est immédiat.

Si des données personnelles ont pu être lues, c'est une **violation de données** au sens du RGPD : prévenez le délégué à la protection des données dans l'heure. La CNIL doit être notifiée dans les 72 heures. La procédure est au § 11 du [dossier RGPD](docs/rgpd.md).
