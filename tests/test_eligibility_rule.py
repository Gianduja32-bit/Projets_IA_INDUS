"""Tests de la règle qui fabrique le label des commandes de l'ERP."""
from livraison_express_lite.domain.eligibility_rule import eligibility_probability, label_order
from livraison_express_lite.domain.entities import OrderEntity


def _order(**overrides) -> OrderEntity:
    values = dict(
        order_id="ERP-00000001", hour=10, day_of_week=2, weekend=0, distance_km=5.0,
        order_value_eur=80.0, weight_kg=2.0, stock_available=1, preparation_time_min=15.0,
        carrier_capacity=40.0, weather="clear", delivery_zone="centre", customer_type="business",
    )
    return OrderEntity(**(values | overrides))


def test_label_reproductible():
    assert label_order(_order()) == label_order(_order())


def test_commande_facile_plus_probable_que_commande_difficile():
    easy = _order()
    hard = _order(distance_km=40.0, stock_available=0, delivery_zone="rural", weather="snow")
    assert eligibility_probability(easy) > eligibility_probability(hard)


def test_valeurs_manquantes_toleres():
    order = _order(weekend=None, preparation_time_min=None)
    assert 0.0 <= eligibility_probability(order) <= 1.0
