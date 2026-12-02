"""Vérification mathématique du moteur probabiliste exact."""
import itertools
import random
from math import comb

import pytest

from backend.game.rules import GameRules
from backend.probability import exact


def brute_force_sums(N, k):
    out = {}
    for c in itertools.combinations(range(1, N + 1), k):
        out[sum(c)] = out.get(sum(c), 0) + 1
    return out


def test_combinations_7_of_42():
    assert exact.total_combinations(42, 7) == 26_978_328
    assert sum(exact.sum_distribution_counts(42, 7).values()) == 26_978_328


def test_sum_bounds_and_mean():
    m = exact.sum_moments(42, 7)
    assert m["min"] == 28 and m["max"] == 273
    assert m["mean"] == pytest.approx(150.5)
    # Var = k (N-k)(N+1)/12 pour un tirage sans remise
    assert m["variance"] == pytest.approx(7 * 35 * 43 / 12)


@pytest.mark.parametrize("N,k", [(10, 3), (12, 4), (15, 5), (20, 7)])
def test_dp_matches_brute_force(N, k):
    assert exact.sum_distribution_counts(N, k) == brute_force_sums(N, k)


def test_distribution_symmetry():
    c = exact.sum_distribution_counts(42, 7)
    for s, v in c.items():
        assert c[301 - s] == v  # symétrie autour de 150,5 (28 + 273 = 301)


def test_thresholds_complementary_and_symmetric():
    assert exact.prob_sum_over(150.5) == pytest.approx(0.5)
    assert exact.prob_sum_under(150.5) == pytest.approx(0.5)
    for t in (50.5, 75.5, 100.5, 125.5, 175.5, 200.5, 225.5, 250.5):
        assert exact.prob_sum_under(t) + exact.prob_sum_over(t) == pytest.approx(1.0)
    assert exact.prob_sum_under(100.5) == pytest.approx(exact.prob_sum_over(200.5))
    assert exact.prob_sum_under(50.5) < 1e-3
    assert exact.prob_sum_under(28) == 0 and exact.prob_sum_under(29) == pytest.approx(1 / 26_978_328)


def test_parity():
    d = exact.parity_distribution(42, 7)
    assert sum(d.values()) == pytest.approx(1)
    assert d[0] == pytest.approx(comb(21, 7) / comb(42, 7))
    assert exact.prob_more_even_than_odd() == pytest.approx(0.5)


def test_number_and_matches():
    assert exact.prob_number_drawn() == pytest.approx(1 / 6)
    assert sum(exact.prob_matches(5, m) for m in range(6)) == pytest.approx(1)
    assert exact.prob_all_numbers_drawn(7) == pytest.approx(1 / 26_978_328)


def test_color_sum_distribution_brute_force():
    N, k = 12, 4
    group = [2, 5, 7, 11]
    expected = {}
    for c in itertools.combinations(range(1, N + 1), k):
        s = sum(x for x in c if x in group)
        expected[s] = expected.get(s, 0) + 1
    got = exact.color_sum_distribution(group, N, k)
    total = comb(N, k)
    assert set(got) == set(expected)
    for s, c in expected.items():
        assert got[s] == pytest.approx(c / total)


def test_color_count_distribution():
    d = exact.color_count_distribution(7, 42, 7)
    assert sum(d.values()) == pytest.approx(1)
    assert sum(j * p for j, p in d.items()) == pytest.approx(7 * 7 / 42)


def test_monte_carlo_agreement():
    rng = random.Random(1)
    n = 40_000
    hits = sum(1 for _ in range(n) if sum(rng.sample(range(1, 43), 7)) > 175.5)
    p = exact.prob_sum_over(175.5)
    assert abs(hits / n - p) < 4 * (p * (1 - p) / n) ** 0.5


def test_summary_with_colors():
    rules = GameRules(colors={f"c{i}": list(range(7 * i + 1, 7 * i + 8)) for i in range(6)})
    s = exact.theoretical_summary(rules)
    assert s["colors"]["c0"]["expected_count"] == pytest.approx(7 * 7 / 42)
    assert s["thresholds"]["over"][1]["probability"] == pytest.approx(0.5)


def test_official_color_markets_match_published_values():
    """Valeurs publiées par Wizard of Odds pour 7Bet (pairs = bleues, impairs = noires)."""
    blue, black = list(range(2, 43, 2)), list(range(1, 43, 2))
    assert exact.prob_color_sum_over(blue, 73.5) == pytest.approx(0.529, abs=5e-4)
    assert exact.prob_color_sum_over(black, 73.5) == pytest.approx(0.482, abs=5e-4)
    assert exact.color_count_distribution(21)[3] == pytest.approx(0.295, abs=5e-4)
    assert exact.color_count_distribution(21)[0] == pytest.approx(0.0043, abs=5e-5)
    assert exact.prob_sum_under(50.5) == pytest.approx(0.0001, abs=1e-5)
