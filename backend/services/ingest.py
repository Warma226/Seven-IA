"""Point d'entrée unique pour enregistrer des tirages : direct, import CSV ou saisie manuelle."""
from __future__ import annotations

import csv
import io
import json

from backend.services.validation import DrawValidationError, validate_draw


def ingest_one(db, rules, source: str, fields: dict) -> dict:
    """Valide puis enregistre un tirage.

    Retourne {"status": "inserted"|"duplicate"|"invalid", "draw"?: dict, "error"?: str}.
    """
    try:
        d = validate_draw(
            numbers=fields.get("numbers"),
            source=source,
            rules=rules,
            game_id=fields.get("game_id"),
            drawn_at=fields.get("drawn_at"),
            declared_total=fields.get("total"),
            raw=json.dumps(fields, ensure_ascii=False, default=str)[:4000],
        )
    except DrawValidationError as exc:
        return {"status": "invalid", "error": str(exc), "input": fields}
    inserted = db.insert_draw(d)
    draw = {"game_id": d.game_id, "drawn_at": d.drawn_at, "numbers": d.numbers,
            "numbers_sorted": d.sorted_numbers, "total": d.total, "even_count": d.even_count,
            "source": d.source}
    return {"status": "inserted" if inserted else "duplicate", "draw": draw}


def parse_csv(text: str) -> list[dict]:
    """Accepte deux formats (séparateur ; ou , détecté automatiquement) :

    1. colonnes ``game_id, drawn_at, n1, n2, n3, n4, n5, n6, n7`` (+ ``total`` optionnel)
    2. colonnes ``game_id, drawn_at, numbers`` avec numbers = "3-12-18-25-30-33-41"
    L'en-tête est obligatoire. ``game_id`` et ``drawn_at`` sont facultatifs.
    """
    text = text.lstrip("﻿")
    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
    except csv.Error:
        class _Fallback(csv.excel):
            delimiter = ";" if sample.count(";") > sample.count(",") else ","
        dialect = _Fallback
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    rows = []
    for row in reader:
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        if not any(r.values()):
            continue
        if r.get("numbers") or r.get("numeros") or r.get("numéros"):
            numbers = r.get("numbers") or r.get("numeros") or r.get("numéros")
        else:
            numbers = [r[f"n{i}"] for i in range(1, 8) if r.get(f"n{i}")]
        rows.append({
            "game_id": r.get("game_id") or r.get("partie") or r.get("id") or None,
            "drawn_at": r.get("drawn_at") or r.get("date") or r.get("heure") or None,
            "numbers": numbers,
            "total": r.get("total") or r.get("somme") or None,
        })
    return rows


def import_csv(db, rules, text: str) -> dict:
    rows = parse_csv(text)
    report = {"rows": len(rows), "inserted": 0, "duplicates": 0, "invalid": 0, "errors": []}
    for i, fields in enumerate(rows, start=2):  # ligne 1 = en-tête
        res = ingest_one(db, rules, "import", fields)
        if res["status"] == "inserted":
            report["inserted"] += 1
        elif res["status"] == "duplicate":
            report["duplicates"] += 1
        else:
            report["invalid"] += 1
            if len(report["errors"]) < 50:
                report["errors"].append({"line": i, "error": res["error"]})
    return report


def export_csv(draws: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["game_id", "drawn_at", "n1", "n2", "n3", "n4", "n5", "n6", "n7", "total", "pairs", "source"])
    for d in draws:
        w.writerow([d["game_id"], d["drawn_at"], *d["numbers"], d["total"], d["even_count"], d["source"]])
    return buf.getvalue()
