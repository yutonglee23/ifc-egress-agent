"""Load rules.yaml into the shape the results contract expects."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

DEFAULT_RULES = Path(__file__).resolve().parent.parent / "rules.yaml"


def load_ruleset(path: str | Path | None = None) -> dict[str, Any]:
    data = yaml.safe_load(Path(path or DEFAULT_RULES).read_text(encoding="utf-8"))
    rules = []
    for rule_id, r in data["rules"].items():
        rules.append({
            "id": rule_id,
            "title": r["title"],
            "description": " ".join(r.get("description", "").split()),
            "parameters": r["parameters"],
            "citation": r["citation"],
            "assumptions": r.get("assumptions", []),
        })
    return {"id": data["id"], "name": data["name"], "verified": bool(data.get("verified", False)), "rules": rules}


def params(ruleset: dict[str, Any], rule_id: str) -> dict[str, Any]:
    return next(r["parameters"] for r in ruleset["rules"] if r["id"] == rule_id)
