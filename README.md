# livraison-express-lite

Prédit si une commande est **éligible à la livraison express** (classification binaire, régression logistique) et expose le modèle via une API FastAPI. Projet du cours *Industrialisation de l'IA dans le cloud* (YNOV Toulouse, M2 Data & IA).

## Fonctionnement en bref

```text
commande JSON ──> OrderEntity ──> pipeline scikit-learn ──> probabilité ──> seuil ──> oui / non
```

L'entraînement (`train`) est un job ; l'API (`serve`) charge un modèle déjà entraîné. Détails : [ARCHITECTURE-livraison-express-lite.md](ARCHITECTURE-livraison-express-lite.md).

## Démarrage rapide

### Avec Docker (recommandé)

```bash
docker compose up --build        # entraîne le modèle dans l'image puis sert l'API sur :8000 (API_PORT=8001 pour changer)
curl http://localhost:8000/health/ready
curl -X POST http://localhost:8000/predict -H "Content-Type: application/json" -d @order.json
```

### En local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m livraison_express_lite train
python -m livraison_express_lite predict --file order.json
python -m livraison_express_lite serve          # http://127.0.0.1:8000/docs
```

## API

| Endpoint | Rôle | Erreur |
|---|---|---|
| `GET /health` | le processus répond | — |
| `GET /health/ready` | le modèle est chargé | 503 si absent |
| `POST /predict` | prédit une commande | 503 si modèle absent |

## Configuration

Variables d'environnement (ou fichier `.env`, voir [.env.example](.env.example)) : `MODEL_PATH`, `MODEL_THRESHOLD`, `MODEL_VERSION`, `LOG_LEVEL`, `RANDOM_SEED`. Aucun secret n'est stocké dans l'image Docker.

## Qualité

```bash
ruff check src tests
pytest
```

La CI GitHub Actions exécute ces deux commandes à chaque push et pull request.

## Versions et contribution

- Versionnement [SemVer](https://semver.org/lang/fr/), journal des changements dans [CHANGELOG.md](CHANGELOG.md).
- Organisation des branches (GitFlow) et conventions : [CONTRIBUTING.md](CONTRIBUTING.md).
- Signalement d'une faille : [SECURITY.md](SECURITY.md). Code de conduite : [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Licence

[MIT](LICENSE).
