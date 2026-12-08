"""Tests de l'observabilité : logs JSON corrélés, métriques Prometheus, model card."""
import json
import logging
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider

from livraison_express_lite.api.app import create_app
from livraison_express_lite.domain.entities import ModelEntity
from livraison_express_lite.infrastructure.implementation.dev.in_memory_model_repository import (
    FileModelRepository,
)
from livraison_express_lite.observability.structured_logging import JsonFormatter


def _record(message: str, **extra) -> logging.LogRecord:
    record = logging.LogRecord("test", logging.INFO, __file__, 1, message, None, None)
    record.__dict__.update(extra)
    return record


def test_log_json_contient_les_champs_minimum_et_les_extras():
    line = JsonFormatter("livraison-api", "test").format(_record("POST /predict", status_code=200))
    document = json.loads(line)
    assert {"@timestamp", "service", "level", "message", "version"} <= document.keys()
    assert document["service"] == "livraison-api"
    assert document["status_code"] == 200
    assert "trace_id" not in document  # hors d'une trace


def test_log_json_porte_le_trace_id_de_la_trace_en_cours():
    tracer = TracerProvider().get_tracer("test")
    with tracer.start_as_current_span("requete") as span:
        document = json.loads(JsonFormatter("api", "test").format(_record("dans la trace")))
    assert document["trace_id"] == format(span.get_span_context().trace_id, "032x")
    assert len(document["span_id"]) == 16


def test_metrics_expose_les_sli_et_l_etat_du_modele():
    client = TestClient(create_app())
    client.get("/health")
    body = client.get("/metrics").text
    assert 'http_requests_total{method="GET",route="/health",status="200"}' in body
    assert "http_request_duration_seconds_bucket" in body
    assert "model_loaded" in body


def test_model_card_relue_a_l_identique(tmp_path):
    repository = FileModelRepository(str(tmp_path / "model.joblib"))
    card = ModelEntity(
        project="p", model_version="1.2.3", model_type="LogisticRegression", task="t",
        target="express_eligible", threshold=0.5, features=["hour"], metrics={"roc_auc": 0.8},
        trained_at=datetime(2026, 12, 8, tzinfo=timezone.utc),
    )
    repository.save({"fake": "model"}, card)
    assert FileModelRepository(str(tmp_path / "model.joblib")).load_card() == card
