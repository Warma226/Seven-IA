"""Création du connecteur actif à partir de ``config/connector.json``."""
from __future__ import annotations

import json
from pathlib import Path

from backend.connectors.base import BaseConnector, ConnectorNotConfigured, DisabledConnector
from backend.connectors.json_feed import JSONFeedConnector
from backend.connectors.melbet.official import MelBetOfficialConnector
from backend.connectors.simulation import SimulationConnector
from backend.connectors.tvbet.partner import TVBETPartnerConnector

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONNECTOR_CONFIG = PROJECT_ROOT / "config" / "connector.json"
CONNECTOR_EXAMPLE = PROJECT_ROOT / "config" / "connector.example.json"

TYPES = {
    "none": None,
    "simulation": "simulation",
    "json_feed": JSONFeedConnector,
    "tvbet_partner": TVBETPartnerConnector,
    "melbet_official": MelBetOfficialConnector,
}


def load_connector_config(path: Path | None = None) -> dict:
    p = path or CONNECTOR_CONFIG
    if not p.exists():
        p = CONNECTOR_EXAMPLE
    if not p.exists():
        return {"type": "none"}
    with p.open(encoding="utf-8") as fh:
        return json.load(fh)


def save_connector_config(cfg: dict, path: Path | None = None) -> None:
    if cfg.get("type", "none") not in TYPES:
        raise ValueError(f"Type de connecteur inconnu : {cfg.get('type')}")
    with (path or CONNECTOR_CONFIG).open("w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)


def build_connector(cfg: dict, rules) -> BaseConnector:
    kind = cfg.get("type", "none")
    if kind not in TYPES:
        return DisabledConnector(f"Type de connecteur inconnu : {kind}")
    if kind == "none":
        return DisabledConnector("Aucune source configurée (type 'none'). Les données peuvent être importées "
                                 "en CSV ou saisies manuellement en attendant un accès autorisé.")
    if kind == "simulation":
        sim = cfg.get("simulation") or {}
        return SimulationConnector(rules, poll_interval=sim.get("poll_interval_seconds", 15), seed=sim.get("seed"))
    try:
        return TYPES[kind](cfg.get(kind) or {})
    except ConnectorNotConfigured as exc:
        return DisabledConnector(str(exc))
