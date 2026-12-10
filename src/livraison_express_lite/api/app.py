"""API HTTP minimale de livraison express."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .. import __version__
from ..config import Settings
from ..core.core import Core
from ..core.learning.ml_predict import MLPredict
from ..domain.entities import ModelEntity, OrderEntity, PredictionEntity
from ..observability.metrics import (
    HTTP_LATENCY,
    HTTP_REQUESTS,
    observe_api_keys,
    observe_model,
    observe_prediction,
)
from ..observability.structured_logging import configure_logging
from ..observability.tracing import configure_tracing, current_trace_id, instrument_fastapi
from .security import ApiKeyStore, require_role

logger = logging.getLogger(__name__)
access_logger = logging.getLogger("livraison_express_lite.access")

# Routes interrogées en boucle (sonde Docker, Prometheus) : comptées, mais pas journalisées.
_QUIET_ROUTES = {"/health", "/health/ready", "/metrics"}


def _current_predict_service(request: Request) -> MLPredict | None:
    """Service de prédiction à jour : suit un modèle réentraîné sans redémarrer l'API."""
    core = request.app.state.core
    if core is None:
        return None
    core.reload_model_if_updated()
    return core.get_predict_service()


def _route_template(request: Request) -> str:
    """Modèle de la route appelée (`/predict`), pour borner la cardinalité des métriques."""
    route = request.scope.get("route")
    return getattr(route, "path", "non_routee")


def create_app() -> FastAPI:
    """Créer l'API et charger le modèle persistant si disponible.

    Raises:
        RuntimeError: en prod sans fichier de clés d'API : l'API refuse de démarrer
            plutôt que de servir sans contrôle d'accès (ADR-0007).
    """
    settings = Settings()
    if settings.environment == "prod" and not settings.api_keys_file:
        raise RuntimeError("API_KEYS_FILE est obligatoire en prod (contrôle d'accès, ADR-0007)")
    configure_logging(settings)
    configure_tracing(settings)
    # En prod, la documentation interactive n'est pas exposée (surface d'attaque, ADR-0007).
    docs_enabled = settings.environment != "prod"
    api = FastAPI(
        title="Livraison Express Lite",
        version=__version__,
        # Contact du DPO dans la documentation de l'API (RGPD, ADR-0013).
        contact={"name": "Délégué à la protection des données", "email": settings.dpo_email},
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    try:
        api.state.core = Core(load_model=True)
        if api.state.core.get_predict_service() is None:
            logger.warning("API démarrée sans modèle chargé")
    except Exception:
        logger.exception("Impossible de charger le modèle au démarrage de l'API")
        api.state.core = None

    api.state.api_keys = ApiKeyStore(settings.api_keys_file or None)
    if not api.state.api_keys.enabled:
        logger.warning("Contrôle d'accès désactivé (API_KEYS_FILE vide) : développement seulement")

    @api.middleware("http")
    async def observe_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Mesurer chaque requête (métriques SLI), la journaliser et renvoyer son `trace_id`."""
        started_at = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
        finally:
            duration = time.perf_counter() - started_at
            route = _route_template(request)
            HTTP_REQUESTS.labels(request.method, route, str(status_code)).inc()
            HTTP_LATENCY.labels(request.method, route).observe(duration)
            if route not in _QUIET_ROUTES:
                access_logger.info(
                    "%s %s %d",
                    request.method,
                    request.url.path,
                    status_code,
                    extra={
                        "http_method": request.method,
                        "http_path": request.url.path,
                        "status_code": status_code,
                        "duration_ms": round(duration * 1000, 2),
                        "client_ip": request.client.host if request.client else None,
                    },
                )
        trace_id = current_trace_id()
        if trace_id:
            # Le client peut citer cet identifiant : on retrouve sa trace et ses logs.
            response.headers["X-Trace-Id"] = trace_id
        return response

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @api.get("/health/ready", response_model=None)  # dict ou réponse 503
    def health_ready(request: Request) -> dict[str, str] | JSONResponse:
        """Prêt si un modèle est chargé ; 503 sinon (le proxy et Docker attendent)."""
        if _current_predict_service(request) is None:
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "reason": "model_unavailable"},
            )
        return {"status": "ready"}

    @api.post(
        "/predict",
        response_model=PredictionEntity,
        dependencies=[Depends(require_role("user", "admin"))],
    )
    def predict(payload: OrderEntity, request: Request) -> PredictionEntity:
        predict_service = _current_predict_service(request)
        if predict_service is None:
            raise HTTPException(status_code=503, detail="Modèle indisponible")

        prediction = predict_service.predict(payload)
        observe_prediction(prediction.decision, prediction.probability)
        return prediction

    @api.get(
        "/model", response_model=ModelEntity, dependencies=[Depends(require_role("admin"))]
    )
    def model_card(request: Request) -> ModelEntity:
        """Fiche du modèle en service : version, métriques, date d'entraînement (rôle admin)."""
        core = request.app.state.core
        if core is not None:
            core.reload_model_if_updated()
        card = core.get_model_card() if core is not None else None
        if card is None:
            raise HTTPException(status_code=404, detail="Aucune fiche de modèle disponible")
        return card

    @api.get("/metrics", include_in_schema=False)
    def metrics(request: Request) -> Response:
        """Métriques au format Prometheus ; réservé au réseau interne (ADR-0008)."""
        core = request.app.state.core
        if core is not None:
            core.reload_model_if_updated()
        observe_model(
            core.get_model_card() if core else None,
            loaded=core is not None and core.get_predict_service() is not None,
        )
        observe_api_keys(request.app.state.api_keys.expiry_days())
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    instrument_fastapi(api)
    return api


app = create_app()
