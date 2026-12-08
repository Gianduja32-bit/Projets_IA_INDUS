"""DAG de réentraînement du modèle d'éligibilité à la livraison express.

Principe du cours : l'entraînement est un processus d'exécution, pas de construction. On
réentraîne dès qu'on a suffisamment de nouvelles données, pas à chaque déploiement.

    count_orders -> enough_new_orders -> train_model -> remember_count

- `count_orders`     : nombre de commandes dans la base (CLI de l'application).
- `enough_new_orders`: court-circuite si moins de MIN_NEW_ORDERS nouvelles commandes depuis
                       le dernier entraînement.
- `train_model`      : lance `python -m livraison_express_lite train` ; le modèle est écrit
                       dans le volume partagé et l'API le recharge toute seule. S'il est refusé
                       par le contrôle qualité (code de sortie 3, ADR-0011), la tâche est
                       marquée « skipped » et le modèle en service est conservé.
- `remember_count`   : mémorise le nombre de commandes vues (Variable Airflow).

L'application s'exécute dans son venv (`APP_PYTHON`), isolé de celui d'Airflow.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.models import Variable
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator, ShortCircuitOperator

logger = logging.getLogger(__name__)

APP_PYTHON = "/home/airflow/app-venv/bin/python"
EXIT_MODEL_REJECTED = 3  # voir livraison_express_lite.cli
MIN_NEW_ORDERS = int(os.getenv("MIN_NEW_ORDERS", "500"))
RETRAIN_SCHEDULE = os.getenv("RETRAIN_SCHEDULE", "@hourly")
LAST_COUNT_VARIABLE = "last_training_orders_count"


def enough_new_orders(ti) -> bool:
    """Vrai si assez de commandes sont arrivées depuis le dernier entraînement."""
    current = int(ti.xcom_pull(task_ids="count_orders"))
    last = int(Variable.get(LAST_COUNT_VARIABLE, default_var=0))
    new_orders = current - last
    logger.info("Commandes : %d (dernier entraînement : %d, nouvelles : %d, seuil : %d)",
                current, last, new_orders, MIN_NEW_ORDERS)
    return new_orders >= MIN_NEW_ORDERS


def remember_count(ti) -> None:
    Variable.set(LAST_COUNT_VARIABLE, ti.xcom_pull(task_ids="count_orders"))


with DAG(
    dag_id="retrain_livraison_express",
    description="Réentraîne le modèle quand assez de nouvelles commandes sont arrivées",
    schedule=RETRAIN_SCHEDULE,
    start_date=datetime(2026, 10, 1),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=False,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=2)},
    tags=["ml", "livraison-express"],
) as dag:
    count_orders = BashOperator(
        task_id="count_orders",
        bash_command=f"set -o pipefail; {APP_PYTHON} -m livraison_express_lite count 2>&1 | tail -n 1",
        append_env=True,
    )
    check = ShortCircuitOperator(task_id="enough_new_orders", python_callable=enough_new_orders)
    train_model = BashOperator(
        task_id="train_model",
        # MLflow écrit ses artefacts dans ./mlruns : on travaille dans le volume inscriptible.
        bash_command=f"cd /data && {APP_PYTHON} -m livraison_express_lite train",
        append_env=True,
        # Modèle refusé : pas une panne, on ne relance pas (retries) un entraînement identique.
        skip_on_exit_code=EXIT_MODEL_REJECTED,
    )
    remember = PythonOperator(
        task_id="remember_count", python_callable=remember_count
    )

    count_orders >> check >> train_model >> remember
