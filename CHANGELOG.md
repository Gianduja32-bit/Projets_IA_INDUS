# Changelog

Format [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versionnement [SemVer](https://semver.org/lang/fr/).

## [Unreleased]

## [0.1.0] - 2026-10-26

### Added
- Package `livraison_express_lite` : entraînement, prédiction, CLI (`train`, `predict`, `serve`) et API FastAPI (`/health`, `/health/ready`, `/predict`).
- Configuration par environnement (`pydantic-settings`, `.env.example`).
- Tests `pytest`, lint `ruff`.
- Dockerfile multi-stage non-root, `docker-compose.yml`.
- GitHub Actions : CI (lint + tests) et publication de l'image sur GHCR à chaque release.
- Fichiers de collaboration : README, CONTRIBUTING, LICENSE (MIT), SECURITY, CODE_OF_CONDUCT.

### Changed
- Remplacement du package `express_delivery` par la correction du cours (`livraison_express_lite`).

[Unreleased]: https://github.com/Gianduja32-bit/Projets_IA_INDUS/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Gianduja32-bit/Projets_IA_INDUS/releases/tag/v0.1.0
