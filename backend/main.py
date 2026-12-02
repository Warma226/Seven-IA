"""SEPT INTELLIGENCE — application web (API REST + WebSocket + tableau de bord).

Lancement :
    uvicorn backend.main:app --host 127.0.0.1 --port 8000

L'application utilise FastAPI si installé (documentation interactive sur /docs),
sinon Starlette seul (FastAPI est construit dessus) : les mêmes routes
fonctionnent dans les deux cas.
"""
from __future__ import annotations

import contextlib
import json
import time
from collections import defaultdict, deque
from pathlib import Path

from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from backend.analytics import stats
from backend.collectors.collector import Collector
from backend.config import Settings
from backend.connectors.factory import build_connector, load_connector_config, save_connector_config
from backend.database.db import Database
from backend.game.rules import GameRules, RulesError, load_rules, save_rules
from backend.odds import analysis as odds_analysis
from backend.probability import exact
from backend.services import ingest
from backend.services.alerts import AlertService
from backend.services.hub import Hub

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = PROJECT_ROOT / "frontend" / "public"
VERSION = "1.0.0"


class AppState:
    settings: Settings
    db: Database
    rules: GameRules
    hub: Hub
    alerts: AlertService
    collector: Collector


S = AppState()


# --------------------------------------------------------------------------- #
# Utilitaires
# --------------------------------------------------------------------------- #
def ok(data, status: int = 200) -> JSONResponse:
    return JSONResponse(json.loads(json.dumps(data, default=str)), status_code=status)


def err(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def require_admin(request: Request) -> JSONResponse | None:
    token = S.settings.admin_token
    if not token:
        return err("Administration désactivée : définissez ADMIN_TOKEN dans le fichier .env", 503)
    if request.headers.get("x-admin-token") != token:
        return err("Jeton administrateur invalide", 401)
    return None


def qint(request: Request, name: str, default=None, lo=None, hi=None):
    v = request.query_params.get(name)
    if v in (None, ""):
        return default
    try:
        x = int(v)
    except ValueError:
        raise ValueError(f"Paramètre '{name}' : entier attendu")
    if lo is not None:
        x = max(lo, x)
    if hi is not None:
        x = min(hi, x)
    return x


def qfloats(request: Request, name: str) -> list[float]:
    v = request.query_params.get(name, "")
    return [float(x.replace(",", ".")) for x in v.split(";") if x.strip()] if v else []


REAL_SOURCES = ["live", "import", "manual"]


def scoped_draws(request: Request) -> tuple[list[dict], dict]:
    """Sélectionne les tirages analysés. scope = auto | reel | simulation | tout."""
    scope = request.query_params.get("scope", "auto")
    if scope == "reel":
        draws = S.db.all_draws(REAL_SOURCES)
    elif scope == "simulation":
        draws = S.db.all_draws(["simulation"])
    elif scope == "tout":
        draws = S.db.all_draws()
    else:
        draws = S.db.all_draws(REAL_SOURCES)
        scope = "reel"
        if not draws:
            draws = S.db.all_draws(["simulation"])
            scope = "simulation" if draws else "reel"
    w = qint(request, "window", 0, lo=0)
    sub = list(stats.window(draws, w))
    return sub, {"scope": scope, "simulated": scope in ("simulation", "tout") and any(
        d["source"] == "simulation" for d in sub), "window": w, "available": len(draws)}


# --------------------------------------------------------------------------- #
# Routes publiques
# --------------------------------------------------------------------------- #
async def health(request: Request):
    return ok({"status": "ok", "version": VERSION, "database": S.db.ping()})


async def status(request: Request):
    counts = S.db.count_draws()
    real = S.db.all_draws(REAL_SOURCES)
    # le dernier tirage affiché suit la même règle que les analyses : réel en priorité
    last = real[-1] if real else S.db.last_draw()
    return ok({
        "version": VERSION,
        "collector": S.collector.public_state(),
        "last_draw": last,
        "draws": counts,
        "historical_mean_real": (sum(d["total"] for d in real) / len(real)) if real else None,
        "theoretical_mean": exact.sum_moments(S.rules.total_balls, S.rules.drawn_balls)["mean"],
        "database_ok": S.db.ping(),
        "websocket_clients": S.hub.count,
        "colors_configured": S.rules.colors_enabled,
    })


async def get_rules(request: Request):
    return ok(S.rules.to_dict())


async def list_draws(request: Request):
    try:
        total, rows = S.db.search_draws(
            limit=qint(request, "limit", 100, 1, 1000), offset=qint(request, "offset", 0, 0),
            source=request.query_params.get("source") or None,
            min_sum=qint(request, "min_sum"), max_sum=qint(request, "max_sum"),
            number=qint(request, "number", None, 1, S.rules.total_balls),
            date_from=request.query_params.get("date_from") or None,
            date_to=request.query_params.get("date_to") or None)
    except ValueError as exc:
        return err(str(exc))
    return ok({"total": total, "items": rows})


async def export_draws(request: Request):
    source = request.query_params.get("source")
    draws = S.db.all_draws([source] if source else None)
    return PlainTextResponse(ingest.export_csv(draws), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="sept-intelligence-tirages.csv"'})


async def analysis_sums(request: Request):
    try:
        draws, meta = scoped_draws(request)
    except ValueError as exc:
        return err(str(exc))
    return ok({**meta, **stats.sum_analysis(draws, S.rules)})


async def analysis_thresholds(request: Request):
    try:
        draws, meta = scoped_draws(request)
        res = stats.threshold_analysis(draws, S.rules, qfloats(request, "extra_under"), qfloats(request, "extra_over"))
    except ValueError as exc:
        return err(str(exc))
    return ok({**meta, **res})


async def analysis_numbers(request: Request):
    try:
        draws, meta = scoped_draws(request)
    except ValueError as exc:
        return err(str(exc))
    return ok({**meta, **stats.number_analysis(draws, S.rules, windows=(20, 50, 100, 500))})


async def analysis_parity(request: Request):
    try:
        draws, meta = scoped_draws(request)
    except ValueError as exc:
        return err(str(exc))
    return ok({**meta, **stats.parity_analysis(draws, S.rules)})


async def analysis_colors(request: Request):
    try:
        draws, meta = scoped_draws(request)
    except ValueError as exc:
        return err(str(exc))
    return ok({**meta, **stats.color_analysis(draws, S.rules)})


async def probability_summary(request: Request):
    return ok(exact.theoretical_summary(S.rules))


async def probability_sum_distribution(request: Request):
    N, k = S.rules.total_balls, S.rules.drawn_balls
    counts = exact.sum_distribution_counts(N, k)
    total = exact.total_combinations(N, k)
    return ok({"combinations": total, "moments": exact.sum_moments(N, k),
               "distribution": [{"sum": s, "combinations": c, "probability": c / total} for s, c in counts.items()]})


async def probability_custom(request: Request):
    """P(somme < x), P(somme > x) ou P(a <= somme <= b) pour un seuil libre."""
    N, k = S.rules.total_balls, S.rules.drawn_balls
    try:
        if "between" in request.query_params:
            a, b = [float(x) for x in request.query_params["between"].split(";")]
            return ok({"between": [a, b], "probability": exact.prob_sum_between(a, b, N, k)})
        t = float(request.query_params.get("threshold", "150.5").replace(",", "."))
    except ValueError:
        return err("Paramètres invalides")
    return ok({"threshold": t, "under": exact.prob_sum_under(t, N, k), "over": exact.prob_sum_over(t, N, k)})


async def odds_latest(request: Request):
    return ok({"items": S.db.latest_odds()})


async def odds_compare(request: Request):
    latest = S.db.latest_odds()
    by_market: dict[str, list] = defaultdict(list)
    for o in latest:
        by_market[o["market"]].append({"selection": o["selection"], "odd": o["odd"]})
    markets = []
    for m, sels in by_market.items():
        try:
            markets.append(odds_analysis.compare_market(m, sels, S.rules))
        except ValueError as exc:
            markets.append({"market": m, "error": str(exc)})
    return ok({"markets": markets,
               "warning": "Une probabilité implicite inférieure à la probabilité théorique ne garantit aucun gain : "
                          "chaque tirage est aléatoire et la marge du jeu s'applique sur la durée."})


async def alerts_list(request: Request):
    return ok({"items": S.db.list_alerts(limit=qint(request, "limit", 100, 1, 500),
                                         only_open=request.query_params.get("open") == "1")})


# --------------------------------------------------------------------------- #
# Routes d'administration (en-tête X-Admin-Token)
# --------------------------------------------------------------------------- #
async def manual_draw(request: Request):
    if (e := require_admin(request)):
        return e
    try:
        body = await request.json()
    except Exception:
        return err("JSON invalide")
    res = ingest.ingest_one(S.db, S.rules, "manual", body)
    if res["status"] == "inserted":
        await S.hub.broadcast({"type": "draw", "draw": res["draw"]})
        S.db.log("INFO", "saisie", f"Tirage manuel {res['draw']['game_id']}")
    return ok(res, 201 if res["status"] == "inserted" else (409 if res["status"] == "duplicate" else 422))


async def import_csv(request: Request):
    if (e := require_admin(request)):
        return e
    body = await request.body()
    if len(body) > 20 * 1024 * 1024:
        return err("Fichier trop volumineux (20 Mo max)", 413)
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        text = body.decode("latin-1")
    report = ingest.import_csv(S.db, S.rules, text)
    S.db.log("INFO", "import", f"Import CSV : {report['inserted']} ajoutés, {report['duplicates']} doublons, "
                               f"{report['invalid']} rejetés")
    await S.hub.broadcast({"type": "refresh"})
    return ok(report)


async def import_paste(request: Request):
    """Texte copié depuis une page de résultats : les tirages y sont détectés automatiquement."""
    if (e := require_admin(request)):
        return e
    body = await request.body()
    if len(body) > 2 * 1024 * 1024:
        return err("Texte trop volumineux (2 Mo max)", 413)
    report = ingest.import_pasted(S.db, S.rules, body.decode("utf-8", errors="replace"))
    S.db.log("INFO", "import", f"Collage : {report['inserted']} ajoutés, {report['duplicates']} doublons, "
                               f"{report['invalid']} rejetés")
    await S.hub.broadcast({"type": "refresh"})
    return ok(report)


async def odds_submit(request: Request):
    if (e := require_admin(request)):
        return e
    try:
        body = await request.json()
        market = str(body["market"]).strip()
        sels = [{"selection": str(s["selection"]).strip(), "odd": float(s["odd"])} for s in body["selections"]]
        odds_analysis.overround([s["odd"] for s in sels])  # valide les cotes (> 1)
    except Exception as exc:
        return err(f"Requête invalide : {exc}")
    for s in sels:
        prev = S.db.insert_odd(market, s["selection"], s["odd"], "manual", body.get("game_id"))
        if prev is not None:
            await S.alerts.raise_alert("odds_changed", "info", f"Cote {market} / {s['selection']} : {prev} → {s['odd']}")
    return ok(odds_analysis.compare_market(market, sels, S.rules), 201)


async def alert_ack(request: Request):
    if (e := require_admin(request)):
        return e
    try:
        aid = int(request.path_params["alert_id"])
    except ValueError:
        return err("Identifiant invalide")
    return ok({"acknowledged": S.db.ack_alert(aid)})


async def admin_logs(request: Request):
    if (e := require_admin(request)):
        return e
    return ok({"items": S.db.list_logs(limit=qint(request, "limit", 200, 1, 2000),
                                       level=request.query_params.get("level") or None)})


async def admin_connector_get(request: Request):
    if (e := require_admin(request)):
        return e
    return ok({"config": load_connector_config(), "state": S.collector.public_state()})


async def admin_connector_put(request: Request):
    if (e := require_admin(request)):
        return e
    try:
        cfg = await request.json()
        save_connector_config(cfg)
    except Exception as exc:
        return err(f"Configuration invalide : {exc}")
    await S.collector.replace_connector(build_connector(cfg, S.rules))
    S.db.log("INFO", "admin", f"Connecteur reconfiguré : {cfg.get('type')}")
    return ok({"state": S.collector.public_state()})


async def admin_connector_restart(request: Request):
    if (e := require_admin(request)):
        return e
    await S.collector.replace_connector(build_connector(load_connector_config(), S.rules))
    return ok({"state": S.collector.public_state()})


async def admin_connector_poll(request: Request):
    if (e := require_admin(request)):
        return e
    try:
        report = await S.collector.poll_once()
    except Exception as exc:
        return err(f"{type(exc).__name__}: {exc}", 502)
    return ok({"report": report, "state": S.collector.public_state()})


async def admin_rules_put(request: Request):
    if (e := require_admin(request)):
        return e
    try:
        rules = GameRules.from_dict(await request.json())
        save_rules(rules)
    except (RulesError, ValueError, TypeError) as exc:
        return err(f"Règles invalides : {exc}")
    S.rules = rules
    S.collector.rules = rules
    S.db.log("INFO", "admin", "Règles du jeu mises à jour")
    return ok(rules.to_dict())


async def admin_db(request: Request):
    if (e := require_admin(request)):
        return e
    return ok(S.db.info())


async def admin_backup(request: Request):
    if (e := require_admin(request)):
        return e
    try:
        path = S.db.backup()
    except Exception as exc:
        return err(str(exc), 400)
    S.db.log("INFO", "admin", f"Sauvegarde : {path}")
    return ok({"backup": path})


async def admin_delete_draws(request: Request):
    if (e := require_admin(request)):
        return e
    source = request.query_params.get("source")
    if source != "simulation" and request.query_params.get("confirm") != "OUI":
        return err("Suppression de données réelles : ajoutez confirm=OUI")
    if not source:
        return err("Paramètre 'source' requis")
    n = S.db.delete_draws(source)
    S.db.log("WARNING", "admin", f"{n} tirages '{source}' supprimés")
    await S.hub.broadcast({"type": "refresh"})
    return ok({"deleted": n})


async def admin_check(request: Request):
    """Vérifie le jeton (utilisé par la page Administration)."""
    if (e := require_admin(request)):
        return e
    return ok({"ok": True})


# --------------------------------------------------------------------------- #
# WebSocket
# --------------------------------------------------------------------------- #
async def ws_endpoint(websocket: WebSocket):
    await websocket.accept()
    await S.hub.register(websocket)
    try:
        await websocket.send_text(json.dumps({"type": "hello", "collector": S.collector.public_state(),
                                              "last_draw": S.db.last_draw()}, default=str))
        while True:
            await websocket.receive_text()  # ping du client
    except WebSocketDisconnect:
        pass
    finally:
        await S.hub.unregister(websocket)


# --------------------------------------------------------------------------- #
# Limitation des requêtes (middleware ASGI pur)
# --------------------------------------------------------------------------- #
class RateLimitMiddleware:
    def __init__(self, app, per_minute: int = 240):
        self.app = app
        self.per_minute = per_minute
        self.hits: dict[str, deque] = defaultdict(deque)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith("/api") and self.per_minute > 0:
            ip = (scope.get("client") or ("?", 0))[0]
            q = self.hits[ip]
            now = time.monotonic()
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.per_minute:
                resp = JSONResponse({"error": "Trop de requêtes, réessayez dans une minute"}, status_code=429)
                await resp(scope, receive, send)
                return
            q.append(now)
        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers += [(b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
                            (b"referrer-policy", b"no-referrer")]
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_wrapper)


# --------------------------------------------------------------------------- #
# Assemblage
# --------------------------------------------------------------------------- #
ROUTES = [
    ("/api/health", health, ["GET"]),
    ("/api/status", status, ["GET"]),
    ("/api/rules", get_rules, ["GET"]),
    ("/api/draws", list_draws, ["GET"]),
    ("/api/draws", manual_draw, ["POST"]),
    ("/api/draws/export.csv", export_draws, ["GET"]),
    ("/api/import/csv", import_csv, ["POST"]),
    ("/api/import/paste", import_paste, ["POST"]),
    ("/api/analysis/sums", analysis_sums, ["GET"]),
    ("/api/analysis/thresholds", analysis_thresholds, ["GET"]),
    ("/api/analysis/numbers", analysis_numbers, ["GET"]),
    ("/api/analysis/parity", analysis_parity, ["GET"]),
    ("/api/analysis/colors", analysis_colors, ["GET"]),
    ("/api/probability/summary", probability_summary, ["GET"]),
    ("/api/probability/sum-distribution", probability_sum_distribution, ["GET"]),
    ("/api/probability/custom", probability_custom, ["GET"]),
    ("/api/odds", odds_latest, ["GET"]),
    ("/api/odds", odds_submit, ["POST"]),
    ("/api/odds/compare", odds_compare, ["GET"]),
    ("/api/alerts", alerts_list, ["GET"]),
    ("/api/alerts/{alert_id}/ack", alert_ack, ["POST"]),
    ("/api/admin/check", admin_check, ["GET"]),
    ("/api/admin/logs", admin_logs, ["GET"]),
    ("/api/admin/connector", admin_connector_get, ["GET"]),
    ("/api/admin/connector", admin_connector_put, ["PUT"]),
    ("/api/admin/connector/restart", admin_connector_restart, ["POST"]),
    ("/api/admin/connector/poll", admin_connector_poll, ["POST"]),
    ("/api/admin/rules", admin_rules_put, ["PUT"]),
    ("/api/admin/db", admin_db, ["GET"]),
    ("/api/admin/backup", admin_backup, ["POST"]),
    ("/api/admin/draws", admin_delete_draws, ["DELETE"]),
]


def create_app(settings: Settings | None = None, start_collector: bool | None = None):
    settings = settings or Settings.from_env()

    @contextlib.asynccontextmanager
    async def lifespan(app):
        S.settings = settings
        S.db = Database(settings.database_url)
        S.rules = load_rules()
        S.hub = Hub()
        S.alerts = AlertService(S.db, S.hub)
        S.collector = Collector(S.db, S.rules, build_connector(load_connector_config(), S.rules), S.alerts, S.hub)
        S.db.log("INFO", "app", f"Démarrage SEPT INTELLIGENCE {VERSION}")
        autostart = settings.autostart_collector if start_collector is None else start_collector
        if autostart:
            S.collector.start()
        try:
            yield
        finally:
            await S.collector.stop()
            S.db.log("INFO", "app", "Arrêt")
            S.db.close()

    try:
        from fastapi import FastAPI  # type: ignore

        app = FastAPI(title="SEPT INTELLIGENCE", version=VERSION, lifespan=lifespan)
        for path, handler, methods in ROUTES:
            app.add_api_route(path, handler, methods=methods)
        app.add_api_websocket_route("/ws", ws_endpoint)
        if FRONTEND_DIR.exists():
            app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
    except ImportError:
        from starlette.applications import Starlette
        from starlette.routing import Mount, Route, WebSocketRoute

        routes = [Route(p, h, methods=m) for p, h, m in ROUTES] + [WebSocketRoute("/ws", ws_endpoint)]
        if FRONTEND_DIR.exists():
            routes.append(Mount("/", app=StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend"))
        app = Starlette(routes=routes, lifespan=lifespan)

    if settings.cors_origins:
        from starlette.middleware.cors import CORSMiddleware
        app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                           allow_methods=["*"], allow_headers=["*"])
    app.add_middleware(RateLimitMiddleware, per_minute=settings.rate_limit_per_minute)
    app.add_middleware(SecurityHeadersMiddleware)
    return app


app = create_app()


if __name__ == "__main__":  # python -m backend.main
    import uvicorn  # type: ignore

    st = Settings.from_env()
    uvicorn.run("backend.main:app", host=st.host, port=st.port)

