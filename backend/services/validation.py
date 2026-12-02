"""Validation et normalisation des tirages entrants, quelle que soit la source."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

VALID_SOURCES = {"live", "import", "manual", "simulation"}


class DrawValidationError(ValueError):
    pass


@dataclass
class Draw:
    game_id: str
    drawn_at: str            # ISO 8601 UTC
    numbers: list[int]       # dans l'ordre de sortie si connu
    source: str
    total: int = 0
    even_count: int = 0
    raw: str | None = None
    extra: dict = field(default_factory=dict)

    @property
    def sorted_numbers(self) -> list[int]:
        return sorted(self.numbers)


def parse_numbers(value) -> list[int]:
    if isinstance(value, (list, tuple)):
        items = value
    elif isinstance(value, str):
        items = [x for x in re.split(r"[\s,;\-|/]+", value.strip()) if x]
    else:
        raise DrawValidationError(f"Format de numéros non reconnu : {value!r}")
    try:
        return [int(x) for x in items]
    except (TypeError, ValueError) as exc:
        raise DrawValidationError(f"Numéro non entier dans {value!r}") from exc


def normalize_datetime(value) -> str:
    if value is None or value == "":
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    if isinstance(value, (int, float)):
        ts = value / 1000 if value > 1e11 else value  # millisecondes ou secondes
        return datetime.fromtimestamp(ts, tz=timezone.utc).replace(microsecond=0).isoformat()
    if isinstance(value, datetime):
        dt = value
    else:
        s = str(value).strip().replace("Z", "+00:00")
        dt = None
        for fmt in (None, "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M",
                    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                dt = datetime.fromisoformat(s) if fmt is None else datetime.strptime(s, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            raise DrawValidationError(f"Date illisible : {value!r}")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def synthetic_game_id(drawn_at: str, numbers: list[int]) -> str:
    h = hashlib.sha1(f"{drawn_at}|{','.join(map(str, sorted(numbers)))}".encode()).hexdigest()[:12]
    return f"auto-{h}"


def validate_draw(*, numbers, source: str, rules, game_id=None, drawn_at=None,
                  declared_total=None, raw: str | None = None, extra: dict | None = None) -> Draw:
    if source not in VALID_SOURCES:
        raise DrawValidationError(f"Source inconnue : {source}")
    nums = parse_numbers(numbers)
    k, N = rules.drawn_balls, rules.total_balls
    if len(nums) != k:
        raise DrawValidationError(f"{len(nums)} numéros reçus, {k} attendus")
    if len(set(nums)) != k:
        raise DrawValidationError(f"Numéros en double : {nums}")
    bad = [x for x in nums if not 1 <= x <= N]
    if bad:
        raise DrawValidationError(f"Numéros hors plage 1-{N} : {bad}")
    total = sum(nums)
    if declared_total not in (None, ""):
        try:
            if int(declared_total) != total:
                raise DrawValidationError(
                    f"Somme déclarée {declared_total} ≠ somme calculée {total} pour {nums}")
        except (TypeError, ValueError) as exc:
            raise DrawValidationError(f"Somme déclarée illisible : {declared_total!r}") from exc
    when = normalize_datetime(drawn_at)
    gid = str(game_id).strip() if game_id not in (None, "") else synthetic_game_id(when, nums)
    if len(gid) > 120:
        raise DrawValidationError("Identifiant de partie trop long")
    return Draw(game_id=gid, drawn_at=when, numbers=nums, source=source, total=total,
                even_count=sum(1 for x in nums if x % 2 == 0), raw=raw, extra=extra or {})
