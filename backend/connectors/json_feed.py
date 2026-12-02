"""Connecteur générique pour un flux JSON HTTP AUTORISÉ.

Ce connecteur ne contient AUCUNE URL MelBet/TVBET : l'adresse, les en-têtes
d'authentification et la correspondance des champs proviennent de la
documentation officielle que vous aura remise le fournisseur, et sont saisis
dans ``config/connector.json``.

Garde-fous :
* ``authorization_confirmed`` doit valoir ``true`` (vous attestez disposer d'un
  accès autorisé à ce flux). Sans cela, le connecteur refuse de démarrer.
* Les secrets ne sont jamais écrits dans la configuration : on y met
  ``"env:NOM_DE_VARIABLE"`` et la valeur est lue dans l'environnement / ``.env``.
* Aucun cookie de session utilisateur MelBet n'est utilisé ni stocké.
* Pas de contournement d'anti-bot : en cas de 401/403/429 le connecteur
  s'arrête de réessayer agressivement (backoff géré par le collecteur) et
  journalise l'erreur.
"""
from __future__ import annotations

import os
from typing import Any

from backend.connectors.base import BaseConnector, ConnectorNotConfigured, FetchResult


def resolve_secret(value: Any) -> Any:
    if isinstance(value, str) and value.startswith("env:"):
        var = value[4:]
        v = os.environ.get(var)
        if v is None:
            raise ConnectorNotConfigured(f"Variable d'environnement manquante : {var}")
        return v
    return value


def get_path(obj: Any, path: str | None) -> Any:
    """Lit ``a.b.0.c`` dans un objet JSON. ``None`` ou "" renvoie l'objet lui-même."""
    if not path:
        return obj
    cur = obj
    for part in path.split("."):
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
        if cur is None:
            return None
    return cur


class AccessDenied(RuntimeError):
    pass


class JSONFeedConnector(BaseConnector):
    name = "flux_json_autorise"
    source = "live"

    REQUIRED_FIELDS = ("numbers",)

    def __init__(self, config: dict, session=None):
        self.config = config
        if not config.get("authorization_confirmed"):
            raise ConnectorNotConfigured(
                "authorization_confirmed=false : confirmez dans config/connector.json que l'accès à ce flux "
                "est autorisé par MelBet/TVBET avant de l'activer.")
        self.url = config.get("url")
        if not self.url:
            raise ConnectorNotConfigured("Aucune URL de flux fournie (clé 'url').")
        self.url = resolve_secret(self.url)
        self.method = config.get("method", "GET").upper()
        self.params = {k: resolve_secret(v) for k, v in (config.get("params") or {}).items()}
        self.headers = {k: resolve_secret(v) for k, v in (config.get("headers") or {}).items()}
        self.headers.setdefault("User-Agent", "SEPT-INTELLIGENCE/1.0 (+collecteur autorisé)")
        self.timeout = float(config.get("timeout_seconds", 10))
        self.poll_interval = max(float(config.get("poll_interval_seconds", 10)), 2.0)
        self.items_path = config.get("items_path", "")
        self.fields = config.get("fields") or {}
        for f in self.REQUIRED_FIELDS:
            if f not in self.fields:
                raise ConnectorNotConfigured(f"Correspondance de champ manquante : fields.{f}")
        self.odds_cfg = config.get("odds")  # optionnel
        self._session = session

    # ------------------------------------------------------------------ #
    def _http(self):
        if self._session is None:
            import requests  # import tardif : inutile si le connecteur n'est pas utilisé
            self._session = requests.Session()
        return self._session

    def _get_json(self) -> Any:
        resp = self._http().request(self.method, self.url, params=self.params, headers=self.headers,
                                    timeout=self.timeout)
        if resp.status_code in (401, 403):
            raise AccessDenied(f"Accès refusé par la source (HTTP {resp.status_code}). Vérifiez vos identifiants "
                               "partenaires ; le système ne tentera pas de contourner cette restriction.")
        if resp.status_code == 429:
            raise AccessDenied("Limite de requêtes atteinte (HTTP 429) : augmentez poll_interval_seconds.")
        resp.raise_for_status()
        return resp.json()

    def parse(self, payload: Any) -> FetchResult:
        """Transforme la réponse JSON en tirages bruts selon la correspondance configurée."""
        items = get_path(payload, self.items_path)
        if items is None:
            items = []
        if isinstance(items, dict):
            items = [items]
        draws = []
        for it in items:
            numbers = get_path(it, self.fields["numbers"])
            if numbers is None:
                continue  # partie pas encore tirée
            status_field = self.fields.get("status")
            if status_field:
                ok = self.fields.get("status_finished_values")
                st = get_path(it, status_field)
                if ok and st not in ok:
                    continue
            draws.append({
                "game_id": get_path(it, self.fields.get("game_id")) if self.fields.get("game_id") else None,
                "drawn_at": get_path(it, self.fields.get("drawn_at")) if self.fields.get("drawn_at") else None,
                "numbers": numbers,
                "total": get_path(it, self.fields.get("total")) if self.fields.get("total") else None,
            })
        odds = []
        if self.odds_cfg:
            for o in get_path(payload, self.odds_cfg.get("items_path")) or []:
                odd = get_path(o, self.odds_cfg["odd"])
                if odd is None:
                    continue
                odds.append({"market": str(get_path(o, self.odds_cfg["market"])),
                             "selection": str(get_path(o, self.odds_cfg["selection"])),
                             "odd": float(odd),
                             "game_id": get_path(o, self.odds_cfg.get("game_id")) if self.odds_cfg.get("game_id") else None})
        return FetchResult(draws=draws, odds=odds)

    def fetch(self) -> FetchResult:
        return self.parse(self._get_json())

    def describe(self) -> dict:
        d = super().describe()
        d.update({"url_configured": bool(self.url), "items_path": self.items_path,
                  "fields": self.fields, "odds": bool(self.odds_cfg)})
        return d

    def close(self) -> None:
        if self._session is not None and hasattr(self._session, "close"):
            self._session.close()
