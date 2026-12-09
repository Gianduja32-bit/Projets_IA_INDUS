"""Tests du contrôle d'accès : clés d'API hachées, rôles, expiration et rotation (ADR-0007)."""
import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from livraison_express_lite.api.app import create_app
from livraison_express_lite.api.security import ApiKeyStore, add_api_key, hash_api_key

ORDER = json.loads((Path(__file__).parents[1] / "order.json").read_text(encoding="utf-8"))


def test_seule_l_empreinte_est_stockee(tmp_path):
    keys_file = tmp_path / "api_keys.json"
    key = add_api_key(str(keys_file), "erp", "user")
    content = keys_file.read_text()
    assert key not in content
    assert hash_api_key(key) in content


def test_cle_valide_inconnue_absente_ou_expiree(tmp_path):
    keys_file = str(tmp_path / "api_keys.json")
    key = add_api_key(keys_file, "erp", "user", days=90)
    store = ApiKeyStore(keys_file)
    assert store.authenticate(key)[0].role == "user"
    assert store.authenticate("mauvaise-cle") == (None, "unknown")
    assert store.authenticate(None) == (None, "missing")
    assert store.authenticate(key, today=date.today() + timedelta(days=91)) == (None, "expired")


def test_rotation_sans_redemarrage(tmp_path):
    keys_file = str(tmp_path / "api_keys.json")
    old_key = add_api_key(keys_file, "erp", "user", days=5)
    store = ApiKeyStore(keys_file)
    assert store.authenticate(old_key)[1] == "ok"
    new_key = add_api_key(keys_file, "erp", "user", days=90)
    assert store.authenticate(new_key)[1] == "ok"  # fichier relu
    assert store.authenticate(old_key)[1] == "ok"  # l'ancienne reste valide jusqu'à expiration
    assert store.expiry_days()[("erp", "user")] >= 89  # la plus récente fait foi


def test_role_inconnu_refuse(tmp_path):
    with pytest.raises(ValueError):
        add_api_key(str(tmp_path / "api_keys.json"), "x", "superadmin")


@pytest.fixture
def secured_client(tmp_path, monkeypatch):
    keys_file = str(tmp_path / "api_keys.json")
    keys = {
        "user": add_api_key(keys_file, "erp", "user"),
        "admin": add_api_key(keys_file, "ops", "admin"),
    }
    monkeypatch.setenv("API_KEYS_FILE", keys_file)
    return TestClient(create_app()), keys


def test_sondes_publiques_mais_predict_protege(secured_client):
    client, keys = secured_client
    assert client.get("/health").status_code == 200
    assert client.post("/predict", json=ORDER).status_code == 401
    bad = client.post("/predict", json=ORDER, headers={"X-API-Key": "inconnue"})
    assert bad.status_code == 401
    ok = client.post("/predict", json=ORDER, headers={"X-API-Key": keys["user"]})
    assert ok.status_code in (200, 503)  # 503 si aucun modèle n'est entraîné localement


def test_fiche_du_modele_reservee_aux_admins(secured_client):
    client, keys = secured_client
    assert client.get("/model", headers={"X-API-Key": keys["user"]}).status_code == 403
    assert client.get("/model", headers={"X-API-Key": keys["admin"]}).status_code in (200, 404)


def test_refus_comptes_dans_les_metriques(secured_client):
    client, _ = secured_client
    client.post("/predict", json=ORDER)
    body = client.get("/metrics").text
    assert 'api_auth_failures_total{reason="missing"}' in body
    assert 'api_key_expiry_days{name="erp",role="user"}' in body


def test_prod_refuse_de_demarrer_sans_cles(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "prod")
    monkeypatch.delenv("API_KEYS_FILE", raising=False)
    with pytest.raises(RuntimeError, match="API_KEYS_FILE"):
        create_app()


def test_fichier_illisible_garde_les_cles_connues(tmp_path):
    keys_file = tmp_path / "api_keys.json"
    key = add_api_key(str(keys_file), "erp", "user")
    store = ApiKeyStore(str(keys_file))
    assert store.authenticate(key)[1] == "ok"
    keys_file.write_text('[{"name": "erp", "role"')  # écriture interrompue
    assert store.authenticate(key)[1] == "ok"  # pas d'erreur 500, pas de clé perdue
