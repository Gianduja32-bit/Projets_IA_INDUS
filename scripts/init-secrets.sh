#!/usr/bin/env bash
# Génère les secrets de l'environnement de prod dans ./secrets/ (ADR-0007).
#
#   ./scripts/init-secrets.sh
#
# Idempotent : un secret déjà présent n'est jamais écrasé. Relancer le script après une mise à
# jour du projet ajoute seulement les secrets manquants (ex. ceux d'un nouveau service).
#
# Les secrets ne sont jamais versionnés (.gitignore) ni copiés dans l'image (.dockerignore) :
# Docker Compose monte chaque fichier en lecture seule dans /run/secrets/ des seuls services
# qui en ont besoin. En cloud, AWS Secrets Manager remplace ce dossier (ADR-0004).
#
# Contenu :
#   mongo_root_password, mongo_app_password, mongo_erp_password  mots de passe MongoDB
#   order_repository_url   URI de lecture de l'application (utilisateur app_reader)
#   erp_mongo_uri          URI d'écriture de l'ERP (utilisateur erp_writer)
#   postgres_password, erp_postgres_dsn  base PostgreSQL de l'ERP simulé (profil erp)
#   rabbitmq.conf, rabbitmq_url  compte du broker RabbitMQ et URL AMQP des clients (profil streaming)
#   grafana_admin_password mot de passe de l'utilisateur admin de Grafana
#   api-keys/api_keys.json empreintes SHA-256 des clés d'API (dossier monté dans l'API)
#   clients/<nom>.key      clés d'API en clair, à remettre à chaque client (erp, admin, publisher)
#
# Rotation d'une clé d'API (90 jours) :
#   .venv/bin/python -m livraison_express_lite create-api-key --name erp --role user \
#     --keys-file secrets/api-keys/api_keys.json > secrets/clients/erp.key
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-.venv/bin/python}"
DIR=secrets

random() { openssl rand -hex 24; }

# Un groupe = un mot de passe et les fichiers qui le contiennent : on ne crée un groupe que
# s'il est entièrement absent, pour que mots de passe et URI restent cohérents.
missing() {
  local file present=0
  for file in "$@"; do
    [ -e "$DIR/$file" ] && present=$((present + 1))
  done
  if [ "$present" -eq 0 ]; then
    echo "  + $*"
    return 0
  fi
  if [ "$present" -lt "$#" ]; then
    echo "  ! groupe incomplet, laissé tel quel (à vérifier) : $*" >&2
  fi
  return 1
}

KEYS_FILE="$DIR/api-keys/api_keys.json"

mkdir -p "$DIR/clients" "$DIR/api-keys"
chmod 700 "$DIR" "$DIR/clients"   # privé sur l'hôte ; les conteneurs reçoivent les fichiers un à un
chmod 755 "$DIR/api-keys"         # empreintes seulement : lisible par l'utilisateur de l'API
echo "Secrets créés dans $DIR/ :"

# Ancien emplacement du fichier d'empreintes : il est désormais monté avec son dossier.
if [ -e "$DIR/api_keys.json" ] && [ ! -e "$KEYS_FILE" ]; then
  mv "$DIR/api_keys.json" "$KEYS_FILE"
  echo "  ~ api_keys.json déplacé dans $DIR/api-keys/"
fi

if missing mongo_root_password mongo_app_password mongo_erp_password order_repository_url erp_mongo_uri; then
  app_password=$(random)
  erp_password=$(random)
  printf %s "$(random)" > "$DIR/mongo_root_password"
  printf %s "$app_password" > "$DIR/mongo_app_password"
  printf %s "$erp_password" > "$DIR/mongo_erp_password"
  printf 'mongodb://app_reader:%s@mongodb:27017/livraison_express?authSource=livraison_express' \
    "$app_password" > "$DIR/order_repository_url"
  printf 'mongodb://erp_writer:%s@mongodb:27017/livraison_express?authSource=livraison_express' \
    "$erp_password" > "$DIR/erp_mongo_uri"
fi

if missing postgres_password erp_postgres_dsn; then
  postgres_password=$(random)
  printf %s "$postgres_password" > "$DIR/postgres_password"
  printf 'postgresql://livraison:%s@postgres:5432/livraison_express' \
    "$postgres_password" > "$DIR/erp_postgres_dsn"
fi

if missing rabbitmq.conf rabbitmq_url; then
  rabbitmq_password=$(random)
  printf 'default_user = livraison\ndefault_pass = %s\n' "$rabbitmq_password" > "$DIR/rabbitmq.conf"
  printf 'amqp://livraison:%s@rabbitmq:5672/%%2F' "$rabbitmq_password" > "$DIR/rabbitmq_url"
fi

if missing grafana_admin_password; then
  printf %s "$(random)" > "$DIR/grafana_admin_password"
fi

# Clés d'API : l'empreinte dans api_keys.json, la clé en clair chez le client (90 jours).
for client in "erp user" "admin admin" "publisher user"; do
  set -- $client
  if missing "clients/$1.key"; then
    "$PYTHON" -m livraison_express_lite create-api-key \
      --name "$1" --role "$2" --keys-file "$KEYS_FILE" > "$DIR/clients/$1.key" 2>/dev/null
  fi
done

# Fichiers lisibles par les utilisateurs non root des conteneurs ; les dossiers restent privés.
find "$DIR" -type f -exec chmod 644 {} +

echo "Ne jamais versionner $DIR/. Clé d'API de l'ERP : $DIR/clients/erp.key ;"
echo "mot de passe Grafana (utilisateur admin) : $DIR/grafana_admin_password"
