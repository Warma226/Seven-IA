"""Accès base de données : SQLite (développement / Windows) ou PostgreSQL (production).

Choix via la variable ``DATABASE_URL`` :
  * ``sqlite:///data/sept.db``              (défaut)
  * ``postgresql://user:mdp@hote:5432/base`` (nécessite ``psycopg[binary]``)

Le code n'utilise que du SQL standard compatible avec les deux moteurs.
Le dédoublonnage repose sur la contrainte UNIQUE de ``game_id`` +
``ON CONFLICT DO NOTHING`` (SQLite >= 3.24 et PostgreSQL).
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from backend.services.validation import Draw

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


SCHEMA = [
    """CREATE TABLE IF NOT EXISTS draws (
        id {pk},
        game_id TEXT NOT NULL UNIQUE,
        drawn_at TEXT NOT NULL,
        numbers TEXT NOT NULL,
        numbers_sorted TEXT NOT NULL,
        total INTEGER NOT NULL,
        even_count INTEGER NOT NULL,
        source TEXT NOT NULL,
        received_at TEXT NOT NULL,
        raw TEXT,
        extra TEXT
    )""",
    "CREATE INDEX IF NOT EXISTS idx_draws_drawn_at ON draws(drawn_at)",
    "CREATE INDEX IF NOT EXISTS idx_draws_source ON draws(source)",
    """CREATE TABLE IF NOT EXISTS odds (
        id {pk},
        game_id TEXT,
        market TEXT NOT NULL,
        selection TEXT NOT NULL,
        odd REAL NOT NULL,
        source TEXT NOT NULL,
        captured_at TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_odds_market ON odds(market, selection)",
    """CREATE TABLE IF NOT EXISTS alerts (
        id {pk},
        kind TEXT NOT NULL,
        severity TEXT NOT NULL,
        message TEXT NOT NULL,
        created_at TEXT NOT NULL,
        acknowledged INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS logs (
        id {pk},
        level TEXT NOT NULL,
        component TEXT NOT NULL,
        message TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
]

DRAW_COLUMNS = "id, game_id, drawn_at, numbers, numbers_sorted, total, even_count, source, received_at"


class Database:
    def __init__(self, url: str | None = None):
        self.url = url or f"sqlite:///{PROJECT_ROOT / 'data' / 'sept.db'}"
        self.is_pg = self.url.startswith(("postgres://", "postgresql://"))
        self._lock = threading.RLock()
        if self.is_pg:
            try:
                import psycopg  # type: ignore
            except ImportError as exc:  # pragma: no cover - dépend de l'environnement
                raise RuntimeError("PostgreSQL demandé mais 'psycopg' n'est pas installé "
                                   "(pip install 'psycopg[binary]')") from exc
            self._conn = psycopg.connect(self.url, autocommit=True)
            self.path = None
        else:
            raw = self.url.removeprefix("sqlite:///")
            self.path = Path(raw) if raw != ":memory:" else None
            if self.path is not None:
                if not self.path.is_absolute():
                    self.path = PROJECT_ROOT / self.path
                self.path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self.path) if self.path else ":memory:",
                                         check_same_thread=False, isolation_level=None)
            self._conn.execute("PRAGMA journal_mode=WAL")
        self.init_schema()

    # ------------------------------------------------------------------ #
    def _sql(self, q: str) -> str:
        return q.replace("?", "%s") if self.is_pg else q

    def execute(self, q: str, params: tuple = ()) -> int:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute(self._sql(q), params)
            return cur.rowcount

    def query(self, q: str, params: tuple = ()) -> list[tuple]:
        with self._lock:
            cur = self._conn.cursor()
            cur.execute(self._sql(q), params)
            return cur.fetchall()

    def init_schema(self) -> None:
        pk = "SERIAL PRIMARY KEY" if self.is_pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
        for stmt in SCHEMA:
            self.execute(stmt.format(pk=pk))

    def ping(self) -> bool:
        try:
            self.query("SELECT 1")
            return True
        except Exception:
            return False

    # ------------------------------------------------------------------ #
    # Tirages
    # ------------------------------------------------------------------ #
    def insert_draw(self, d: Draw) -> bool:
        """Insère un tirage. Retourne False si ``game_id`` existe déjà (doublon)."""
        n = self.execute(
            "INSERT INTO draws (game_id, drawn_at, numbers, numbers_sorted, total, even_count, source, "
            "received_at, raw, extra) VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT (game_id) DO NOTHING",
            (d.game_id, d.drawn_at, ",".join(map(str, d.numbers)), ",".join(map(str, d.sorted_numbers)),
             d.total, d.even_count, d.source, utcnow(), d.raw, json.dumps(d.extra) if d.extra else None),
        )
        return n == 1

    @staticmethod
    def _row_to_draw(r: tuple) -> dict:
        return {
            "id": r[0], "game_id": r[1], "drawn_at": r[2],
            "numbers": [int(x) for x in r[3].split(",")],
            "numbers_sorted": [int(x) for x in r[4].split(",")],
            "total": r[5], "even_count": r[6], "source": r[7], "received_at": r[8],
        }

    def all_draws(self, sources: list[str] | None = None) -> list[dict]:
        """Tous les tirages, du plus ancien au plus récent."""
        q = f"SELECT {DRAW_COLUMNS} FROM draws"
        params: tuple = ()
        if sources:
            q += " WHERE source IN (" + ",".join("?" * len(sources)) + ")"
            params = tuple(sources)
        q += " ORDER BY drawn_at ASC, id ASC"
        return [self._row_to_draw(r) for r in self.query(q, params)]

    def search_draws(self, *, limit: int = 100, offset: int = 0, source: str | None = None,
                     min_sum: int | None = None, max_sum: int | None = None,
                     number: int | None = None, date_from: str | None = None,
                     date_to: str | None = None) -> tuple[int, list[dict]]:
        where, params = [], []
        if source:
            where.append("source = ?"); params.append(source)
        if min_sum is not None:
            where.append("total >= ?"); params.append(min_sum)
        if max_sum is not None:
            where.append("total <= ?"); params.append(max_sum)
        if number is not None:
            where.append("(',' || numbers_sorted || ',') LIKE ?"); params.append(f"%,{int(number)},%")
        if date_from:
            where.append("drawn_at >= ?"); params.append(date_from)
        if date_to:
            where.append("drawn_at <= ?"); params.append(date_to)
        w = (" WHERE " + " AND ".join(where)) if where else ""
        total = self.query(f"SELECT COUNT(*) FROM draws{w}", tuple(params))[0][0]
        rows = self.query(f"SELECT {DRAW_COLUMNS} FROM draws{w} ORDER BY drawn_at DESC, id DESC LIMIT ? OFFSET ?",
                          tuple(params) + (int(limit), int(offset)))
        return total, [self._row_to_draw(r) for r in rows]

    def last_draw(self) -> dict | None:
        r = self.query(f"SELECT {DRAW_COLUMNS} FROM draws ORDER BY drawn_at DESC, id DESC LIMIT 1")
        return self._row_to_draw(r[0]) if r else None

    def count_draws(self) -> dict:
        rows = self.query("SELECT source, COUNT(*) FROM draws GROUP BY source")
        by = {s: c for s, c in rows}
        return {"total": sum(by.values()), "by_source": by}

    def delete_draws(self, source: str) -> int:
        return self.execute("DELETE FROM draws WHERE source = ?", (source,))

    # ------------------------------------------------------------------ #
    # Cotes
    # ------------------------------------------------------------------ #
    def insert_odd(self, market: str, selection: str, odd: float, source: str,
                   game_id: str | None = None) -> float | None:
        """Enregistre une cote. Retourne la cote précédente si elle a changé, sinon None."""
        prev = self.query("SELECT odd FROM odds WHERE market = ? AND selection = ? ORDER BY id DESC LIMIT 1",
                          (market, selection))
        self.execute("INSERT INTO odds (game_id, market, selection, odd, source, captured_at) VALUES (?,?,?,?,?,?)",
                     (game_id, market, selection, float(odd), source, utcnow()))
        if prev and abs(prev[0][0] - float(odd)) > 1e-9:
            return prev[0][0]
        return None

    def latest_odds(self) -> list[dict]:
        rows = self.query(
            "SELECT o.market, o.selection, o.odd, o.source, o.captured_at, o.game_id FROM odds o "
            "JOIN (SELECT market, selection, MAX(id) AS mid FROM odds GROUP BY market, selection) l "
            "ON o.id = l.mid ORDER BY o.market, o.selection")
        return [{"market": r[0], "selection": r[1], "odd": r[2], "source": r[3],
                 "captured_at": r[4], "game_id": r[5]} for r in rows]

    # ------------------------------------------------------------------ #
    # Alertes et journaux
    # ------------------------------------------------------------------ #
    def add_alert(self, kind: str, severity: str, message: str) -> dict:
        now = utcnow()
        self.execute("INSERT INTO alerts (kind, severity, message, created_at) VALUES (?,?,?,?)",
                     (kind, severity, message, now))
        rid = self.query("SELECT MAX(id) FROM alerts")[0][0]
        return {"id": rid, "kind": kind, "severity": severity, "message": message,
                "created_at": now, "acknowledged": False}

    def recent_alert_exists(self, kind: str, since_iso: str) -> bool:
        return bool(self.query("SELECT 1 FROM alerts WHERE kind = ? AND created_at >= ? LIMIT 1", (kind, since_iso)))

    def list_alerts(self, limit: int = 100, only_open: bool = False) -> list[dict]:
        q = "SELECT id, kind, severity, message, created_at, acknowledged FROM alerts"
        if only_open:
            q += " WHERE acknowledged = 0"
        q += " ORDER BY id DESC LIMIT ?"
        return [{"id": r[0], "kind": r[1], "severity": r[2], "message": r[3], "created_at": r[4],
                 "acknowledged": bool(r[5])} for r in self.query(q, (int(limit),))]

    def ack_alert(self, alert_id: int) -> bool:
        return self.execute("UPDATE alerts SET acknowledged = 1 WHERE id = ?", (int(alert_id),)) == 1

    def log(self, level: str, component: str, message: str) -> None:
        self.execute("INSERT INTO logs (level, component, message, created_at) VALUES (?,?,?,?)",
                     (level, component, message[:2000], utcnow()))

    def list_logs(self, limit: int = 200, level: str | None = None) -> list[dict]:
        q = "SELECT id, level, component, message, created_at FROM logs"
        params: tuple = ()
        if level:
            q += " WHERE level = ?"; params = (level,)
        q += " ORDER BY id DESC LIMIT ?"
        return [{"id": r[0], "level": r[1], "component": r[2], "message": r[3], "created_at": r[4]}
                for r in self.query(q, params + (int(limit),))]

    # ------------------------------------------------------------------ #
    def info(self) -> dict:
        size = self.path.stat().st_size if self.path and self.path.exists() else None
        return {"engine": "postgresql" if self.is_pg else "sqlite",
                "path": str(self.path) if self.path else None,
                "size_bytes": size, "draws": self.count_draws(),
                "odds_rows": self.query("SELECT COUNT(*) FROM odds")[0][0],
                "alerts": self.query("SELECT COUNT(*) FROM alerts")[0][0]}

    def backup(self, dest_dir: Path | None = None) -> str:
        """Sauvegarde SQLite à chaud. Pour PostgreSQL, utiliser pg_dump (voir docker-compose)."""
        if self.is_pg or not self.path:
            raise RuntimeError("Sauvegarde intégrée disponible uniquement pour SQLite (PostgreSQL : pg_dump)")
        dest_dir = dest_dir or (PROJECT_ROOT / "data" / "backups")
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"sept-{datetime.now().strftime('%Y%m%d-%H%M%S')}.db"
        with self._lock:
            target = sqlite3.connect(str(dest))
            self._conn.backup(target)
            target.close()
        return str(dest)

    def close(self) -> None:
        self._conn.close()

