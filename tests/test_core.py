"""Tests : validation, base de données, analyses, cotes, connecteurs, collecteur."""
import asyncio
import json
import random

import pytest

from backend.analytics import stats
from backend.collectors.collector import Collector
from backend.connectors.base import ConnectorNotConfigured, DisabledConnector, FetchResult
from backend.connectors.factory import build_connector
from backend.connectors.json_feed import AccessDenied, JSONFeedConnector, get_path
from backend.connectors.melbet.official import MelBetOfficialConnector
from backend.connectors.tvbet.partner import TVBETPartnerConnector
from backend.database.db import Database
from backend.game.rules import GameRules, RulesError
from backend.odds import analysis as odds
from backend.services import ingest
from backend.services.alerts import AlertService
from backend.services.validation import DrawValidationError, validate_draw

RULES = GameRules()


@pytest.fixture
def db(tmp_path):
    d = Database(f"sqlite:///{tmp_path / 't.db'}")
    yield d
    d.close()


# ------------------------------------------------------------------ validation
def test_validate_ok():
    d = validate_draw(numbers="3-12-18-25-30-33-41", source="manual", rules=RULES, game_id="G1",
                      drawn_at="02/12/2026 13:05", declared_total=162)
    assert d.total == 162 and d.even_count == 3 and d.drawn_at.startswith("2026-12-02T13:05")


@pytest.mark.parametrize("nums,msg", [
    ([1, 2, 3, 4, 5, 6], "attendus"), ([1, 1, 2, 3, 4, 5, 6], "double"),
    ([0, 1, 2, 3, 4, 5, 6], "hors plage"), ([1, 2, 3, 4, 5, 6, 43], "hors plage"), ("a b c", "entier")])
def test_validate_rejects(nums, msg):
    with pytest.raises(DrawValidationError, match=msg):
        validate_draw(numbers=nums, source="manual", rules=RULES)


def test_validate_declared_total_mismatch():
    with pytest.raises(DrawValidationError, match="Somme"):
        validate_draw(numbers=[1, 2, 3, 4, 5, 6, 7], source="live", rules=RULES, declared_total=29)


def test_rules_color_validation():
    with pytest.raises(RulesError):
        GameRules(colors={"a": list(range(1, 22)), "b": list(range(21, 43))})
    with pytest.raises(RulesError):
        GameRules(colors={"a": list(range(1, 22))})


# ------------------------------------------------------------------ base de données
def test_db_dedupe_and_queries(db):
    r1 = ingest.ingest_one(db, RULES, "live", {"game_id": "A", "numbers": [1, 2, 3, 4, 5, 6, 7]})
    r2 = ingest.ingest_one(db, RULES, "live", {"game_id": "A", "numbers": [1, 2, 3, 4, 5, 6, 7]})
    r3 = ingest.ingest_one(db, RULES, "manual", {"game_id": "B", "numbers": "10 20 30 40 41 42 1",
                                                 "drawn_at": "2030-01-01T00:00:00Z"})
    assert (r1["status"], r2["status"], r3["status"]) == ("inserted", "duplicate", "inserted")
    assert db.count_draws() == {"total": 2, "by_source": {"live": 1, "manual": 1}}
    assert db.last_draw()["game_id"] == "B"
    total, rows = db.search_draws(number=20)
    assert total == 1 and rows[0]["game_id"] == "B"
    total, _ = db.search_draws(number=2)
    assert total == 1  # le "2" ne doit pas correspondre à 20, 42…
    total, _ = db.search_draws(min_sum=100)
    assert total == 1


def test_db_synthetic_id_dedupe(db):
    f = {"numbers": [1, 2, 3, 4, 5, 6, 7], "drawn_at": "2026-12-02T10:00:00Z"}
    assert ingest.ingest_one(db, RULES, "import", f)["status"] == "inserted"
    assert ingest.ingest_one(db, RULES, "import", f)["status"] == "duplicate"


def test_odds_change_and_alerts(db):
    assert db.insert_odd("total", "Plus de 150.5", 1.9, "manual") is None
    assert db.insert_odd("total", "Plus de 150.5", 1.85, "manual") == 1.9
    assert db.latest_odds()[0]["odd"] == 1.85
    a = db.add_alert("data_anomaly", "warning", "x")
    assert db.ack_alert(a["id"]) and db.list_alerts(only_open=True) == []


def test_backup(db, tmp_path):
    ingest.ingest_one(db, RULES, "live", {"game_id": "A", "numbers": [1, 2, 3, 4, 5, 6, 7]})
    path = db.backup(tmp_path / "bk")
    assert Database(f"sqlite:///{path}").count_draws()["total"] == 1


# ------------------------------------------------------------------ CSV
def test_csv_import_export(db):
    text = "game_id;drawn_at;n1;n2;n3;n4;n5;n6;n7;total\n" \
           "P1;2026-12-01 10:00;1;2;3;4;5;6;7;28\n" \
           "P2;2026-12-01 10:05;8;9;10;11;12;13;14;77\n" \
           "P1;2026-12-01 10:00;1;2;3;4;5;6;7;28\n" \
           "P3;2026-12-01 10:10;1;2;3;4;5;6;99;\n"
    rep = ingest.import_csv(db, RULES, text)
    assert (rep["inserted"], rep["duplicates"], rep["invalid"]) == (2, 1, 1)
    assert rep["errors"][0]["line"] == 5
    out = ingest.export_csv(db.all_draws())
    assert out.splitlines()[1].startswith("P1;")
    rep2 = ingest.import_csv(db, RULES, "game_id,drawn_at,numbers\nQ1,2026-12-01T11:00:00,3-12-18-25-30-33-41\n")
    assert rep2["inserted"] == 1


# ------------------------------------------------------------------ analyses
def make_draws(n, seed=7):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        nums = rng.sample(range(1, 43), 7)
        out.append({"game_id": f"G{i}", "drawn_at": f"2026-01-01T00:{i:06d}", "numbers": nums, "total": sum(nums),
                    "even_count": sum(1 for x in nums if x % 2 == 0), "source": "simulation"})
    return out


def test_sum_and_threshold_analysis():
    draws = make_draws(3000)
    s = stats.sum_analysis(draws, RULES)
    assert abs(s["mean"] - 150.5) < 2.5
    assert sum(b["observed"] for b in s["histogram"]) == 3000
    t = stats.threshold_analysis(draws, RULES, extra_under=[140.5])
    assert len(t["rows"]) == 13
    for r in t["rows"]:
        assert r["hits"] + r["misses"] == 3000
        assert abs(r["z_score"]) < 4.5


def test_number_analysis_and_chi2():
    draws = make_draws(5000)
    d = stats.number_analysis(draws, RULES)
    assert sum(n["hits"] for n in d["numbers"]) == 5000 * 7
    assert d["uniformity_test"]["p_value"] > 0.001
    last = draws[-1]["numbers"][0]
    assert d["numbers"][last - 1]["draws_since_last"] == 0
    # données biaisées : le test doit les détecter
    biased = [dict(x, numbers=[1, 2, 3] + x["numbers"][3:]) if i % 2 == 0 and not {1, 2, 3} & set(x["numbers"][3:]) else x
              for i, x in enumerate(draws)]
    assert stats.number_analysis(biased, RULES)["uniformity_test"]["p_value"] < 1e-6


def test_window():
    draws = make_draws(30)
    assert len(stats.window(draws, 20)) == 20 and stats.window(draws, 20)[-1] is draws[-1]
    assert len(stats.window(draws, 0)) == 30


def test_parity_and_colors():
    draws = make_draws(500)
    p = stats.parity_analysis(draws, RULES)
    assert sum(r["hits"] for r in p["rows"]) == 500
    assert stats.color_analysis(draws, RULES)["enabled"] is False
    rules = GameRules(colors={"x": list(range(1, 22)), "y": list(range(22, 43))})
    c = stats.color_analysis(draws, rules)
    assert c["colors"]["x"]["expected_count"] == pytest.approx(3.5)


def test_unusual_deviation_detects_bad_data():
    good = make_draws(1000)
    assert stats.unusual_deviations(good, RULES) == []
    bad = [dict(d, total=270) for d in good]
    assert stats.unusual_deviations(bad, RULES)


def test_empty_analyses():
    assert stats.sum_analysis([], RULES)["mean"] is None
    assert stats.threshold_analysis([], RULES)["rows"][0]["observed_frequency"] is None
    assert stats.number_analysis([], RULES)["uniformity_test"] is None


# ------------------------------------------------------------------ cotes
def test_odds_analysis():
    assert odds.overround([1.9, 1.9]) == pytest.approx(2 / 1.9)
    assert odds.fair_probabilities([1.9, 1.9]) == pytest.approx([0.5, 0.5])
    m = odds.compare_market("total", [{"selection": "Plus de 150.5", "odd": 1.9},
                                      {"selection": "Moins de 150,5", "odd": 1.9}], RULES)
    assert m["rows"][0]["theoretical_probability"] == pytest.approx(0.5)
    assert m["rows"][1]["theoretical_probability"] == pytest.approx(0.5)
    assert m["rows"][0]["expected_value_per_unit"] == pytest.approx(-0.05)
    assert m["margin_percent"] == pytest.approx((2 / 1.9 - 1) * 100)
    assert odds.theoretical_probability_for("numero", "7", RULES) == pytest.approx(1 / 6)
    assert odds.theoretical_probability_for("pair_impair", "Plus d'impairs", RULES) == pytest.approx(0.5)
    assert odds.theoretical_probability_for("inconnu", "x", RULES) is None
    with pytest.raises(ValueError):
        odds.implied_probability(1.0)


# ------------------------------------------------------------------ connecteurs
class FakeResp:
    def __init__(self, status, payload):
        self.status_code, self._p = status, payload

    def json(self):
        return self._p

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


FEED_CFG = {
    "authorization_confirmed": True, "url": "env:TEST_FEED_URL",
    "headers": {"Authorization": "env:TEST_FEED_KEY"},
    "items_path": "data.games",
    "fields": {"game_id": "id", "drawn_at": "ts", "numbers": "result.balls", "total": "result.sum",
               "status": "state", "status_finished_values": ["done"]},
    "odds": {"items_path": "data.odds", "market": "m", "selection": "s", "odd": "o"},
}
PAYLOAD = {"data": {"games": [
    {"id": 101, "ts": 1764680000, "state": "done", "result": {"balls": [5, 9, 13, 22, 30, 37, 41], "sum": 157}},
    {"id": 102, "ts": 1764680300, "state": "running", "result": {"balls": None}},
], "odds": [{"m": "total", "s": "Plus de 150.5", "o": 1.88}]}}


def test_json_feed_requires_authorization(monkeypatch):
    with pytest.raises(ConnectorNotConfigured, match="authorization_confirmed"):
        JSONFeedConnector({**FEED_CFG, "authorization_confirmed": False})
    with pytest.raises(ConnectorNotConfigured, match="TEST_FEED_URL"):
        JSONFeedConnector(FEED_CFG)


def test_json_feed_parse_and_headers(monkeypatch):
    monkeypatch.setenv("TEST_FEED_URL", "https://exemple.invalid/flux")
    monkeypatch.setenv("TEST_FEED_KEY", "Bearer secret")
    sess = FakeSession([FakeResp(200, PAYLOAD)])
    c = JSONFeedConnector(FEED_CFG, session=sess)
    res = c.fetch()
    assert len(res.draws) == 1 and res.draws[0]["game_id"] == 101 and res.draws[0]["total"] == 157
    assert res.odds[0]["odd"] == 1.88
    assert sess.calls[0][2]["headers"]["Authorization"] == "Bearer secret"


def test_json_feed_access_denied(monkeypatch):
    monkeypatch.setenv("TEST_FEED_URL", "https://exemple.invalid/flux")
    monkeypatch.setenv("TEST_FEED_KEY", "k")
    c = JSONFeedConnector(FEED_CFG, session=FakeSession([FakeResp(403, {})]))
    with pytest.raises(AccessDenied):
        c.fetch()


def test_get_path():
    assert get_path({"a": [{"b": 3}]}, "a.0.b") == 3
    assert get_path({"a": 1}, "") == {"a": 1}
    assert get_path({"a": None}, "a.b") is None


def test_official_connectors_refuse_without_access():
    with pytest.raises(ConnectorNotConfigured, match="TVBET"):
        TVBETPartnerConnector({})
    with pytest.raises(ConnectorNotConfigured, match="MelBet"):
        MelBetOfficialConnector({})
    c = build_connector({"type": "tvbet_partner", "tvbet_partner": {}}, RULES)
    assert isinstance(c, DisabledConnector)
    assert isinstance(build_connector({"type": "none"}, RULES), DisabledConnector)
    assert build_connector({"type": "simulation"}, RULES).source == "simulation"


# ------------------------------------------------------------------ collecteur
class ScriptedConnector:
    name, source, poll_interval = "script", "live", 0.01

    def __init__(self, results):
        self.results = list(results)

    def fetch(self):
        r = self.results.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def describe(self):
        return {"name": self.name, "source": self.source, "poll_interval": self.poll_interval}

    def close(self):
        pass


def test_collector_poll_dedupe_invalid_and_odds(db):
    async def run():
        res = FetchResult(draws=[{"game_id": "X1", "numbers": [1, 2, 3, 4, 5, 6, 7]},
                                 {"game_id": "X2", "numbers": [1, 2, 3]}],
                          odds=[{"market": "total", "selection": "Plus de 150.5", "odd": 1.9}])
        res2 = FetchResult(draws=[{"game_id": "X1", "numbers": [1, 2, 3, 4, 5, 6, 7]}],
                           odds=[{"market": "total", "selection": "Plus de 150.5", "odd": 1.8}])
        col = Collector(db, RULES, ScriptedConnector([res, res2]), AlertService(db))
        r1 = await col.poll_once()
        r2 = await col.poll_once()
        return col, r1, r2

    col, r1, r2 = asyncio.run(run())
    assert r1 == {"inserted": 1, "duplicates": 0, "invalid": 1, "odds_changed": 0}
    assert r2 == {"inserted": 0, "duplicates": 1, "invalid": 0, "odds_changed": 1}
    kinds = {a["kind"] for a in db.list_alerts()}
    assert {"data_anomaly", "odds_changed"} <= kinds
    assert col.state["status"] == "connecté" and col.state["last_draw_received_at"]


def test_collector_reconnects_after_failures(db):
    async def run():
        ok = FetchResult(draws=[{"game_id": "R1", "numbers": [8, 9, 10, 11, 12, 13, 14]}])
        conn = ScriptedConnector([ConnectionError("réseau")] * 3 + [ok] + [FetchResult()] * 1000)
        col = Collector(db, RULES, conn, AlertService(db))
        col.MAX_BACKOFF = 0.05
        col.start()
        for _ in range(200):
            await asyncio.sleep(0.02)
            if col.state["draws_inserted"]:
                break
        await col.stop()
        return col

    col = asyncio.run(run())
    assert col.state["draws_inserted"] == 1
    assert any(a["kind"] == "feed_interrupted" for a in db.list_alerts())
    assert any("Flux rétabli" in l["message"] for l in db.list_logs())


def test_collector_not_configured_status(db):
    async def run():
        col = Collector(db, RULES, DisabledConnector("pas d'accès"), AlertService(db))
        col.start()
        await asyncio.sleep(0.1)
        st = dict(col.state)
        await col.stop()
        return st

    st = asyncio.run(run())
    assert st["status"] == "non_configuré" and "pas d'accès" in st["last_error"]


def test_parse_pasted_results(db):
    txt = ("7Bet  Partie 123456789  02.12.2026 13:05\n3 12 18 25 30 33 41  Somme 162\n"
           "Partie 123456790 02.12.2026 13:10\n5\n9\n13\n22\n30\n37\n41\nCote 1.85 ; 14:20 ; 1 2 3")
    rows = ingest.parse_pasted(txt)
    assert [r["numbers"] for r in rows] == [[3, 12, 18, 25, 30, 33, 41], [5, 9, 13, 22, 30, 37, 41]]
    assert rows[0]["game_id"] == "123456789" and rows[0]["total"] == 162 and rows[1]["drawn_at"] == "02.12.2026 13:10"
    rep = ingest.import_pasted(db, RULES, txt)
    assert rep["inserted"] == 2
    assert ingest.import_pasted(db, RULES, txt)["duplicates"] == 2
