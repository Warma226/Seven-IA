"""Alertes : enregistrées en base, diffusées en direct, dédoublonnées dans le temps."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

KINDS = {
    "new_draw": "Nouveau tirage reçu",
    "feed_interrupted": "Interruption du flux",
    "feed_stale": "Aucun tirage reçu depuis longtemps",
    "data_anomaly": "Anomalie dans les données",
    "odds_changed": "Modification d'une cote",
    "statistical_deviation": "Écart statistique inhabituel",
    "database_down": "Base de données indisponible",
    "connector_not_configured": "Connecteur non configuré",
}


class AlertService:
    def __init__(self, db, hub=None, enabled_kinds: set[str] | None = None):
        self.db = db
        self.hub = hub
        # "new_draw" est désactivé par défaut pour ne pas noyer la liste (un tirage toutes les quelques minutes)
        self.enabled_kinds = enabled_kinds or (set(KINDS) - {"new_draw"})

    async def raise_alert(self, kind: str, severity: str, message: str, dedupe_minutes: int = 0) -> dict | None:
        if kind not in self.enabled_kinds:
            return None
        if dedupe_minutes:
            since = (datetime.now(timezone.utc) - timedelta(minutes=dedupe_minutes)).replace(microsecond=0).isoformat()
            try:
                if self.db.recent_alert_exists(kind, since):
                    return None
            except Exception:
                pass
        try:
            alert = self.db.add_alert(kind, severity, message)
        except Exception:
            alert = {"id": None, "kind": "database_down", "severity": "critical",
                     "message": f"Base indisponible — alerte non enregistrée : {message}"}
        if self.hub:
            await self.hub.broadcast({"type": "alert", "alert": alert})
        return alert
