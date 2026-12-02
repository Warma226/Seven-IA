"""Paramètres de l'application, lus depuis l'environnement et le fichier ``.env``.

Aucune dépendance externe : le fichier ``.env`` est lu par un petit analyseur
(lignes ``CLE=valeur``, commentaires ``#``). Les variables déjà définies dans
l'environnement sont prioritaires.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_dotenv(path: Path | None = None) -> None:
    p = path or (PROJECT_ROOT / ".env")
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


@dataclass
class Settings:
    database_url: str
    admin_token: str
    host: str
    port: int
    rate_limit_per_minute: int
    cors_origins: list[str]
    autostart_collector: bool

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            database_url=os.environ.get("DATABASE_URL", f"sqlite:///{PROJECT_ROOT / 'data' / 'sept.db'}"),
            admin_token=os.environ.get("ADMIN_TOKEN", ""),
            host=os.environ.get("HOST", "127.0.0.1"),
            port=int(os.environ.get("PORT", "8000")),
            rate_limit_per_minute=int(os.environ.get("RATE_LIMIT_PER_MINUTE", "240")),
            cors_origins=[o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()],
            autostart_collector=os.environ.get("AUTOSTART_COLLECTOR", "1") not in ("0", "false", "False"),
        )
