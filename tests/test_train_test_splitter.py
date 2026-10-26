"""Tests du découpage train/test."""
import pytest

from livraison_express_lite.core.learning.train_test_splitter import TrainTestSplitter
from livraison_express_lite.infrastructure.implementation.dev.order_generator import (
    generate_labeled_orders,
)


def test_split_80_20():
    orders, labels = generate_labeled_orders(n_rows=500)
    X_train, X_test, _, _ = TrainTestSplitter().split(orders, labels)
    assert (len(X_train), len(X_test)) == (400, 100)


def test_split_refuse_tailles_incoherentes():
    orders, labels = generate_labeled_orders(n_rows=50)
    with pytest.raises(ValueError):
        TrainTestSplitter().split(orders, labels[:-1])
