"""Run both rules on an IFC file and build the results document (contracts/results.schema.json).

CLI:  uv run python -m egress.report MODEL.ifc [-o results.json] [--rules rules.yaml]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from egress import __version__
from egress.findings import SEVERITY_ORDER, finding, worst
from egress.ifc_loader import UNASSIGNED_STOREY_ID, BuildingModel, largest_polygon, load_model
from egress.rules import door_width, travel_distance
from egress.ruleset import load_ruleset, params

SEVERITIES = ["fail", "warning", "data_issue", "pass"]
MAX_FIELD_CELLS = 60_000  # keep the JSON small enough for the browser


def _ring(geom) -> list[list[float]]:
    return [[round(x, 3), round(y, 3)] for x, y in geom.exterior.coords[:-1]]


def _polys(geom):
    if geom is None or geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if g.geom_type == "Polygon"]


def _field_json(res: travel_distance.StoreyResult) -> dict[str, Any] | None:
    if res.grid is None or res.field is None:
        return None
    g, dist = res.grid, res.field.dist
    step = int(np.ceil(np.sqrt(dist.size / MAX_FIELD_CELLS))) if dist.size > MAX_FIELD_CELLS else 1
    sub = dist[::step, ::step]
    values = [[None if np.isnan(v) else round(float(v), 1) for v in row] for row in sub]
    # Every step-th cell is kept; shift the origin so the contract's cell-centre formula lands on those cells.
    shift = 0.5 * g.cell * (1 - step)
    return {"origin": [round(g.origin[0] + shift, 3), round(g.origin[1] + shift, 3)], "cell_size": g.cell * step,
            "rows": sub.shape[0], "cols": sub.shape[1],
            "max_value": None if np.all(np.isnan(dist)) else round(float(np.nanmax(dist)), 1), "values": values}


def build_results(model: BuildingModel, ruleset: dict[str, Any]) -> dict[str, Any]:
    findings = door_width.check(model, params(ruleset, "door_width"))
    td_params = params(ruleset, "travel_distance")
    storeys_out = []
    for st in model.storeys:
        if st.global_id == UNASSIGNED_STOREY_ID:
            for rule, ifc_type, label, elements in (
                (door_width.RULE_ID, "IfcDoor", "Door", st.doors),
                (travel_distance.RULE_ID, "IfcSpace", "Space", st.spaces),
            ):
                findings.extend(finding(rule, "data_issue", ifc_type=ifc_type, global_id=el.global_id,
                                        name=el.name, storey_id=None,
                                        message=f"{label} {el.name or el.global_id} cannot be checked because it is not assigned to a storey.",
                                        fix_hint="Assign it to the correct building storey in the IFC.")
                                for el in elements)
            continue
        res = travel_distance.check_storey(st, td_params)
        findings.extend(res.findings)
        by_element: dict[str, list[str]] = {}
        for f in findings:
            by_element.setdefault(f["element"]["global_id"], []).append(f["severity"])

        spaces = []
        for s in st.spaces:
            if s.footprint is None:
                continue
            skipped, unmeasured = res.skipped.get(s.global_id), res.unmeasured.get(s.global_id)
            status = worst(by_element.get(s.global_id, []))
            if unmeasured and status == "pass":
                status = "data_issue"  # never let "nothing was measured" read as a pass
            note = f"Not checked: {skipped}" if skipped else f"Not measured: {unmeasured}" if unmeasured else None
            spaces.append({"id": s.global_id, "name": s.name, "long_name": s.long_name,
                           "polygon": _ring(largest_polygon(s.footprint)),
                           "area_m2": round(s.area_m2, 2) if s.area_m2 else None,
                           "max_travel_m": res.max_travel.get(s.global_id),
                           "status": status, "checked": note is None, "note": note})
        doors = [{"id": d.global_id, "name": d.name, "position": [round(v, 3) for v in d.position],
                  "line": [[round(x, 3), round(y, 3)] for x, y in d.line] if d.line else None,
                  "width_mm": None if d.width_mm is None else round(d.width_mm, 1),
                  "is_exit": d.is_exit, "exit_reason": d.exit_reason,
                  "status": worst(by_element.get(d.global_id, []))}
                 for d in st.doors if d.position]
        walls = []
        for w in st.walls:
            passage = travel_distance.wall_passages(w, st, td_params)
            footprint = w.footprint.difference(passage) if passage is not None else w.footprint
            for i, poly in enumerate(_polys(footprint)):
                walls.append({"id": w.global_id if i == 0 else f"{w.global_id}#{i}", "name": w.name,
                              "polygon": _ring(poly.simplify(0.005))})
        geoms = [s.footprint for s in st.spaces if s.footprint is not None] + [w.footprint for w in st.walls if w.footprint is not None]
        if geoms:
            b = np.array([g.bounds for g in geoms])
            bounds = [float(b[:, 0].min()), float(b[:, 1].min()), float(b[:, 2].max()), float(b[:, 3].max())]
        else:
            bounds = [0.0, 0.0, 1.0, 1.0]
        storeys_out.append({"id": st.global_id, "name": st.name, "elevation": st.elevation,
                            "bounds": [round(v, 3) for v in bounds], "spaces": spaces, "doors": doors,
                            "walls": walls, "distance_field": _field_json(res)})

    findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], f["rule_id"], f["element"]["name"] or ""))
    for i, f in enumerate(findings, 1):
        f["id"] = f"F{i:03d}"
    rule_ids = [r["id"] for r in ruleset["rules"]]
    return {
        "schema_version": "1.0",
        "model": {"file_name": model.file_name, "ifc_schema": model.ifc_schema, "project_name": model.project_name,
                  "checked_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                  "tool_version": __version__, "element_counts": model.element_counts,
                  **({"warnings": model.load_warnings} if model.load_warnings else {})},
        "ruleset": ruleset,
        "summary": {"by_severity": {s: sum(f["severity"] == s for f in findings) for s in SEVERITIES},
                    "by_rule": {rid: {s: sum(f["severity"] == s and f["rule_id"] == rid for f in findings) for s in SEVERITIES}
                                for rid in rule_ids}},
        "storeys": storeys_out,
        "findings": findings,
    }


def check_file(path: str | Path, rules_path: str | Path | None = None) -> dict[str, Any]:
    return build_results(load_model(path), load_ruleset(rules_path))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check exit-door width and travel distance in an IFC model.")
    ap.add_argument("model", help="path to an .ifc file")
    ap.add_argument("-o", "--out", help="write the results JSON here")
    ap.add_argument("--rules", help="rules YAML (default: rules.yaml in the repo)")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # e.g. a GBK Windows console cannot print "m²"
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    results = check_file(a.model, a.rules)
    if a.out:
        Path(a.out).write_text(json.dumps(results, indent=1), encoding="utf-8")
    s = results["summary"]["by_severity"]
    print(f"{results['model']['file_name']}: {s['fail']} fail, {s['warning']} warning, {s['data_issue']} data issue, {s['pass']} pass"
          + ("" if results["ruleset"]["verified"] else "  (thresholds NOT verified)"))
    for f in results["findings"]:
        if f["severity"] != "pass":
            print(f"  [{f['severity']:>10}] {f['rule_id']:<15} {f['message']}")
    # 0 = checked and passed, 1 = something fails, 2 = no fails but the check is incomplete (data issues)
    return 1 if s["fail"] else 2 if s["data_issue"] else 0


if __name__ == "__main__":
    sys.exit(main())
