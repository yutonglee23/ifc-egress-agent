"""Small helpers so both rules build findings in exactly the contract's shape."""

from __future__ import annotations

from typing import Any

SEVERITY_ORDER = {"fail": 0, "data_issue": 1, "warning": 2, "pass": 3}


def finding(rule_id: str, severity: str, *, ifc_type: str, global_id: str, name: str | None,
            storey_id: str | None, message: str, measured: tuple[float | None, str] | None = None,
            required: tuple[float, str, str] | None = None, fix_hint: str | None = None,
            geometry: dict[str, Any] | None = None,
            related_elements: list[dict[str, str | None]] | None = None) -> dict[str, Any]:
    return {
        "id": "",  # numbered once all rules have run
        "rule_id": rule_id,
        "severity": severity,
        "element": {"ifc_type": ifc_type, "global_id": global_id, "name": name, "storey_id": storey_id},
        "measured": None if measured is None else {"value": _r(measured[0]), "unit": measured[1]},
        "required": None if required is None else {"value": required[0], "unit": required[1], "comparator": required[2]},
        "message": message,
        "fix_hint": fix_hint,
        "geometry": geometry,
        **({"related_elements": related_elements} if related_elements else {}),
    }


def worst(severities) -> str:
    sev = list(severities)
    return min(sev, key=SEVERITY_ORDER.__getitem__) if sev else "pass"


def _r(v: float | None) -> float | None:
    return None if v is None else round(float(v), 1)
