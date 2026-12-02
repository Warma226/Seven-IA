"""Interface commune des connecteurs de données.

Un connecteur ne fait qu'une chose : ``fetch()`` renvoie les tirages (et
éventuellement les cotes) actuellement exposés par la source. Le collecteur
(``backend/collectors/collector.py``) se charge de la validation, du
dédoublonnage, de l'enregistrement, des reconnexions et des alertes.
"""
from __future__ import annotations

from dataclasses import dataclass, field


class ConnectorNotConfigured(RuntimeError):
    """La source n'est pas utilisable tant que la configuration (accès autorisé) n'est pas fournie."""


@dataclass
class FetchResult:
    draws: list[dict] = field(default_factory=list)   # {game_id, drawn_at, numbers, total?, raw?}
    odds: list[dict] = field(default_factory=list)    # {market, selection, odd, game_id?}


class BaseConnector:
    name = "base"
    #: étiquette enregistrée avec chaque tirage : "live" ou "simulation"
    source = "live"
    poll_interval: float = 10.0

    def fetch(self) -> FetchResult:  # pragma: no cover - interface
        raise NotImplementedError

    def describe(self) -> dict:
        return {"name": self.name, "source": self.source, "poll_interval": self.poll_interval}

    def close(self) -> None:
        pass


class DisabledConnector(BaseConnector):
    name = "aucun"

    def __init__(self, reason: str = "Aucune source autorisée n'est configurée."):
        self.reason = reason

    def fetch(self) -> FetchResult:
        raise ConnectorNotConfigured(self.reason)

    def describe(self) -> dict:
        return {**super().describe(), "reason": self.reason}
