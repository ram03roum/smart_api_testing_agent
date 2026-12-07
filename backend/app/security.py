"""Contrôle des URL que l'exécuteur a le droit d'appeler."""

import os
from urllib.parse import urlsplit

from dotenv import load_dotenv

load_dotenv()

DEFAULT_ALLOWED_BASE_URLS = (
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "https://petstore3.swagger.io/api/v3",
)


def _normalize(url: str) -> tuple[str, str, int, str] | None:
    parts = urlsplit(url.strip())

    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return None
    if parts.username is not None or parts.password is not None:
        return None
    if parts.query or parts.fragment:
        return None

    port = parts.port or (443 if parts.scheme == "https" else 80)
    return parts.scheme, parts.hostname, port, parts.path.rstrip("/")


def is_allowed_base_url(url: str) -> bool:
    """Compare l'URL à ALLOWED_BASE_URLS (liste séparée par des virgules).

    La correspondance est exacte : schéma, hôte, port et chemin.
    Une variable définie mais vide n'autorise aucune URL.
    """

    configured = os.getenv("ALLOWED_BASE_URLS")
    allowed = (
        DEFAULT_ALLOWED_BASE_URLS if configured is None
        else configured.split(",")
    )
    target = _normalize(url)
    return target is not None and target in {_normalize(item) for item in allowed}
