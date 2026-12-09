"""Traces distribuées avec OpenTelemetry, exportées vers Jaeger en OTLP/HTTP (ADR-0009).

Une trace suit une requête de bout en bout ; chaque étape est un *span* chronométré
(diagramme de Gantt dans Jaeger). On y voit où part le temps : appel HTTP, prédiction du
modèle, requête MongoDB, publication RabbitMQ...

Les traces sont **désactivées par défaut** : elles ne s'activent que si
`OTEL_EXPORTER_OTLP_ENDPOINT` est défini (ex. `http://jaeger:4318`). Sinon, OpenTelemetry
utilise une implémentation vide qui ne coûte rien : tests et poste de développement n'ont pas
besoin de Jaeger, et le code applicatif crée ses spans sans condition.

Échantillonnage : 100 % par défaut. En production, les variables standard
`OTEL_TRACES_SAMPLER=parentbased_traceidratio` et `OTEL_TRACES_SAMPLER_ARG=0.1` n'en gardent
que 10 %, sans changer le code.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from opentelemetry import trace

from .. import __version__
from ..config import Settings

if TYPE_CHECKING:  # import réservé au typage : FastAPI n'est chargé que par l'API
    from fastapi import FastAPI

logger = logging.getLogger(__name__)

_enabled = False


def configure_tracing(settings: Settings) -> bool:
    """Installer l'export des traces vers le collecteur OTLP ; renvoie `True` si actif."""
    global _enabled
    if _enabled or not settings.otel_exporter_otlp_endpoint:
        return _enabled

    # Imports locaux : rien n'est chargé quand les traces sont désactivées.
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.pymongo import PymongoInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource.create(
        {
            "service.name": settings.otel_service_name,
            "service.version": __version__,
            "deployment.environment": settings.environment,
        }
    )
    provider = TracerProvider(resource=resource)
    endpoint = settings.otel_exporter_otlp_endpoint.rstrip("/") + "/v1/traces"
    # Envoi par lots en arrière-plan : la requête n'attend jamais Jaeger.
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)

    # Middleware : chaque requête MongoDB devient un span (connexions entre services).
    PymongoInstrumentor().instrument()
    _enabled = True
    logger.info("Traces OpenTelemetry exportées vers %s", endpoint)
    return True


def instrument_fastapi(app: FastAPI) -> None:
    """Créer un span serveur par requête HTTP, en continuant la trace de l'appelant.

    L'en-tête W3C `traceparent` envoyé par l'appelant (ex. le publisher du streaming) est lu :
    les deux services partagent la même trace. `/health` et `/metrics` sont exclus.
    """
    if not _enabled:
        return
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(app, excluded_urls="health,metrics")


def current_trace_id() -> str | None:
    """Identifiant de la trace en cours (32 caractères hexadécimaux), ou `None`."""
    span_context = trace.get_current_span().get_span_context()
    return format(span_context.trace_id, "032x") if span_context.is_valid else None
