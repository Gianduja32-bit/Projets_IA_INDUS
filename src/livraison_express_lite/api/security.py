"""Contrôle d'accès par clé d'API et rôles (cours 2, ADR-0007).

- Le client envoie sa clé dans l'en-tête `X-API-Key`.
- L'API ne connaît que l'**empreinte SHA-256** de chaque clé, lue dans un fichier monté
  par Docker en lecture seule (`API_KEYS_FILE=/run/api-keys/api_keys.json`) : ni dans
  l'image, ni dans `.env`, ni dans le dépôt. Une fuite de ce fichier ne révèle aucune clé.
  On monte son **dossier**, pas le fichier seul : un fichier monté seul ne voit pas le
  remplacement atomique fait par `create-api-key` (il reste figé sur l'ancienne version).
- Chaque clé a un **rôle** et une **date d'expiration** (90 jours par défaut) :

  | rôle    | droits                                         |
  |---------|------------------------------------------------|
  | `admin` | prédire et lire la fiche du modèle (`/model`)  |
  | `user`  | prédire (`/predict`)                           |
  | `guest` | sans clé : sondes de santé uniquement          |

- **Rotation** : `python -m livraison_express_lite create-api-key` ajoute une clé ; l'ancienne
  et la nouvelle restent valides le temps que le client change de clé, puis l'ancienne expire.
  Le fichier est relu dès qu'il change (date, taille ou inode) : aucun redémarrage. Un
  fichier illisible n'efface pas les clés en mémoire. Une alerte Prometheus prévient
  7 jours avant l'expiration (`api_key_expiry_days`).
- Sans fichier (`API_KEYS_FILE` vide), le contrôle est désactivé : poste de développement et
  tests seulement. L'API l'annonce par un avertissement au démarrage.
"""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException, Request, Security
from fastapi.security import APIKeyHeader

from ..observability.metrics import AUTH_FAILURES

logger = logging.getLogger(__name__)

ROLES = ("admin", "user")
DEFAULT_VALIDITY_DAYS = 90
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


@dataclass(frozen=True)
class ApiKey:
    """Clé d'API autorisée : son nom (le client), son rôle, son empreinte et son expiration."""

    name: str
    role: str
    sha256: str
    expires_on: date

    def days_left(self, today: date) -> int:
        return (self.expires_on - today).days


def hash_api_key(key: str) -> str:
    """Empreinte stockée côté serveur : la clé en clair n'est jamais conservée."""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _today() -> date:
    return datetime.now(timezone.utc).date()


class ApiKeyStore:
    """Clés d'API autorisées, relues automatiquement quand le fichier change."""

    def __init__(self, path: str | None):
        self._path = Path(path) if path else None
        self._signature: tuple[int, int, int] | None = None
        self._keys: dict[str, ApiKey] = {}

    @property
    def enabled(self) -> bool:
        return self._path is not None

    def keys(self) -> list[ApiKey]:
        self._reload_if_changed()
        return list(self._keys.values())

    def expiry_days(self) -> dict[tuple[str, str], int]:
        """Jours restants par client `(nom, rôle)` ; pendant une rotation, la clé la plus récente."""
        today = _today()
        days: dict[tuple[str, str], int] = {}
        for key in self.keys():
            client = (key.name, key.role)
            days[client] = max(days.get(client, key.days_left(today)), key.days_left(today))
        return days

    def authenticate(
        self, presented: str | None, today: date | None = None
    ) -> tuple[ApiKey | None, str]:
        """Retourner `(clé, "ok")` ou `(None, raison)`, raison ∈ missing, unknown, expired."""
        if not presented:
            return None, "missing"
        self._reload_if_changed()
        key = self._keys.get(hash_api_key(presented))
        if key is None:
            return None, "unknown"
        if key.days_left(today or _today()) < 0:
            return None, "expired"
        return key, "ok"

    def _reload_if_changed(self) -> None:
        """Relire le fichier s'il a changé ; garder les clés connues s'il est illisible."""
        if self._path is None:
            return
        try:
            stat = self._path.stat()
        except FileNotFoundError:
            logger.error("Fichier de clés d'API absent (%s) : tout accès est refusé", self._path)
            self._keys, self._signature = {}, None
            return
        # L'inode change à chaque remplacement atomique : deux écritures dans la même
        # milliseconde (même date de modification) sont quand même détectées.
        signature = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        if signature == self._signature:
            return
        try:
            keys = _read_keys(self._path)
        except (ValueError, KeyError, TypeError) as error:  # écriture en cours, fichier abîmé
            logger.error("Fichier de clés d'API illisible, clés précédentes conservées : %s", error)
            return
        self._keys = {key.sha256: key for key in keys}
        self._signature = signature
        logger.info("Clés d'API chargées (nombre=%d)", len(self._keys))
        for key in self._keys.values():
            if key.days_left(_today()) < 7:
                logger.warning(
                    "La clé d'API %s expire le %s : la renouveler", key.name, key.expires_on
                )


def _read_keys(path: Path) -> list[ApiKey]:
    entries = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    return [
        ApiKey(
            entry["name"], entry["role"], entry["sha256"], date.fromisoformat(entry["expires_on"])
        )
        for entry in entries
    ]


def add_api_key(path: str, name: str, role: str, days: int = DEFAULT_VALIDITY_DAYS) -> str:
    """Créer une clé, ajouter son empreinte au fichier et renvoyer la clé en clair.

    La clé en clair n'est affichée qu'une fois : elle est transmise au client, puis oubliée.
    """
    if role not in ROLES:
        raise ValueError(f"Rôle inconnu : {role} (attendu : {', '.join(ROLES)})")
    clear_key = secrets.token_urlsafe(32)
    keys_path = Path(path)
    keys = _read_keys(keys_path)
    keys.append(ApiKey(name, role, hash_api_key(clear_key), _today() + timedelta(days=days)))
    keys_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = keys_path.with_suffix(".tmp")
    content = json.dumps([asdict(key) for key in keys], indent=2, default=str)
    temp_path.write_text(content, encoding="utf-8")
    temp_path.replace(keys_path)
    return clear_key


def require_role(*roles: str) -> Callable[..., ApiKey | None]:
    """Dépendance FastAPI : refuser la requête si la clé est absente, invalide ou du mauvais rôle."""

    def check(request: Request, presented: str | None = Security(api_key_header)) -> ApiKey | None:
        store: ApiKeyStore = request.app.state.api_keys
        if not store.enabled:
            return None
        key, reason = store.authenticate(presented)
        if key is None:
            AUTH_FAILURES.labels(reason).inc()
            logger.warning("Accès refusé à %s : clé %s", request.url.path, reason)
            raise HTTPException(
                status_code=401,
                detail="Clé d'API manquante, inconnue ou expirée (en-tête X-API-Key).",
                headers={"WWW-Authenticate": "ApiKey"},
            )
        if key.role not in roles:
            AUTH_FAILURES.labels("forbidden").inc()
            logger.warning(
                "Accès refusé à %s : rôle %s insuffisant (%s)", request.url.path, key.role, key.name
            )
            raise HTTPException(status_code=403, detail="Rôle insuffisant pour cette ressource.")
        return key

    return check
