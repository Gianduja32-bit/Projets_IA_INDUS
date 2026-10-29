# Orchestrateur Airflow qui réentraîne le modèle quand assez de nouvelles commandes sont arrivées.
# Contexte de build : la racine du dépôt (docker compose ... build, voir docker-compose.prod.yml).
FROM apache/airflow:2.10.5-python3.12

# L'application vit dans son propre venv : ses dépendances (pandas, scikit-learn, SQLAlchemy 2...)
# ne doivent pas entrer en conflit avec celles, épinglées, d'Airflow.
USER airflow
RUN python -m venv /home/airflow/app-venv
COPY --chown=airflow:0 requirements.txt pyproject.toml README.md /tmp/app/
COPY --chown=airflow:0 src /tmp/app/src
RUN /home/airflow/app-venv/bin/pip install --no-cache-dir -r /tmp/app/requirements.txt \
 && /home/airflow/app-venv/bin/pip install --no-cache-dir --no-deps /tmp/app \
 && rm -rf /tmp/app

COPY --chown=airflow:0 orchestrator/dags /opt/airflow/dags

# /data : volume partagé avec le service api (modèle) ; /airflow-db : base de métadonnées Airflow.
USER root
RUN mkdir -p /data /airflow-db && chown airflow:0 /data /airflow-db && chmod g+rwx /data /airflow-db
USER airflow
