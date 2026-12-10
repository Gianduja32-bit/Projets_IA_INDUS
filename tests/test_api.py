"""Tests de l'API : liveness, readiness et prédiction."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

from livraison_express_lite.api.app import create_app
from livraison_express_lite.config import Settings

ORDER = json.loads((Path(__file__).parents[1] / "order.json").read_text(encoding="utf-8"))


def test_health_toujours_ok():
    assert TestClient(create_app()).get("/health").json() == {"status": "ok"}


def test_contact_du_dpo_dans_la_documentation():
    contact = TestClient(create_app()).get("/openapi.json").json()["info"]["contact"]
    assert contact["email"] == Settings().dpo_email


def test_predict_ou_503_si_modele_absent():
    client = TestClient(create_app())
    ready = client.get("/health/ready").status_code
    expected = 200 if ready == 200 else 503
    assert client.post("/predict", json=ORDER).status_code == expected
