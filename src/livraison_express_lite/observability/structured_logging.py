"""Logs structurés en JSON, corrélés aux traces (ADR-0010).

Une ligne de log = un objet JSON. Logstash le lit sans expression `grok` et Elasticsearch
indexe chaque champ : on filtre dans Kibana par `level`, `service`, `status_code`...

Chaque ligne émise pendant une requête porte le `trace_id` et le `span_id` de sa trace.
Depuis une trace lente dans Jaeger, on retrouve dans Kibana tous les logs de cette requête
(`trace_id : "..."`), et inversement.

Champs toujours présents (minimum du cours) : `@timestamp`, `service`, `level`, `message`,
complétés par `logger`, `version` et `environment`. Les champs passés par `extra=` s'ajoutent,
par exemple `http_method`, `http_path`, `status_code`, `duration_ms`.

Le volume est maîtrisé (« ne surchargez pas ») : pas de log pour `/health` ni `/metrics`,
et rotation du fichier à 10 Mo × 3 par service.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

from opentelemetry import trace

from .. import __version__
from ..config import Settings

TEXT_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
_MAX_BYTES = 10 * 1024 * 1024
_BACKUP_COUNT = 3
# Attributs propres à tout LogRecord : le reste vient de `extra=` et part dans le JSON.
_RESERVED_ATTRIBUTES = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {
    "message",
    "asctime",
    "color_message",  # ajouté par uvicorn
}

_configured = False


class JsonFormatter(logging.Formatter):
    """Formate un `LogRecord` en une ligne JSON enrichie du contexte de trace."""

    def __init__(self, service: str, environment: str, version: str = __version__):
        super().__init__()
        self._static_fields = {"service": service, "version": version, "environment": environment}

    def format(self, record: logging.LogRecord) -> str:
        document: dict[str, object] = {
            "@timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **self._static_fields,
        }
        span_context = trace.get_current_span().get_span_context()
        if span_context.is_valid:
            document["trace_id"] = format(span_context.trace_id, "032x")
            document["span_id"] = format(span_context.span_id, "016x")
        document.update(
            {key: value for key, value in vars(record).items() if key not in _RESERVED_ATTRIBUTES}
        )
        if record.exc_info:
            document["error_stack"] = self.formatException(record.exc_info)
        return json.dumps(document, ensure_ascii=False, default=str)


def configure_logging(settings: Settings) -> None:
    """Configurer le logger racine une seule fois par processus.

    - sortie d'erreur standard : texte (lisible) ou JSON selon `LOG_FORMAT` ; stdout reste
      réservé aux résultats de la CLI (`count`, `predict`) ;
    - fichier `LOG_FILE` (facultatif) : toujours en JSON, c'est l'entrée de Logstash.
    """
    global _configured
    if _configured:
        return

    json_formatter = JsonFormatter(settings.otel_service_name, settings.environment)
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(
        json_formatter
        if settings.log_format == "json"
        else logging.Formatter(TEXT_FORMAT, datefmt="%Y-%m-%d %H:%M:%S")
    )
    handlers: list[logging.Handler] = [console]

    if settings.log_file:
        try:
            file_handler = RotatingFileHandler(
                settings.log_file, maxBytes=_MAX_BYTES, backupCount=_BACKUP_COUNT, encoding="utf-8"
            )
        except OSError as error:  # un volume de logs absent ne doit pas empêcher le service
            print(f"LOG_FILE inutilisable ({settings.log_file}) : {error}", file=sys.stderr)
        else:
            file_handler.setFormatter(json_formatter)
            handlers.append(file_handler)

    root = logging.getLogger()
    root.handlers[:] = handlers
    root.setLevel(settings.log_level)
    _configured = True
    logging.getLogger(__name__).debug("Logging configuré (niveau=%s)", settings.log_level)
