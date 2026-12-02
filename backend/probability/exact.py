"""Moteur probabiliste EXACT pour un tirage de k boules distinctes parmi N.

Toutes les distributions sont obtenues par dénombrement exact (programmation
dynamique sur les sous-ensembles), en entiers Python : aucune approximation
normale n'est utilisée. Les résultats sont mis en cache car ils ne dépendent
que des règles du jeu.

Pour 7Bet : N = 42, k = 7, C(42, 7) = 26 978 328 combinaisons.
"""
from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
from math import comb


# --------------------------------------------------------------------------- #
# Dénombrement de base
# --------------------------------------------------------------------------- #
def subset_counts_by_size_and_sum(numbers: tuple[int, ...], max_size: int) -> list[dict[int, int]]:
    """Retourne ``table[j][s]`` = nombre de sous-ensembles de ``numbers`` de taille j et de somme s.

    j varie de 0 à ``max_size``. Complexité O(len(numbers) * max_size * somme_max).
    """
    table: list[dict[int, int]] = [dict() for _ in range(max_size + 1)]
    table[0][0] = 1
    for x in numbers:
        # parcours descendant pour ne pas réutiliser x dans le même sous-ensemble
        for j in range(min(max_size, len(numbers)), 0, -1):
            prev = table[j - 1]
            if not prev:
                continue
            cur = table[j]
            for s, c in prev.items():
                cur[s + x] = cur.get(s + x, 0) + c
    return table


@lru_cache(maxsize=32)
def sum_distribution_counts(total_balls: int = 42, drawn: int = 7) -> dict[int, int]:
    """Nombre de combinaisons donnant chaque somme possible."""
    table = subset_counts_by_size_and_sum(tuple(range(1, total_balls + 1)), drawn)
    return dict(sorted(table[drawn].items()))


def total_combinations(total_balls: int = 42, drawn: int = 7) -> int:
    return comb(total_balls, drawn)


def sum_distribution(total_balls: int = 42, drawn: int = 7) -> dict[int, float]:
    total = total_combinations(total_balls, drawn)
    return {s: c / total for s, c in sum_distribution_counts(total_balls, drawn).items()}


def sum_moments(total_balls: int = 42, drawn: int = 7) -> dict[str, float]:
    """Moyenne, variance et écart-type exacts de la somme.

    Formules fermées (tirage sans remise) vérifiées par les tests contre la DP :
      E[S]   = k (N+1) / 2
      Var[S] = k (N - k) (N + 1) / 12
    """
    counts = sum_distribution_counts(total_balls, drawn)
    total = total_combinations(total_balls, drawn)
    mean = Fraction(sum(s * c for s, c in counts.items()), total)
    var = Fraction(sum((s - mean) ** 2 * c for s, c in counts.items()), total)
    return {
        "min": min(counts),
        "max": max(counts),
        "mean": float(mean),
        "variance": float(var),
        "std": float(var) ** 0.5,
        "mode": max(counts, key=counts.get),
        "combinations": total,
    }


def prob_sum_under(threshold: float, total_balls: int = 42, drawn: int = 7) -> float:
    """P(somme < seuil)."""
    counts = sum_distribution_counts(total_balls, drawn)
    return sum(c for s, c in counts.items() if s < threshold) / total_combinations(total_balls, drawn)


def prob_sum_over(threshold: float, total_balls: int = 42, drawn: int = 7) -> float:
    """P(somme > seuil)."""
    counts = sum_distribution_counts(total_balls, drawn)
    return sum(c for s, c in counts.items() if s > threshold) / total_combinations(total_balls, drawn)


def prob_sum_between(low: float, high: float, total_balls: int = 42, drawn: int = 7) -> float:
    """P(low <= somme <= high)."""
    counts = sum_distribution_counts(total_balls, drawn)
    return sum(c for s, c in counts.items() if low <= s <= high) / total_combinations(total_balls, drawn)


def sum_range_probabilities(bin_width: int, total_balls: int = 42, drawn: int = 7) -> list[dict]:
    """Probabilité théorique par intervalle de sommes [a, a + bin_width - 1]."""
    counts = sum_distribution_counts(total_balls, drawn)
    total = total_combinations(total_balls, drawn)
    lo, hi = min(counts), max(counts)
    out = []
    start = (lo // bin_width) * bin_width
    while start <= hi:
        end = start + bin_width - 1
        c = sum(v for s, v in counts.items() if start <= s <= end)
        out.append({"from": start, "to": end, "probability": c / total})
        start += bin_width
    return out


# --------------------------------------------------------------------------- #
# Numéros, pair / impair
# --------------------------------------------------------------------------- #
def prob_number_drawn(total_balls: int = 42, drawn: int = 7) -> float:
    """Probabilité qu'un numéro donné sorte dans un tirage : k / N."""
    return drawn / total_balls


def prob_all_numbers_drawn(chosen: int, total_balls: int = 42, drawn: int = 7) -> float:
    """Probabilité que ``chosen`` numéros choisis sortent tous."""
    if chosen > drawn:
        return 0.0
    return comb(total_balls - chosen, drawn - chosen) / comb(total_balls, drawn)


def prob_matches(chosen: int, matches: int, total_balls: int = 42, drawn: int = 7) -> float:
    """Loi hypergéométrique : exactement ``matches`` numéros trouvés parmi ``chosen`` choisis."""
    if matches > chosen or matches > drawn:
        return 0.0
    return comb(chosen, matches) * comb(total_balls - chosen, drawn - matches) / comb(total_balls, drawn)


def parity_distribution(total_balls: int = 42, drawn: int = 7) -> dict[int, float]:
    """P(nombre de numéros pairs = e) pour e = 0..k (hypergéométrique)."""
    evens = total_balls // 2
    odds = total_balls - evens
    total = comb(total_balls, drawn)
    return {e: comb(evens, e) * comb(odds, drawn - e) / total for e in range(drawn + 1)}


def prob_more_even_than_odd(total_balls: int = 42, drawn: int = 7) -> float:
    dist = parity_distribution(total_balls, drawn)
    return sum(p for e, p in dist.items() if e > drawn - e)


# --------------------------------------------------------------------------- #
# Couleurs
# --------------------------------------------------------------------------- #
def color_count_distribution(group_size: int, total_balls: int = 42, drawn: int = 7) -> dict[int, float]:
    """P(nombre de boules d'une couleur = j) pour une couleur de ``group_size`` boules."""
    total = comb(total_balls, drawn)
    return {
        j: comb(group_size, j) * comb(total_balls - group_size, drawn - j) / total
        for j in range(0, min(group_size, drawn) + 1)
    }


@lru_cache(maxsize=64)
def _color_sum_counts(group: tuple[int, ...], total_balls: int, drawn: int) -> dict[int, int]:
    table = subset_counts_by_size_and_sum(group, drawn)
    rest = total_balls - len(group)
    out: dict[int, int] = {}
    for j in range(0, min(len(group), drawn) + 1):
        ways_rest = comb(rest, drawn - j)
        if ways_rest == 0:
            continue
        for s, c in table[j].items():
            out[s] = out.get(s, 0) + c * ways_rest
    return dict(sorted(out.items()))


def color_sum_distribution(group: list[int], total_balls: int = 42, drawn: int = 7) -> dict[int, float]:
    """Distribution exacte de la somme des numéros tirés appartenant à une couleur.

    Une somme de 0 signifie qu'aucune boule de cette couleur n'est sortie.
    """
    total = comb(total_balls, drawn)
    return {s: c / total for s, c in _color_sum_counts(tuple(sorted(group)), total_balls, drawn).items()}


def prob_color_sum_over(group: list[int], threshold: float, total_balls: int = 42, drawn: int = 7) -> float:
    return sum(p for s, p in color_sum_distribution(group, total_balls, drawn).items() if s > threshold)


def prob_color_sum_under(group: list[int], threshold: float, total_balls: int = 42, drawn: int = 7) -> float:
    return sum(p for s, p in color_sum_distribution(group, total_balls, drawn).items() if s < threshold)


# --------------------------------------------------------------------------- #
# Résumé
# --------------------------------------------------------------------------- #
def theoretical_summary(rules) -> dict:
    """Résumé de toutes les probabilités théoriques utiles au tableau de bord."""
    N, k = rules.total_balls, rules.drawn_balls
    out = {
        "nature": "probabilité mathématique exacte (dénombrement des combinaisons)",
        "sum": sum_moments(N, k),
        "thresholds": {
            "under": [{"threshold": t, "probability": prob_sum_under(t, N, k)} for t in rules.under_thresholds],
            "over": [{"threshold": t, "probability": prob_sum_over(t, N, k)} for t in rules.over_thresholds],
        },
        "number_drawn": prob_number_drawn(N, k),
        "parity": parity_distribution(N, k),
        "colors": None,
    }
    if rules.colors_enabled:
        colors = {}
        for name, nums in rules.colors.items():
            dist = color_sum_distribution(nums, N, k)
            mean = sum(s * p for s, p in dist.items())
            colors[name] = {
                "balls": nums,
                "count_distribution": color_count_distribution(len(nums), N, k),
                "expected_count": k * len(nums) / N,
                "expected_sum": mean,
                "sum_over": [{"threshold": t, "probability": prob_color_sum_over(nums, t, N, k)}
                             for t in rules.color_sum_thresholds],
            }
        out["colors"] = colors
    return out
