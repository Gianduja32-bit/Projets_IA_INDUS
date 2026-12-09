#!/usr/bin/env bash
# Génère, une seule fois, les secrets de l'environnement de prod dans ./secrets/ (ADR-0007).
#
#   ./scripts/init-secrets.sh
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
#   grafana_admin_password mot de passe de l'utilisateur admin de Grafana
#   api_keys.json          empreintes SHA-256 des clés d'API (lu par l'API)
#   clients/<nom>.key      clés d'API en clair, à remettre à chaque client (erp, admin, publisher)
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-.venv/bin/python}"
DIR=secrets

if [ -e "$DIR" ]; then
  echo "$DIR/ existe déjà : rien n'est écrasé. Rotation d'une clé d'API :" >&2
  echo "  $PYTHON -m livraison_express_lite create-api-key --name erp --role user --keys-file $DIR/api_keys.json" >&2
  exit 1
fi

random() { openssl rand -hex 24; }

mkdir -p "$DIR/clients"
chmod 700 "$DIR" "$DIR/clients"   # privé sur l'hôte ; les conteneurs reçoivent les fichiers un à un

app_password=$(random)
erp_password=$(random)
printf %s "$(random)" > "$DIR/mongo_root_password"
printf %s "$app_password" > "$DIR/mongo_app_password"
printf %s "$erp_password" > "$DIR/mongo_erp_password"
printf 'mongodb://app_reader:%s@mongodb:27017/livraison_express?authSource=livraison_express' \
  "$app_password" > "$DIR/order_repository_url"
printf 'mongodb://erp_writer:%s@mongodb:27017/livraison_express?authSource=livraison_express' \
  "$erp_password" > "$DIR/erp_mongo_uri"
postgres_password=$(random)
printf %s "$postgres_password" > "$DIR/postgres_password"
printf 'postgresql://livraison:%s@postgres:5432/livraison_express' \
  "$postgres_password" > "$DIR/erp_postgres_dsn"
printf %s "$(random)" > "$DIR/grafana_admin_password"

# Clés d'API : l'empreinte dans api_keys.json, la clé en clair chez le client (90 jours).
for client in "erp user" "admin admin" "publisher user"; do
  set -- $client
  "$PYTHON" -m livraison_express_lite create-api-key \
    --name "$1" --role "$2" --keys-file "$DIR/api_keys.json" > "$DIR/clients/$1.key" 2>/dev/null
done

# Fichiers lisibles par les utilisateurs non root des conteneurs ; les dossiers restent privés.
find "$DIR" -type f -exec chmod 644 {} +

echo "Secrets générés dans $DIR/ (ne jamais les versionner)."
echo "Clé d'API de l'ERP : $DIR/clients/erp.key · mot de passe Grafana : $DIR/grafana_admin_password"
