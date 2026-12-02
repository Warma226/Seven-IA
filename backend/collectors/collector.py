"""Collecteur : boucle d'interrogation du connecteur actif.

Responsabilités : détection des nouveaux tirages, validation, dédoublonnage,
enregistrement, diffusion temps réel, gestion des pertes de connexion avec
reconnexion automatique (backoff exponentiel), journalisation, horodatage de
la dernière réception et alertes.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from backend.analytics import stats
from backend.connectors.base import BaseConnector, ConnectorNotConfigured
from backend.connectors.json_feed import AccessDenied
from backend.services.ingest import ingest_one


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Collector:
    MAX_BACKOFF = 300.0

    def __init__(self, db, rules, connector: BaseConnector, alerts, hub=None):
        self.db = db
        self.rules = rules
        self.connector = connector
        self.alerts = alerts
        self.hub = hub
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self.state = {
            "connector": connector.describe(),
            "status": "arrêté",          # arrêté | connecté | reconnexion | non_configuré | accès_refusé
            "started_at": None,
            "last_poll_at": None,
            "last_success_at": None,
            "last_draw_received_at": None,
            "last_error": None,
            "consecutive_failures": 0,
            "draws_inserted": 0,
            "duplicates": 0,
            "invalid": 0,
        }

    # ------------------------------------------------------------------ #
    def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop = asyncio.Event()
        self.state["started_at"] = now_iso()
        self._task = asyncio.create_task(self._run(), name="sept-collector")

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        self.connector.close()
        self.state["status"] = "arrêté"

    async def replace_connector(self, connector: BaseConnector) -> None:
        await self.stop()
        self.connector = connector
        self.state.update({"connector": connector.describe(), "consecutive_failures": 0, "last_error": None})
        self.start()

    # ------------------------------------------------------------------ #
    async def _sleep(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self._stop.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass

    async def _run(self) -> None:
        while not self._stop.is_set():
            delay = self.connector.poll_interval
            try:
                await self.poll_once()
            except ConnectorNotConfigured as exc:
                self.state.update({"status": "non_configuré", "last_error": str(exc)})
                await self.alerts.raise_alert("connector_not_configured", "info", str(exc), dedupe_minutes=24 * 60)
                delay = 60.0
            except AccessDenied as exc:
                self._failure(exc, "accès_refusé")
                await self.alerts.raise_alert("feed_interrupted", "critical", str(exc), dedupe_minutes=60)
                delay = self.MAX_BACKOFF
            except Exception as exc:  # perte réseau, JSON invalide, etc.
                self._failure(exc, "reconnexion")
                f = self.state["consecutive_failures"]
                if f == 3:
                    await self.alerts.raise_alert("feed_interrupted", "warning",
                                                  f"Flux interrompu après 3 échecs consécutifs : {exc}",
                                                  dedupe_minutes=30)
                delay = min(self.connector.poll_interval * (2 ** min(f, 8)), self.MAX_BACKOFF)
            await self._check_stale()
            await self._broadcast_status()
            await self._sleep(delay)

    def _failure(self, exc: Exception, status: str) -> None:
        self.state["consecutive_failures"] += 1
        self.state.update({"status": status, "last_error": f"{type(exc).__name__}: {exc}"})
        try:
            self.db.log("ERROR", "collecteur", self.state["last_error"])
        except Exception:
            pass

    async def poll_once(self) -> dict:
        """Une interrogation de la source. Utilisable aussi depuis les tests."""
        self.state["last_poll_at"] = now_iso()
        result = await asyncio.to_thread(self.connector.fetch)
        was_down = self.state["consecutive_failures"] >= 3
        self.state.update({"status": "connecté", "last_success_at": now_iso(),
                           "consecutive_failures": 0, "last_error": None})
        if was_down:
            self.db.log("INFO", "collecteur", "Flux rétabli")
        report = {"inserted": 0, "duplicates": 0, "invalid": 0, "odds_changed": 0}
        # Les sources renvoient souvent plusieurs parties : on enregistre de la plus ancienne à la plus récente.
        for raw in sorted(result.draws, key=lambda r: str(r.get("drawn_at") or "")):
            res = ingest_one(self.db, self.rules, self.connector.source, raw)
            if res["status"] == "inserted":
                report["inserted"] += 1
                self.state["draws_inserted"] += 1
                self.state["last_draw_received_at"] = now_iso()
                self.db.log("INFO", "collecteur", f"Tirage {res['draw']['game_id']} enregistré "
                                                  f"(somme {res['draw']['total']})")
                if self.hub:
                    await self.hub.broadcast({"type": "draw", "draw": res["draw"]})
                await self.alerts.raise_alert("new_draw", "info",
                                              f"Nouveau tirage {res['draw']['game_id']} : somme {res['draw']['total']}")
            elif res["status"] == "duplicate":
                report["duplicates"] += 1
                self.state["duplicates"] += 1
            else:
                report["invalid"] += 1
                self.state["invalid"] += 1
                self.db.log("WARNING", "validation", res["error"])
                await self.alerts.raise_alert("data_anomaly", "warning",
                                              f"Donnée rejetée : {res['error']}", dedupe_minutes=10)
        for o in result.odds:
            prev = self.db.insert_odd(o["market"], o["selection"], o["odd"], self.connector.source, o.get("game_id"))
            if prev is not None:
                report["odds_changed"] += 1
                await self.alerts.raise_alert("odds_changed", "info",
                                              f"Cote {o['market']} / {o['selection']} : {prev} → {o['odd']}")
        if report["inserted"]:
            await self._check_deviations()
        return report

    async def _check_stale(self) -> None:
        last = self.state["last_draw_received_at"] or self.state["started_at"]
        if not last or self.state["status"] in ("non_configuré", "arrêté"):
            return
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(last)).total_seconds()
        limit = 3 * self.rules.expected_draw_interval_seconds
        if age > limit:
            await self.alerts.raise_alert("feed_stale", "warning",
                                          f"Aucun nouveau tirage depuis {int(age // 60)} min "
                                          f"(attendu toutes les {self.rules.expected_draw_interval_seconds // 60} min).",
                                          dedupe_minutes=60)

    async def _check_deviations(self) -> None:
        try:
            draws = self.db.all_draws(sources=[self.connector.source])
            for row in stats.unusual_deviations(stats.window(draws, 1000), self.rules):
                await self.alerts.raise_alert(
                    "statistical_deviation", "info",
                    f"{row['market']} : fréquence {row['observed_frequency']:.1%} vs théorie "
                    f"{row['theoretical_probability']:.1%} (z = {row['z_score']:.1f}) sur 1000 tirages. "
                    "Vérifiez d'abord la qualité de la collecte.", dedupe_minutes=24 * 60)
        except Exception as exc:
            self.db.log("ERROR", "analyse", f"Contrôle des écarts impossible : {exc}")

    async def _broadcast_status(self) -> None:
        if self.hub:
            await self.hub.broadcast({"type": "status", "collector": self.public_state()})

    def public_state(self) -> dict:
        return dict(self.state)
