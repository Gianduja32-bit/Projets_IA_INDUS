# Contribuer

Merci de votre intérêt. Ce guide décrit comment proposer une modification.

## Signaler un bug ou proposer une idée

Ouvrez une [issue](../../issues/new/choose) en indiquant : un titre clair, **comment reproduire** le problème, et **la version** concernée.

## Mettre en place l'environnement

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest && ruff check src tests
```

## Organisation des branches (GitFlow)

| Branche | Rôle | Créée depuis | Fusionnée dans |
|---|---|---|---|
| `main` | code publié, chaque commit est une version taguée | — | — |
| `develop` | intégration des fonctionnalités | `main` | — |
| `feature/<sujet>` | une fonctionnalité | `develop` | `develop` |
| `release/<X.Y.Z>` | stabilisation d'une version | `develop` | `main` **et** `develop` |
| `hotfix/<sujet>` | correction urgente de `main` | `main` | `main` **et** `develop` |

Ne poussez jamais directement sur `main` ni `develop` : passez par une pull request.

## Versions

[Semantic Versioning](https://semver.org/lang/fr/) `X.Y.Z` : `X` changement incompatible, `Y` ajout compatible, `Z` correctif. Chaque version est un tag `vX.Y.Z` sur `main`, et publie une image Docker.

## Messages de commit

Format [Conventional Commits](https://www.conventionalcommits.org/fr/) : `feat: ...`, `fix: ...`, `docs: ...`, `test: ...`, `refactor: ...`, `chore: ...`.

## Pull requests

1. Forkez le dépôt, créez `feature/<sujet>` depuis `develop`.
2. Ajoutez ou adaptez les tests ; `pytest` et `ruff check` doivent passer.
3. Mettez à jour [CHANGELOG.md](CHANGELOG.md) (section *Unreleased*, format [Keep a Changelog](https://keepachangelog.com/fr/)).
4. Ouvrez la PR vers `develop` en remplissant le modèle.

## Style du code

- Docstrings et commentaires en français, identifiants en anglais.
- Principes SOLID, KISS, YAGNI, DRY : le contrat des features reste dans `order_feature.py`, les classes concrètes sont choisies dans `core/core.py` uniquement.
- Lint et tri des imports par `ruff` (longueur de ligne 100).

## Code de conduite

La participation implique le respect de notre [code de conduite](CODE_OF_CONDUCT.md).
