"""Tests du choix de l'implémentation d'OrderRepository."""
import pytest

from livraison_express_lite.config import Settings
from livraison_express_lite.infrastructure.implementation.dev.in_memory_order_repository import (
    InMemoryOrderRepository,
)
from livraison_express_lite.infrastructure.order_repository_factory import build_order_repository


def test_memory_par_defaut():
    assert isinstance(build_order_repository(Settings(order_repository_url="memory://")),
                      InMemoryOrderRepository)


def test_url_inconnue_refusee():
    with pytest.raises(ValueError):
        build_order_repository(Settings(order_repository_url="redis://localhost"))
