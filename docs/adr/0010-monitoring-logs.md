# ADR 0010 — Solution de monitoring : logs

- **Statut** : Accepté, complété par [ADR 0013](0013-donnees-personnelles.md) (durées de conservation)
- **Date** : 2026-12-08
- **Décideurs** : équipe projet `eligibilite-livraison-express`
- **Code concerné** : `observability/structured_logging.py`, `api/app.py` (journal des accès),
  `monitoring/logstash/pipeline/livraison.conf`, `docker-compose.prod.yml` (profil `logs`)

## Contexte et problème

Les métriques alertent, les traces localisent ; les **logs** expliquent : quelle commande,
quelle erreur, quelle pile d'appels. C'est l'outil le plus précis, et le plus volumineux.

Jusqu'ici, chaque conteneur écrivait du texte libre sur sa sortie standard. Pour chercher
« toutes les erreurs de l'API pour cette requête », il fallait ouvrir chaque conteneur avec
`docker logs` et lire.

### Exigences

- Champs minimum du cours : date et heure, service émetteur, niveau, message.
- Champs utiles : version de l'émetteur, `trace_id` / `span_id` (corrélation avec
  l'ADR 0009), méthode, ressource, code de statut, durée, IP de l'appelant.
- Recherche centralisée sur tous les services.
- Volume maîtrisé : « ne surchargez pas ».

## Options envisagées

### Format

| Format | Exemple | Exploitation |
|---|---|---|
| Non structuré | `Modèle chargé depuis /data/...` | lecture humaine seulement |
| Semi-structuré | `${timestamp} - ${logger} - ${niveau} - ${message}` | extraction par expression `grok`, fragile |
| **Structuré (JSON)** | `{"@timestamp": ..., "level": "INFO", "trace_id": ...}` | chaque champ est indexé tel quel |

### Plateforme

| Option | ➕ | ➖ |
|---|---|---|
| **ELK** (Elasticsearch, Logstash, Kibana) | référence du cours ; recherche plein texte, filtres par champ, tableaux de bord Kibana | gourmand : environ 2,5 Go de RAM pour les trois |
| **Splunk** | très complet | licence payante au volume indexé |
| **Grafana Loki** | léger, s'intègre au Grafana déjà en place | n'indexe que des labels : recherche plein texte plus lente |
| **CloudWatch Logs** (ADR 0004) | managé sur AWS | lié à AWS, inutilisable en local |

## Décision

**Logs JSON corrélés aux traces, centralisés dans ELK.**

- `structured_logging.configure_logging()` configure chaque processus :
  - sortie d'erreur : texte en local (lisible), JSON dans les conteneurs (`LOG_FORMAT=json`) ;
  - fichier `LOG_FILE` facultatif, toujours en JSON, avec rotation à 10 Mo × 3 fichiers.
- Chaque ligne porte `@timestamp`, `level`, `logger`, `message`, `service`, `version`,
  `environment` et, pendant une requête, `trace_id` et `span_id`.
- L'API écrit une ligne par requête (`livraison_express_lite.access`) : `http_method`,
  `http_path`, `status_code`, `duration_ms`, `client_ip`. Les appels de supervision
  (`/health`, `/health/ready`, `/metrics`, plusieurs par minute) ne sont **pas** journalisés.
- Chaque service écrit son fichier dans le volume partagé `app_logs` (`api.log`,
  `trainer.log`, `publisher.log`, `logistician.log`).
- **Logstash** lit ces fichiers (`input file`, `codec json`). Aucun `grok` n'est nécessaire
  puisque les logs sont déjà structurés. Il retire la ligne brute (`event.original`) pour ne
  pas stocker deux fois chaque log, puis écrit dans **Elasticsearch**, un index par jour :
  `livraison-logs-AAAA.MM.JJ`.
- **Kibana** (`127.0.0.1:5601`) : la vue de données « Logs livraison-express » est créée au
  démarrage (service `kibana-setup`). Recherche type : `trace_id : "<id>"` ou
  `level : ERROR and service : livraison-api`.
- ELK est dans le profil `logs` (optionnel) à cause de sa consommation mémoire ; sans lui, les
  logs JSON restent lisibles par `docker compose logs`.
- Ce qui n'est **jamais** journalisé : les clés d'API (ADR 0007), le contenu des commandes.

### Volume et coût

Le cours rappelle qu'un service bavard coûte cher : 149 octets par milliseconde font
4,7 To par an, soit environ 1 440 $ par an de stockage S3 (environ 0,31 $ par Go et par an).
Estimation pour ce projet, à raison de trois lignes par commande d'environ 450 octets
(publisher, API, logisticien) :

| Commandes par jour | Volume par jour | Volume par an | Stockage, ratio du cours |
|---|---|---|---|
| 5 000 | 7 Mo | 2,5 Go | moins de 1 $ par an |
| 100 000 | 135 Mo | 49 Go | environ 15 $ par an |

Le volume reste faible parce que les sondes ne sont pas journalisées et que le niveau par
défaut est `INFO` (`DEBUG` multiplierait le volume).

## Conséquences

**Positives**

- Recherche centralisée et filtrable sur tous les services.
- Corrélation directe avec les traces (`trace_id`) et les alertes.
- Aucun parsing fragile : le format est un contrat, pas une convention.

**Négatives / coûts**

- ELK est la brique la plus lourde du projet (environ 2,5 Go de RAM).
- Elasticsearch tourne sans sécurité (`xpack.security.enabled=false`) en démonstration.
- L'adresse IP de l'appelant est une donnée personnelle si l'appelant est une personne :
  elle impose une durée de conservation (RGPD : voir [docs/rgpd.md](../rgpd.md), qui fait
  aussi tourner la sortie standard des conteneurs, auparavant gardée sans limite).

**Suivi**

- ✅ Politique de rétention (Index Lifecycle Management), mise en place par
  l'[ADR 0013](0013-donnees-personnelles.md) : 30 jours pour les logs techniques, 1 an pour
  le journal des accès, désormais rangé dans des index mensuels `livraison-logs-acces-AAAA.MM`.
- Activer la sécurité Elasticsearch (TLS, utilisateurs) avant une vraie production.
