"""Générateur de tirages SIMULÉS (tirage uniforme 7 parmi 42).

Sert à tester toute la chaîne (collecte, base, alertes, tableau de bord) sans
source réelle. Chaque tirage est enregistré avec ``source = "simulation"`` et
le tableau de bord affiche un bandeau « DONNÉES SIMULÉES ». Les tirages simulés
peuvent être purgés depuis la page Administration.
"""
from __future__ import annotations

import random
import secrets
from datetime import datetime, timezone

from backend.connectors.base import BaseConnector, FetchResult


class SimulationConnector(BaseConnector):
    name = "simulation"
    source = "simulation"

    def __init__(self, rules, poll_interval: float = 15.0, seed: int | None = None):
        self.rules = rules
        self.poll_interval = max(float(poll_interval), 1.0)
        self._rng = random.Random(seed) if seed is not None else random.SystemRandom()
        self._counter = 0

    def fetch(self) -> FetchResult:
        self._counter += 1
        nums = self._rng.sample(range(1, self.rules.total_balls + 1), self.rules.drawn_balls)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        return FetchResult(draws=[{
            "game_id": f"SIM-{now.strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2)}",
            "drawn_at": now.isoformat(),
            "numbers": nums,
            "total": sum(nums),
        }])
