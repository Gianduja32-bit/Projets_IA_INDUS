# syntax=docker/dockerfile:1

# ---- Étape 1 : build (image lourde : dépendances et paquet de l'application) ----
FROM python:3.13-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /build

# Les dépendances d'abord : cette couche reste en cache tant que requirements.txt ne change pas.
COPY requirements.txt .
RUN python -m venv /opt/venv && /opt/venv/bin/pip install -r requirements.txt

COPY pyproject.toml README.md ./
COPY src ./src
RUN /opt/venv/bin/pip install --no-deps .

# Pas d'entraînement ici : entraîner est un job d'exécution (service `trainer`), pas une étape
# de construction. L'image ne contient donc aucun modèle ni aucune donnée.


# ---- Étape de test (optionnelle) : docker build --target test . ----
FROM builder AS test
RUN /opt/venv/bin/pip install pytest httpx mongomock
COPY tests ./tests
COPY order.json ./
RUN /opt/venv/bin/python -m pytest -q


# ---- Étape finale : image minimale pour la production ----
# Sans tests, sans pip/requirements, sans .git, sans .env, sans documentation.
FROM python:3.13-slim AS runtime
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    MODEL_PATH=/data/model/express_delivery_model.joblib

# Utilisateur non privilégié (rootless).
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin app

COPY --from=builder /opt/venv /opt/venv
# Volumes partagés, créés ici pour appartenir à l'utilisateur app (le reste est en lecture seule) :
#   /data                : modèle et runs MLflow (trainer -> api) ;
#   /var/log/livraison   : logs JSON lus par Logstash (ADR-0010) ;
#   /var/lib/livraison   : dernière commande publiée par le publisher temps réel (ADR-0012).
RUN mkdir /data /var/log/livraison /var/lib/livraison \
    && chown app /data /var/log/livraison /var/lib/livraison
WORKDIR /app
USER app

# Seul le port de l'API est exposé.
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200 else 1)"

# Les variables d'environnement (MODEL_THRESHOLD, LOG_LEVEL...) sont passées à `docker run -e`.
CMD ["python", "-m", "livraison_express_lite", "serve", "--host", "0.0.0.0", "--port", "8000"]
