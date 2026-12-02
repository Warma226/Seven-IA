"""Analyse des cotes : probabilité implicite, marge du bookmaker, comparaison
avec la probabilité théorique.

Rappels :
* La probabilité implicite brute 1/cote INCLUT la marge du bookmaker.
* Pour retirer la marge il faut connaître toutes les issues d'un marché
  (ex. "Plus de 150,5" ET "Moins de 150,5"). On applique alors la méthode
  proportionnelle : p_juste = (1/cote) / somme(1/cotes).
* L'espérance théorique d'une mise de 1 = p_théorique * cote - 1. Elle est
  presque toujours négative : c'est la marge du jeu.
"""
from __future__ import annotations

import re
from typing import Sequence

from backend.probability import exact


def implied_probability(odd: float) -> float:
    if odd <= 1.0:
        raise ValueError("Une cote décimale doit être > 1")
    return 1.0 / odd


def overround(odds: Sequence[float]) -> float:
    """Somme des probabilités implicites (1.05 = marge de 5 %)."""
    return sum(implied_probability(o) for o in odds)


def fair_probabilities(odds: Sequence[float]) -> list[float]:
    total = overround(odds)
    return [implied_probability(o) / total for o in odds]


def expected_value(theoretical_p: float, odd: float) -> float:
    """Gain moyen théorique pour une mise de 1 (négatif = perte moyenne)."""
    return theoretical_p * odd - 1.0


_UNDER = re.compile(r"^(?:moins de|under|<)\s*([0-9]+(?:[.,][0-9]+)?)$", re.I)
_OVER = re.compile(r"^(?:plus de|over|>)\s*([0-9]+(?:[.,][0-9]+)?)$", re.I)


def theoretical_probability_for(market: str, selection: str, rules) -> float | None:
    """Associe une sélection à sa probabilité théorique quand c'est possible.

    Marchés reconnus :
      * market "total" / "somme" : sélections "Plus de X" / "Moins de X"
      * market "pair_impair" : sélections "plus de pairs" / "plus d'impairs"
      * market "numero" : sélection = un numéro (probabilité qu'il sorte)
    Retourne None si le marché n'est pas encore modélisé (le module reste
    extensible : ajouter une règle ici après vérification des règles officielles).
    """
    N, k = rules.total_balls, rules.drawn_balls
    m = market.strip().lower()
    sel = selection.strip()
    if m in {"total", "somme", "sum", "somme des numéros"}:
        if (g := _UNDER.match(sel)):
            return exact.prob_sum_under(float(g.group(1).replace(",", ".")), N, k)
        if (g := _OVER.match(sel)):
            return exact.prob_sum_over(float(g.group(1).replace(",", ".")), N, k)
    if m in {"pair_impair", "pair/impair", "even_odd"}:
        s = sel.lower()
        p_even_more = exact.prob_more_even_than_odd(N, k)
        if "pair" in s and "impair" not in s:
            return p_even_more
        if "impair" in s:
            return 1 - p_even_more  # k impair => pas d'égalité possible
    if m in {"numero", "numéro", "number"}:
        if sel.isdigit() and 1 <= int(sel) <= N:
            return exact.prob_number_drawn(N, k)
    return None


def compare_market(market: str, selections: Sequence[dict], rules) -> dict:
    """``selections`` : liste de {"selection": str, "odd": float}."""
    odds = [float(s["odd"]) for s in selections]
    complete = len(odds) >= 2
    fair = fair_probabilities(odds) if complete else [None] * len(odds)
    rows = []
    for s, f in zip(selections, fair):
        odd = float(s["odd"])
        p_theo = theoretical_probability_for(market, s["selection"], rules)
        rows.append({
            "market": market,
            "selection": s["selection"],
            "odd": odd,
            "implied_probability_raw": implied_probability(odd),
            "implied_probability_fair": f,
            "theoretical_probability": p_theo,
            "gap_raw": (p_theo - implied_probability(odd)) if p_theo is not None else None,
            "expected_value_per_unit": expected_value(p_theo, odd) if p_theo is not None else None,
        })
    return {
        "market": market,
        "overround": overround(odds) if complete else None,
        "margin_percent": (overround(odds) - 1) * 100 if complete else None,
        "note": ("Marge calculée sur les sélections fournies ; elle n'est exacte que si "
                 "elles couvrent toutes les issues du marché."),
        "rows": rows,
    }
