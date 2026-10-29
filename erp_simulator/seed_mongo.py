"""Charge un jeu de commandes ERP dans MongoDB uniquement (environnement de test).

Réutilise `OrderGenerator` et `MongoWriter` du simulateur du cours, sans PostgreSQL.
Idempotent : les commandes sont upsertées par `order_id`.
"""

from __future__ import annotations

import logging
import os
from datetime import date

from generator import OrderGenerator
from storage import MongoWriter

logging.basicConfig(level="INFO", format="%(asctime)s %(levelname)s [seed] %(message)s")
logger = logging.getLogger("seed")


def main() -> None:
    count = int(os.getenv("SEED_ORDERS", "2000"))
    writer = MongoWriter(os.environ["MONGO_URI"])
    try:
        orders = OrderGenerator().recent_history(count, date.today(), first_sequence=1)
        logger.info("%d commandes upsertées dans MongoDB.", writer.write(orders))
    finally:
        writer.close()


if __name__ == "__main__":
    main()
