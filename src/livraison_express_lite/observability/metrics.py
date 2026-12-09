"""Métriques Prometheus exposées sur `GET /metrics` (ADR-0008 et ADR-0011).

Prometheus vient lire (« scrape ») ces compteurs toutes les 15 s ; Grafana les affiche et les
règles d'alerte (`monitoring/prometheus/alerts.yml`) les comparent aux SLO.

Indicateurs du cours 7 (SLI) calculés à partir de ces métriques :

| SLI            | Requête PromQL (fenêtre 5 min)                                       |
|----------------|----------------------------------------------------------------------|
| disponibilité  | 1 - requêtes 5xx / requêtes totales                                  |
| latence        | `histogram_quantile(0.95, ...http_request_duration_seconds_bucket)`  |
| débit          | `rate(http_requests_total[1m]) * 60` (requêtes par minute)           |
| erreurs        | requêtes 4xx + 5xx / requêtes totales                                |

Le label `route` vaut le **modèle** de route (`/predict`), jamais le chemin brut : un
chemin inventé par un client ne crée pas une nouvelle série (explosion de cardinalité).
"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

from ..domain.entities import ModelEntity

# --- API : disponibilité, latence, débit, erreurs ---
HTTP_REQUESTS = Counter(
    "http_requests_total", "Requêtes HTTP traitées.", ["method", "route", "status"]
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds",
    "Durée de traitement des requêtes HTTP, en secondes.",
    ["method", "route"],
    # Bornes resserrées autour du SLO de latence (0,2 s).
    buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 1.0, 2.5, 5.0),
)

# --- Modèle en service : ce qu'il prédit, et ce qu'il valait à l'entraînement ---
PREDICTIONS = Counter("predictions_total", "Prédictions rendues, par décision.", ["decision"])
PREDICTION_PROBABILITY = Histogram(
    "prediction_probability",
    "Probabilité d'éligibilité à l'express prédite.",
    buckets=tuple(round(step / 10, 1) for step in range(1, 11)),
)
MODEL_LOADED = Gauge("model_loaded", "1 si un modèle est chargé, 0 sinon.")
MODEL_INFO = Gauge(
    "model_info", "Version du modèle en service (la valeur vaut toujours 1).", ["model_version"]
)
MODEL_EVALUATION = Gauge(
    "model_evaluation_metric",
    "Métrique du modèle en service, mesurée sur le jeu de test à l'entraînement.",
    ["metric"],
)
MODEL_TRAINED_AT = Gauge(
    "model_trained_timestamp_seconds", "Date d'entraînement du modèle en service (epoch)."
)


# --- Sécurité : accès refusés et clés bientôt expirées (ADR-0007) ---
AUTH_FAILURES = Counter(
    "api_auth_failures_total", "Requêtes refusées par le contrôle d'accès, par raison.", ["reason"]
)
API_KEY_EXPIRY_DAYS = Gauge(
    "api_key_expiry_days", "Jours restants avant l'expiration de chaque clé d'API.", ["name", "role"]
)


def observe_model(card: ModelEntity | None, loaded: bool) -> None:
    """Mettre à jour les jauges du modèle en service à partir de sa fiche (model card)."""
    MODEL_LOADED.set(1 if loaded else 0)
    MODEL_INFO.clear()
    MODEL_EVALUATION.clear()
    if card is None:
        return
    MODEL_INFO.labels(card.model_version).set(1)
    for name, value in card.metrics.items():
        MODEL_EVALUATION.labels(name).set(value)
    if card.trained_at is not None:
        MODEL_TRAINED_AT.set(card.trained_at.timestamp())


def observe_prediction(decision: str, probability: float) -> None:
    """Compter une prédiction : la part de « oui » sert à détecter une dérive (ADR-0011)."""
    PREDICTIONS.labels(decision).inc()
    PREDICTION_PROBABILITY.observe(probability)


def observe_api_keys(expiry_days: dict[tuple[str, str], int]) -> None:
    """Publier les jours restants de chaque clé `(nom, rôle)` : alerte à moins de 7 jours."""
    API_KEY_EXPIRY_DAYS.clear()
    for (name, role), days in expiry_days.items():
        API_KEY_EXPIRY_DAYS.labels(name, role).set(days)
