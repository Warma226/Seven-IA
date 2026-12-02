"""Chargement et validation des règles du jeu 7Bet.

Les règles sont lues depuis ``config/game_rules.json``. Rien n'est codé en dur
concernant les couleurs : tant que l'utilisateur n'a pas recopié la répartition
officielle, l'analyse des couleurs est désactivée.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RULES_PATH = PROJECT_ROOT / "config" / "game_rules.json"


class RulesError(ValueError):
    pass


@dataclass
class GameRules:
    total_balls: int = 42
    drawn_balls: int = 7
    colors: dict[str, list[int]] = field(default_factory=dict)
    colors_verified: bool = False
    under_thresholds: list[float] = field(default_factory=lambda: [50.5, 75.5, 100.5, 125.5, 150.5, 175.5])
    over_thresholds: list[float] = field(default_factory=lambda: [125.5, 150.5, 175.5, 200.5, 225.5, 250.5])
    color_sum_thresholds: list[float] = field(default_factory=lambda: [20.5, 30.5, 40.5, 50.5, 60.5, 70.5, 80.5])
    sum_histogram_bin_width: int = 10
    analysis_windows: list[int] = field(default_factory=lambda: [20, 50, 100, 500, 1000, 0])
    expected_draw_interval_seconds: int = 300
    game_name: str = "7Bet"
    provider: str = "TVBET"

    def __post_init__(self) -> None:
        self.validate()

    # ------------------------------------------------------------------ #
    @property
    def numbers(self) -> list[int]:
        return list(range(1, self.total_balls + 1))

    @property
    def colors_enabled(self) -> bool:
        return bool(self.colors)

    def color_of(self, number: int) -> str | None:
        for name, nums in self.colors.items():
            if number in nums:
                return name
        return None

    def validate(self) -> None:
        if not (1 <= self.drawn_balls <= self.total_balls):
            raise RulesError("drawn_balls doit être compris entre 1 et total_balls")
        if self.colors:
            seen: dict[int, str] = {}
            for name, nums in self.colors.items():
                for n in nums:
                    if not (1 <= n <= self.total_balls):
                        raise RulesError(f"Couleur {name}: numéro {n} hors plage")
                    if n in seen:
                        raise RulesError(f"Numéro {n} attribué à deux couleurs ({seen[n]} et {name})")
                    seen[n] = name
            missing = set(self.numbers) - set(seen)
            if missing:
                raise RulesError(f"Numéros sans couleur : {sorted(missing)}")
        if self.sum_histogram_bin_width <= 0:
            raise RulesError("sum_histogram_bin_width doit être positif")

    def to_dict(self) -> dict:
        return {
            "game_name": self.game_name,
            "provider": self.provider,
            "total_balls": self.total_balls,
            "drawn_balls": self.drawn_balls,
            "colors": self.colors,
            "colors_verified": self.colors_verified,
            "sum_thresholds": {"under": self.under_thresholds, "over": self.over_thresholds},
            "color_sum_thresholds": self.color_sum_thresholds,
            "sum_histogram_bin_width": self.sum_histogram_bin_width,
            "analysis_windows": self.analysis_windows,
            "expected_draw_interval_seconds": self.expected_draw_interval_seconds,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "GameRules":
        thr = data.get("sum_thresholds", {})
        return cls(
            total_balls=int(data.get("total_balls", 42)),
            drawn_balls=int(data.get("drawn_balls", 7)),
            colors={str(k): sorted(int(x) for x in v) for k, v in (data.get("colors") or {}).items()},
            colors_verified=bool(data.get("colors_verified", False)),
            under_thresholds=[float(x) for x in thr.get("under", [50.5, 75.5, 100.5, 125.5, 150.5, 175.5])],
            over_thresholds=[float(x) for x in thr.get("over", [125.5, 150.5, 175.5, 200.5, 225.5, 250.5])],
            color_sum_thresholds=[float(x) for x in data.get("color_sum_thresholds", [20.5, 30.5, 40.5, 50.5, 60.5, 70.5, 80.5])],
            sum_histogram_bin_width=int(data.get("sum_histogram_bin_width", 10)),
            analysis_windows=[int(x) for x in data.get("analysis_windows", [20, 50, 100, 500, 1000, 0])],
            expected_draw_interval_seconds=int(data.get("expected_draw_interval_seconds", 300)),
            game_name=str(data.get("game_name", "7Bet")),
            provider=str(data.get("provider", "TVBET")),
        )


def load_rules(path: str | Path | None = None) -> GameRules:
    p = Path(path) if path else DEFAULT_RULES_PATH
    if not p.exists():
        return GameRules()
    with p.open(encoding="utf-8") as fh:
        return GameRules.from_dict(json.load(fh))


def save_rules(rules: GameRules, path: str | Path | None = None) -> None:
    p = Path(path) if path else DEFAULT_RULES_PATH
    rules.validate()
    data = rules.to_dict()
    data["_commentaire"] = (
        "Règles du jeu 7Bet. La répartition des couleurs doit provenir des règles officielles du fournisseur."
    )
    with p.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
