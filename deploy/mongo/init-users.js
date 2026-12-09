// Utilisateurs MongoDB au moindre privilège (ADR-0007).
//
// Exécuté par l'image officielle `mongo` au PREMIER démarrage seulement (volume vide),
// connecté avec le compte root (MONGO_INITDB_ROOT_*). Les mots de passe viennent des secrets
// Docker montés dans /run/secrets : ils ne sont écrits ni dans ce fichier ni dans le dépôt.
//
//   erp_writer : l'ERP (ETL) écrit les commandes   -> rôle readWrite sur livraison_express
//   app_reader : l'application ne fait que lire     -> rôle read sur livraison_express
const fs = require("fs");
const secret = (name) => fs.readFileSync(`/run/secrets/${name}`, "utf8").trim();

const base = db.getSiblingDB("livraison_express");
base.createUser({
  user: "erp_writer",
  pwd: secret("mongo_erp_password"),
  roles: [{ role: "readWrite", db: "livraison_express" }],
});
base.createUser({
  user: "app_reader",
  pwd: secret("mongo_app_password"),
  roles: [{ role: "read", db: "livraison_express" }],
});
print("Utilisateurs erp_writer (écriture) et app_reader (lecture) créés.");
