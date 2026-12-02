"""Tests de bout en bout de l'API (sans serveur réseau)."""
import asyncio

import pytest

from backend.config import Settings
from backend.main import create_app
from tests.asgi_client import ASGITestClient

ADMIN = {"X-Admin-Token": "test-token"}


@pytest.fixture
def settings(tmp_path, monkeypatch):
    # isole la configuration du connecteur pour ne pas toucher config/connector.json
    import backend.connectors.factory as f
    monkeypatch.setattr(f, "CONNECTOR_CONFIG", tmp_path / "connector.json")
    monkeypatch.setattr(f, "CONNECTOR_EXAMPLE", tmp_path / "absent.json")
    return Settings(database_url=f"sqlite:///{tmp_path / 'api.db'}", admin_token="test-token", host="127.0.0.1",
                    port=8000, rate_limit_per_minute=10_000, cors_origins=[], autostart_collector=False)


def run(coro):
    return asyncio.run(coro)


def test_full_flow(settings):
    async def scenario():
        app = create_app(settings, start_collector=False)
        async with ASGITestClient(app) as c:
            r = await c.request("GET", "/api/health")
            assert r.status_code == 200 and r.json()["database"] is True

            # admin protégé
            assert (await c.request("POST", "/api/draws", json_body={"numbers": [1, 2, 3, 4, 5, 6, 7]})).status_code == 401

            r = await c.request("POST", "/api/draws", headers=ADMIN,
                                json_body={"game_id": "M1", "numbers": "3 12 18 25 30 33 41"})
            assert r.status_code == 201 and r.json()["draw"]["total"] == 162
            assert (await c.request("POST", "/api/draws", headers=ADMIN,
                                    json_body={"game_id": "M1", "numbers": "3 12 18 25 30 33 41"})).status_code == 409
            assert (await c.request("POST", "/api/draws", headers=ADMIN,
                                    json_body={"numbers": "1 2 3"})).status_code == 422

            csv = "game_id;drawn_at;numbers\n" + "\n".join(
                f"C{i};2026-11-30T{i // 60:02d}:{i % 60:02d}:00Z;{'-'.join(map(str, [(i + j * 5) % 42 + 1 for j in range(7)]))}"
                for i in range(120))
            r = await c.request("POST", "/api/import/csv", body=csv.encode(), headers={**ADMIN, "content-type": "text/csv"})
            assert r.json()["inserted"] == 120, r.json()

            st = (await c.request("GET", "/api/status")).json()
            assert st["draws"]["total"] == 121 and st["collector"]["status"] == "arrêté"

            for path in ("sums", "thresholds", "numbers", "parity", "colors"):
                r = await c.request("GET", f"/api/analysis/{path}?window=100&scope=reel")
                assert r.status_code == 200, (path, r.text)
            s = (await c.request("GET", "/api/analysis/sums?window=50")).json()
            assert s["count"] == 50 and s["scope"] == "reel"
            t = (await c.request("GET", "/api/analysis/thresholds?extra_under=140,5")).json()
            assert any(row["threshold"] == 140.5 for row in t["rows"])

            r = (await c.request("GET", "/api/draws?number=41&limit=5")).json()
            assert r["total"] >= 1 and all(41 in d["numbers"] for d in r["items"])
            exp = await c.request("GET", "/api/draws/export.csv")
            assert exp.text.count("\n") == 122

            p = (await c.request("GET", "/api/probability/custom?threshold=150.5")).json()
            assert p["under"] == pytest.approx(0.5)
            d = (await c.request("GET", "/api/probability/sum-distribution")).json()
            assert d["combinations"] == 26_978_328

            r = await c.request("POST", "/api/odds", headers=ADMIN, json_body={
                "market": "total", "selections": [{"selection": "Plus de 150.5", "odd": 1.9},
                                                  {"selection": "Moins de 150.5", "odd": 1.9}]})
            assert r.status_code == 201
            cmp_ = (await c.request("GET", "/api/odds/compare")).json()
            assert cmp_["markets"][0]["rows"][0]["theoretical_probability"] == pytest.approx(0.5)

            # connecteur : simulation puis interrogation manuelle
            r = await c.request("PUT", "/api/admin/connector", headers=ADMIN, json_body={"type": "simulation",
                                "simulation": {"poll_interval_seconds": 3600}})
            assert r.status_code == 200
            r = await c.request("POST", "/api/admin/connector/poll", headers=ADMIN)
            assert r.json()["report"]["inserted"] == 1
            r = await c.request("DELETE", "/api/admin/draws?source=simulation", headers=ADMIN)
            assert r.json()["deleted"] >= 1
            assert (await c.request("DELETE", "/api/admin/draws?source=import", headers=ADMIN)).status_code == 400

            # règles : couleurs invalides refusées, valides acceptées
            bad = {"colors": {"a": list(range(1, 30))}}
            assert (await c.request("PUT", "/api/admin/rules", headers=ADMIN, json_body=bad)).status_code == 400

            assert (await c.request("GET", "/api/admin/db", headers=ADMIN)).json()["engine"] == "sqlite"
            assert "backup" in (await c.request("POST", "/api/admin/backup", headers=ADMIN)).json()
            assert (await c.request("GET", "/api/admin/logs", headers=ADMIN)).json()["items"]
            assert (await c.request("GET", "/api/alerts")).status_code == 200

            home = await c.request("GET", "/")
            assert home.status_code == 200 and "SEPT INTELLIGENCE" in home.text
            assert home.headers.get("x-frame-options") == "DENY"

    run(scenario())


def test_admin_disabled_without_token(settings):
    settings.admin_token = ""

    async def scenario():
        async with ASGITestClient(create_app(settings, start_collector=False)) as c:
            r = await c.request("GET", "/api/admin/db", headers={"X-Admin-Token": ""})
            assert r.status_code == 503

    run(scenario())


def test_rate_limit(settings):
    settings.rate_limit_per_minute = 3

    async def scenario():
        async with ASGITestClient(create_app(settings, start_collector=False)) as c:
            codes = [(await c.request("GET", "/api/health")).status_code for _ in range(5)]
            assert codes[:3] == [200, 200, 200] and codes[3] == 429

    run(scenario())
