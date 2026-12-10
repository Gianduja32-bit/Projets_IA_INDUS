"""Interface en ligne de commande : le point d'entrée non HTTP.

```bash
python -m livraison_express_lite serve                      # démarre l'API
python -m livraison_express_lite train                      # entraîne et sauvegarde le modèle
python -m livraison_express_lite predict --file order.json  # prédiction en local, sans serveur
python -m livraison_express_lite count                      # nombre de commandes disponibles
python -m livraison_express_lite create-api-key --name erp --role user   # rotation des clés
python -m livraison_express_lite publish-orders             # temps réel : commandes -> RabbitMQ
python -m livraison_express_lite logistician                # temps réel : interface du logisticien
```

Pourquoi une CLI en plus de l'API ? Parce que toutes les opérations d'un projet ML ne
sont pas des requêtes HTTP : l'entraînement est ici un **job** (CI, cron),
pas un endpoint. Exposer un `POST /train` serait une erreur d'architecture :
n'importe qui pourrait consommer le CPU/GPU du service de prédiction.

Code de sortie : `0` = succès, `1` = échec, `3` = modèle refusé par le contrôle qualité
(l'ancien modèle reste en service, ADR-0011 ; Airflow marque alors la tâche « skipped »).
Un job en CI qui renvoie 0 après un entraînement raté est un piège silencieux, d'où le
`try/except` central de `main()` qui journalise l'erreur complète et renvoie 1 (la trace
part dans stderr, pas dans un faux succès).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import traceback
from dataclasses import asdict
from pathlib import Path

from livraison_express_lite.config import Settings
from livraison_express_lite.domain.entities import OrderEntity
from livraison_express_lite.domain.exceptions import ModelRejectedError
from livraison_express_lite.observability.structured_logging import configure_logging

logger = logging.getLogger(__name__)

EXIT_MODEL_REJECTED = 3


def build_parser() -> argparse.ArgumentParser:
    """On construit les arguments de la ligne de commande (une sous-commande par usage)."""
    parser = argparse.ArgumentParser(
        prog="livraison_express_lite",
        description="Outils du projet eligibilite-livraison-express.",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)

    serve = subcommands.add_parser("serve", help="Démarrer l'API de prédiction.")
    serve.add_argument("--host", default="127.0.0.1", help="Adresse d'écoute (défaut : %(default)s).")
    serve.add_argument("--port", type=int, default=8000, help="Port d'écoute (défaut : %(default)s).")

    subcommands.add_parser(
        "train",
        help="Entraîner le modèle et écrire ses artefacts (MODEL_PATH).",
    )

    subcommands.add_parser(
        "count",
        help="Afficher le nombre de commandes disponibles (utilisé par l'orchestrateur).",
    )

    create_key = subcommands.add_parser(
        "create-api-key",
        help="Créer une clé d'API (rotation) ; la clé en clair est affichée une seule fois.",
    )
    create_key.add_argument("--name", required=True, help="Client qui utilisera la clé (ex. erp).")
    create_key.add_argument("--role", required=True, choices=["admin", "user"])
    create_key.add_argument(
        "--days", type=int, default=90, help="Durée de validité (défaut : %(default)s jours)."
    )
    create_key.add_argument(
        "--keys-file", default=None, help="Fichier des empreintes (défaut : API_KEYS_FILE)."
    )

    subcommands.add_parser(
        "publish-orders",
        help="Publier en continu les nouvelles commandes du jour dans RabbitMQ (ADR-0014).",
    )

    logistician = subcommands.add_parser(
        "logistician",
        help="Démarrer l'interface web du logisticien (consommateur de la file).",
    )
    logistician.add_argument("--host", default="127.0.0.1", help="Adresse d'écoute (défaut : %(default)s).")
    logistician.add_argument("--port", type=int, default=8090, help="Port d'écoute (défaut : %(default)s).")

    predict = subcommands.add_parser(
        "predict",
        help="Prédire l'éligibilité d'une commande lue dans un fichier JSON.",
    )
    predict.add_argument(
        "--file",
        required=True,
        help="Fichier JSON contenant une commande (champs du schéma OrderFeatures).",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """On renvoie les arguments de la ligne de commande vers les fonctions Python associées
    et on retourne un code (succès = 0, échec = 1).
    """
    args = build_parser().parse_args(argv)
    configure_logging(Settings())
    try:
        if args.command == "serve":
            return _serve(args)
        if args.command == "train":
            return _train()
        if args.command == "count":
            return _count()
        if args.command == "create-api-key":
            return _create_api_key(args)
        if args.command == "publish-orders":
            return _publish_orders()
        if args.command == "logistician":
            return _logistician(args)
        if args.command == "predict":
            return _predict(args.file)
    except KeyboardInterrupt:
        print("Interrompu.", file=sys.stderr)
        return 1
    except Exception:  # fin du processus : trace complète sur stderr, exit 1
        traceback.print_exc()
        return 1
    return 1  # Si aucune condition n'est réunie, on retourne un échec.


def _serve(args: argparse.Namespace) -> int:
    """On lance l'API sur le port 8000 par défaut."""
    import uvicorn

    from .api.app import create_app

    # log_config=None : uvicorn garde notre configuration (logs JSON) ; le journal des accès
    # est écrit par le middleware de l'API, avec le trace_id.
    uvicorn.run(create_app(), host=args.host, port=args.port, log_config=None, access_log=False)
    return 0


def _train() -> int:
    """Entrainement du modèle de machine learning."""
    from .core.core import Core
    from .observability.tracing import configure_tracing

    configure_tracing(Settings())
    started_at = time.perf_counter()
    core = Core()
    logger.info("Début de l'entraînement du modèle")
    try:
        core.train_model()
    except ModelRejectedError as rejection:
        print(f"Modèle refusé, le modèle en service est conservé : {rejection}", file=sys.stderr)
        return EXIT_MODEL_REJECTED
    logger.info("Entraînement terminé avec succès en %.2f s", time.perf_counter() - started_at)
    return 0


def _count() -> int:
    """Afficher sur stdout le nombre de commandes du dépôt (une seule ligne, lisible par un script)."""
    from .infrastructure.order_repository_factory import build_order_repository

    print(build_order_repository(Settings()).count())
    return 0


def _create_api_key(args: argparse.Namespace) -> int:
    """Ajouter l'empreinte d'une nouvelle clé au fichier et afficher la clé sur stdout."""
    from .api.security import add_api_key

    keys_file = args.keys_file or Settings().api_keys_file
    if not keys_file:
        print("Indiquez --keys-file ou API_KEYS_FILE.", file=sys.stderr)
        return 1
    print(add_api_key(keys_file, args.name, args.role, args.days))
    logger.info("Clé d'API créée (client=%s, rôle=%s, validité=%d jours)", args.name, args.role, args.days)
    return 0


def _publish_orders() -> int:
    """Boucle du publisher : nouvelles commandes du jour -> prédiction -> file RabbitMQ."""
    from .infrastructure.order_repository_factory import build_order_repository
    from .observability.tracing import configure_tracing
    from .streaming.broker import QueuePublisher
    from .streaming.publisher import Checkpoint, OrderPublisher, PredictionClient

    settings = Settings()
    configure_tracing(settings)
    publisher = OrderPublisher(
        orders=build_order_repository(settings),
        predictor=PredictionClient(settings.prediction_api_url, settings.prediction_api_key),
        queue=QueuePublisher(
            settings.rabbitmq_url,
            settings.delivery_queue,
            message_ttl_seconds=settings.delivery_message_ttl_hours * 3600,
        ),
        checkpoint=Checkpoint(settings.publisher_checkpoint_file),
        batch_size=settings.publisher_batch_size,
    )
    publisher.run_forever(settings.publisher_poll_seconds)
    return 0


def _logistician(args: argparse.Namespace) -> int:
    """Interface web du logisticien, alimentée par la file des livraisons du jour."""
    import uvicorn

    from .streaming.logistician import create_logistician_app

    # Les flux SSE restent ouverts : on n'attend pas leur fin plus de 2 s à l'arrêt.
    uvicorn.run(
        create_logistician_app(),
        host=args.host,
        port=args.port,
        log_config=None,
        access_log=False,
        timeout_graceful_shutdown=2,
    )
    return 0


def _predict(file_path: str) -> int:
    """Charger le modèle persisté puis prédire une commande JSON."""
    from .core.core import Core

    payload = json.loads(Path(file_path).read_text(encoding="utf-8"))
    order = OrderEntity(**payload)
    core = Core(load_model=True)
    predict_service = core.get_predict_service()

    if predict_service is None:
        print(
            f"Modèle indisponible ({core.get_settings().model_path}) : "
            "lancez `python -m livraison_express_lite train` d'abord.",
            file=sys.stderr,
        )
        return 1

    prediction = predict_service.predict(order)
    print(json.dumps(asdict(prediction), ensure_ascii=False, indent=2))
    return 0
