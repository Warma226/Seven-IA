"""Moteur d'analyse statistique des tirages enregistrés.

IMPORTANT : tout ce qui est calculé ici est une FRÉQUENCE OBSERVÉE sur le passé.
Les tirages sont indépendants : une fréquence passée élevée ou faible ne modifie
pas la probabilité du tirage suivant. Les fonctions renvoient systématiquement la
probabilité théorique à côté de la fréquence observée pour éviter toute confusion.
"""
from __future__ import annotations

import math
import statistics
from typing import Iterable, Sequence

from backend.probability import exact

DISCLAIMER = (
    "Fréquences observées sur l'historique. Chaque tirage est indépendant : "
    "ces chiffres ne prédisent pas le prochain tirage."
)


def window(draws: Sequence[dict], size: int) -> Sequence[dict]:
    """Les ``size`` tirages les plus récents (``draws`` est trié du plus ancien au plus récent).

    ``size`` = 0 signifie historique complet.
    """
    if size and size > 0:
        return draws[-size:]
    return draws


def _z_score(observed: int, n: int, p: float) -> float | None:
    if n == 0 or p <= 0 or p >= 1:
        return None
    sd = math.sqrt(n * p * (1 - p))
    return (observed - n * p) / sd


def _two_sided_p(z: float | None) -> float | None:
    if z is None:
        return None
    return math.erfc(abs(z) / math.sqrt(2))


def _chi2_sf(x: float, df: int) -> float:
    """Valeur p (queue droite) d'un khi-deux, approximation de Wilson-Hilferty."""
    if df <= 0:
        return float("nan")
    if x <= 0:
        return 1.0
    t = ((x / df) ** (1 / 3) - (1 - 2 / (9 * df))) / math.sqrt(2 / (9 * df))
    return 0.5 * math.erfc(t / math.sqrt(2))


# --------------------------------------------------------------------------- #
# Sommes
# --------------------------------------------------------------------------- #
def sum_analysis(draws: Sequence[dict], rules) -> dict:
    sums = [d["total"] for d in draws]
    theo = exact.sum_moments(rules.total_balls, rules.drawn_balls)
    out: dict = {"count": len(sums), "theoretical": theo, "disclaimer": DISCLAIMER}
    if not sums:
        out.update({"mean": None, "median": None, "min": None, "max": None, "std": None,
                    "variations": [], "histogram": [], "series": []})
        return out
    variations = [b - a for a, b in zip(sums, sums[1:])]
    bw = rules.sum_histogram_bin_width
    theo_bins = exact.sum_range_probabilities(bw, rules.total_balls, rules.drawn_balls)
    histogram = []
    for b in theo_bins:
        c = sum(1 for s in sums if b["from"] <= s <= b["to"])
        histogram.append({**b, "observed": c, "observed_frequency": c / len(sums),
                          "expected": b["probability"] * len(sums)})
    mean = statistics.fmean(sums)
    out.update({
        "mean": mean,
        "median": statistics.median(sums),
        "min": min(sums),
        "max": max(sums),
        "std": statistics.pstdev(sums) if len(sums) > 1 else 0.0,
        "mean_deviation_from_theory": mean - theo["mean"],
        "mean_z_score": ((mean - theo["mean"]) / (theo["std"] / math.sqrt(len(sums)))) if sums else None,
        "variations": {
            "mean_abs": statistics.fmean([abs(v) for v in variations]) if variations else None,
            "max_up": max(variations) if variations else None,
            "max_down": min(variations) if variations else None,
        },
        "histogram": histogram,
        "series": [{"game_id": d["game_id"], "drawn_at": d["drawn_at"], "total": d["total"]} for d in draws],
    })
    return out


def threshold_analysis(draws: Sequence[dict], rules, extra_under: Iterable[float] = (),
                       extra_over: Iterable[float] = ()) -> dict:
    sums = [d["total"] for d in draws]
    n = len(sums)
    rows = []
    for kind, thresholds in (("under", list(rules.under_thresholds) + list(extra_under)),
                             ("over", list(rules.over_thresholds) + list(extra_over))):
        for t in thresholds:
            if kind == "under":
                p = exact.prob_sum_under(t, rules.total_balls, rules.drawn_balls)
                hits = sum(1 for s in sums if s < t)
                label = f"Moins de {t:g}"
            else:
                p = exact.prob_sum_over(t, rules.total_balls, rules.drawn_balls)
                hits = sum(1 for s in sums if s > t)
                label = f"Plus de {t:g}"
            freq = hits / n if n else None
            z = _z_score(hits, n, p)
            rows.append({
                "market": label, "kind": kind, "threshold": t,
                "theoretical_probability": p,
                "observed_frequency": freq,
                "hits": hits, "misses": n - hits,
                "gap": (freq - p) if freq is not None else None,
                "z_score": z,
                "p_value": _two_sided_p(z),
            })
    return {"count": n, "rows": rows, "disclaimer": DISCLAIMER}


# --------------------------------------------------------------------------- #
# Numéros
# --------------------------------------------------------------------------- #
def number_analysis(draws: Sequence[dict], rules, windows: Iterable[int] = (20, 50, 100)) -> dict:
    N, k = rules.total_balls, rules.drawn_balls
    n = len(draws)
    p = exact.prob_number_drawn(N, k)
    counts = {x: 0 for x in range(1, N + 1)}
    last_index: dict[int, int] = {}
    last_game: dict[int, dict] = {}
    for i, d in enumerate(draws):
        for x in d["numbers"]:
            counts[x] += 1
            last_index[x] = i
            last_game[x] = d
    win_counts = {}
    for w in windows:
        sub = window(draws, w)
        wc = {x: 0 for x in range(1, N + 1)}
        for d in sub:
            for x in d["numbers"]:
                wc[x] += 1
        win_counts[w] = (len(sub), wc)

    numbers = []
    for x in range(1, N + 1):
        z = _z_score(counts[x], n, p)
        numbers.append({
            "number": x,
            "color": rules.color_of(x),
            "parity": "pair" if x % 2 == 0 else "impair",
            "hits": counts[x],
            "frequency": counts[x] / n if n else None,
            "theoretical_probability": p,
            "expected_hits": n * p,
            "z_score": z,
            "last_game_id": last_game[x]["game_id"] if x in last_game else None,
            "last_drawn_at": last_game[x]["drawn_at"] if x in last_game else None,
            "draws_since_last": (n - 1 - last_index[x]) if x in last_index else None,
            "windows": {str(w): {"draws": wn, "hits": wc[x], "frequency": (wc[x] / wn) if wn else None}
                        for w, (wn, wc) in win_counts.items()},
        })
    # Test d'uniformité : khi-deux corrigé pour un tirage sans remise.
    # Sous H0, X * (N-1)/(N-k) suit approximativement un khi-deux à N-1 ddl.
    chi2 = None
    if n:
        e = n * p
        raw = sum((counts[x] - e) ** 2 / e for x in counts)
        chi2 = {
            "statistic": raw * (N - 1) / (N - k),
            "df": N - 1,
            "p_value": _chi2_sf(raw * (N - 1) / (N - k), N - 1),
            "interpretation": "p > 0.05 : aucune preuve d'écart à l'uniformité",
        }
    return {"count": n, "numbers": numbers, "uniformity_test": chi2, "disclaimer": DISCLAIMER}


# --------------------------------------------------------------------------- #
# Pair / impair
# --------------------------------------------------------------------------- #
def parity_analysis(draws: Sequence[dict], rules) -> dict:
    N, k = rules.total_balls, rules.drawn_balls
    theo = exact.parity_distribution(N, k)
    n = len(draws)
    obs = {e: 0 for e in range(k + 1)}
    for d in draws:
        obs[sum(1 for x in d["numbers"] if x % 2 == 0)] += 1
    rows = [{
        "even": e, "odd": k - e,
        "theoretical_probability": theo[e],
        "hits": obs[e],
        "observed_frequency": obs[e] / n if n else None,
        "gap": (obs[e] / n - theo[e]) if n else None,
    } for e in range(k + 1)]
    total_even = sum(e * obs[e] for e in obs)
    return {
        "count": n, "rows": rows,
        "mean_even": total_even / n if n else None,
        "theoretical_mean_even": k * (N // 2) / N,
        "disclaimer": DISCLAIMER,
    }


# --------------------------------------------------------------------------- #
# Couleurs
# --------------------------------------------------------------------------- #
def color_analysis(draws: Sequence[dict], rules) -> dict:
    if not rules.colors_enabled:
        return {
            "enabled": False,
            "message": ("Répartition des couleurs non configurée. Recopiez-la depuis les règles officielles "
                        "du jeu dans config/game_rules.json (voir docs/CONFIGURATION.md)."),
        }
    N, k = rules.total_balls, rules.drawn_balls
    n = len(draws)
    out = {"enabled": True, "verified": rules.colors_verified, "count": n, "colors": {}, "disclaimer": DISCLAIMER}
    for name, nums in rules.colors.items():
        s = set(nums)
        per_draw_count = [sum(1 for x in d["numbers"] if x in s) for d in draws]
        per_draw_sum = [sum(x for x in d["numbers"] if x in s) for d in draws]
        theo_count = exact.color_count_distribution(len(nums), N, k)
        count_rows = [{
            "count": j, "theoretical_probability": pj,
            "hits": per_draw_count.count(j),
            "observed_frequency": per_draw_count.count(j) / n if n else None,
        } for j, pj in theo_count.items()]
        over_rows = []
        for t in rules.color_sum_thresholds:
            p = exact.prob_color_sum_over(nums, t, N, k)
            hits = sum(1 for v in per_draw_sum if v > t)
            over_rows.append({"market": f"Somme {name} > {t:g}", "threshold": t,
                              "theoretical_probability": p, "hits": hits,
                              "observed_frequency": hits / n if n else None,
                              "z_score": _z_score(hits, n, p)})
        theo_sum = exact.color_sum_distribution(nums, N, k)
        out["colors"][name] = {
            "balls": nums,
            "size": len(nums),
            "total_hits": sum(per_draw_count),
            "mean_count": statistics.fmean(per_draw_count) if n else None,
            "expected_count": k * len(nums) / N,
            "mean_sum": statistics.fmean(per_draw_sum) if n else None,
            "expected_sum": sum(v * p for v, p in theo_sum.items()),
            "count_distribution": count_rows,
            "sum_over": over_rows,
        }
    return out


# --------------------------------------------------------------------------- #
# Écarts inhabituels (pour les alertes)
# --------------------------------------------------------------------------- #
def unusual_deviations(draws: Sequence[dict], rules, z_limit: float = 3.5) -> list[dict]:
    """Liste les marchés de seuil dont l'écart observé dépasse ``z_limit`` écarts-types.

    Un tel écart sur un historique long peut indiquer une erreur de collecte
    (données mal lues, doublons) plus probablement qu'une anomalie du jeu.
    """
    if len(draws) < 50:
        return []
    res = threshold_analysis(draws, rules)
    return [r for r in res["rows"] if r["z_score"] is not None and abs(r["z_score"]) >= z_limit]
