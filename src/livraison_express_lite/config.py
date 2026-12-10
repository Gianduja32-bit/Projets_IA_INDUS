"""Configuration de l'application, lue depuis l'environnement.

Ce fichier implémente le principe « la configuration vient de l'environnement »
(12-factor) : aucun secret, aucune URL de base de données et aucun chemin de modèle
n'est écrit en dur dans le code métier. Les valeurs sont lues, par ordre de priorité :

1. les variables d'environnement ;
2. le fichier `.env` (poste de développement, voir `.env.example`) ;
3. les **secrets Docker** montés dans `/run/secrets` (un fichier par valeur, nommé comme le
   champ, ex. `/run/secrets/order_repository_url`). C'est ainsi que la prod reçoit ses mots de
   passe : ni dans l'image, ni dans `.env`, ni dans `docker-compose.prod.yml` (ADR-0007).
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_SECRETS_DIR = Path("/run/secrets")


class Settings(BaseSettings):
    """Configuration de l'application.

    Les noms de champs correspondent aux clés de `.env.example`. Avec
    `SettingsConfigDict(env_file=".env")`, pydantic lit les variables d'environnement
    en priorité sur le fichier `.env`.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        # Une clé vide dans `.env` (voir `.env.example`) signifie « valeur par défaut ».
        env_ignore_empty=True,
        # Absent hors conteneur : on ne le déclare que s'il existe (sinon pydantic avertit).
        secrets_dir=_SECRETS_DIR if _SECRETS_DIR.is_dir() else None,
    )

    # Graine aléatoire
    random_seed: int = 42
    # local | test | prod
    environment: str = "local"
    # Chemin du .joblib écrit par la cellule 41 du notebook.
    model_path: str = "notebooks/artifacts/express_delivery_model.joblib"
    # URI MLflow du modèle à charger (ex. runs:/<run_id>/model).
    mlflow_model_uri: str = ""
    # Seuil de décision qui transforme une probabilité en oui/non (cellule 31).
    model_threshold: float = 0.5
    # Chaîne de connexion de l'OrderRepository : "memory://" ou "mongodb://hôte:27017" (ADR-0006).
    order_repository_url: str = "memory://"
    mongo_database: str = "livraison_express"
    mongo_collection: str = "orders"
    # DEBUG | INFO | WARNING | ERROR
    log_level: str = "INFO"
    # Version du modèle servi (provisoire, voir ADR-0002).
    model_version: str = "1.0.0"

    # --- Contrôle qualité avant publication d'un modèle (ADR-0011) ---
    # ROC AUC minimale d'un modèle publiable.
    model_min_roc_auc: float = 0.70
    # Baisse de ROC AUC tolérée par rapport au modèle en service.
    model_max_roc_auc_drop: float = 0.02

    # --- Observabilité (ADR-0008 à 0010) ---
    # text (lisible, poste de développement) | json (structuré, conteneurs)
    log_format: str = "text"
    # Fichier de logs JSON lu par Logstash ; vide = sortie standard uniquement.
    log_file: str = ""
    # Nom du service dans les traces et les logs (variable standard OpenTelemetry).
    otel_service_name: str = "livraison-express-lite"
    # Collecteur OTLP/HTTP, ex. http://jaeger:4318 ; vide = traces désactivées.
    otel_exporter_otlp_endpoint: str = ""

    # --- Sécurité (ADR-0007) ---
    # Fichier des empreintes de clés d'API (secret Docker) ; vide = contrôle d'accès désactivé.
    api_keys_file: str = ""

    # --- Données personnelles (RGPD, ADR-0013) ---
    # Contact du délégué à la protection des données (DPO), affiché en bas de l'interface du
    # logisticien et dans la documentation de l'API. Le domaine `.example` est réservé.
    dpo_email: str = "dpo@livraison-express.example"

    # --- Temps réel : file des livraisons du jour (ADR-0014) ---
    # URL AMQP de RabbitMQ (secret Docker en prod : elle contient le mot de passe).
    rabbitmq_url: str = "amqp://localhost:5672/%2F"
    # File durable (quorum) lue par l'interface du logisticien.
    delivery_queue: str = "livraisons_du_jour"
    # Durée de vie d'une livraison non lue dans la file (RGPD, ADR-0013) ; 0 = illimitée.
    delivery_message_ttl_hours: float = 24.0
    # API de prédiction appelée par le publisher, et sa clé d'API (rôle user, secret Docker).
    prediction_api_url: str = "http://localhost:8000"
    prediction_api_key: str = ""
    # Dernière commande publiée, pour reprendre après un redémarrage ; vide = en mémoire.
    publisher_checkpoint_file: str = ""
    # Intervalle entre deux lectures des nouvelles commandes, et taille maximale d'un lot.
    publisher_poll_seconds: float = 2.0
    publisher_batch_size: int = 50
