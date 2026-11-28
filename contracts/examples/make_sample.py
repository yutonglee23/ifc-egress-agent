"""Generate contracts/examples/sample_results.json.

Illustrative data only: a hand-drawn single-storey office (6 spaces, 7 doors) with
placeholder thresholds, so the web front end can be built before the real checker
exists. The real pipeline (egress/) replaces this with output computed from IFC.

Run:  uv run python contracts/examples/make_sample.py
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, box

from egress.distance import geodesic_distance

HERE = Path(__file__).parent
CELL = 0.25  # m
MIN_EXIT_WIDTH_MM = 850  # placeholder
MAX_TRAVEL_M = 20.0  # placeholder, chosen so the sample has both passing and failing rooms
WALL_T = 0.2

# Wall centre lines: (x1, y1, x2, y2)
WALL_LINES = {
    "W-S": (0, 0, 24, 0), "W-N": (0, 12, 24, 12), "W-W": (0, 0, 0, 12), "W-E": (24, 0, 24, 12),
    "W-C1": (0, 5, 24, 5), "W-C2": (0, 7, 24, 7),
    "W-P1": (8, 0, 8, 5), "W-P2": (16, 0, 16, 5), "W-P3": (12, 7, 12, 12),
}
SPACES = [  # id, name, long name, interior rectangle
    ("SP-101", "101", "Open Office A", (0.1, 0.1, 7.9, 4.9)),
    ("SP-102", "102", "Open Office B", (8.1, 0.1, 15.9, 4.9)),
    ("SP-103", "103", "Meeting Room", (16.1, 0.1, 23.9, 4.9)),
    ("SP-C01", "C01", "Corridor", (0.1, 5.1, 23.9, 6.9)),
    ("SP-104", "104", "Studio", (0.1, 7.1, 11.9, 11.9)),
    ("SP-105", "105", "Workshop", (12.1, 7.1, 23.9, 11.9)),
]
DOORS = [  # id, name, centre, axis ('x' = opening runs along x), width_mm (None = missing), is_exit
    ("D-01", "D01", (7.0, 5.0), "x", 900, False),
    ("D-02", "D02", (15.0, 5.0), "x", 900, False),
    ("D-03", "D03", (23.0, 5.0), "x", 900, False),
    ("D-04", "D04", (11.0, 7.0), "x", 900, False),
    ("D-05", "D05", (13.0, 7.0), "x", None, False),
    ("E-01", "Exit East", (24.0, 6.0), "y", 1050, True),
    ("E-02", "Exit North", (2.4, 12.0), "x", 750, True),
]
NOMINAL_WIDTH_MM = 800  # used for connectivity when a door has no width


def door_line(c, axis, width_m):
    (x, y), h = c, width_m / 2
    return [[x - h, y], [x + h, y]] if axis == "x" else [[x, y - h], [x, y + h]]


def main() -> None:
    minx, miny, maxx, maxy = -0.5, -0.5, 24.5, 12.5
    cols, rows = int(round((maxx - minx) / CELL)), int(round((maxy - miny) / CELL))
    xs = minx + (np.arange(cols) + 0.5) * CELL
    ys = miny + (np.arange(rows) + 0.5) * CELL
    gx, gy = np.meshgrid(xs, ys)

    def mask(geom):
        return shapely.contains_xy(geom, gx, gy)

    walk = np.zeros((rows, cols), bool)
    space_masks = {}
    for sid, _, _, r in SPACES:
        m = mask(box(*r))
        space_masks[sid] = m
        walk |= m
    # Walls must block: a wall thinner than one cell would otherwise let cells on
    # both sides touch. Buffer walls by half a cell before subtracting them.
    walls = shapely.union_all([LineString([(a, b), (c, d)]).buffer(WALL_T / 2) for a, b, c, d in WALL_LINES.values()])
    walk &= ~mask(walls.buffer(CELL / 2))
    exit_cells = np.zeros_like(walk)
    for _, _, c, axis, w, is_exit in DOORS:
        line = LineString(door_line(c, axis, (w or NOMINAL_WIDTH_MM) / 1000))
        walk |= mask(line.buffer(WALL_T / 2 + 2 * CELL, cap_style="flat"))  # reopen the wall at the door
        if is_exit:
            exit_cells |= mask(line.buffer(CELL * 0.75, cap_style="flat"))  # distance is measured to the door line
    exit_cells &= walk

    field = geodesic_distance(walk, exit_cells, CELL)
    dist = field.dist

    findings, spaces_out = [], []
    fid = 0

    def nf():
        nonlocal fid
        fid += 1
        return f"F{fid:03d}"

    for sid, name, long_name, r in SPACES:
        d = np.where(space_masks[sid], dist, np.nan)
        rr, cc = np.unravel_index(np.nanargmax(d), d.shape)
        dmax = float(d[rr, cc])
        path = [[float(xs[c]), float(ys[rr_])] for rr_, c in field.path_to_source(rr, cc)]
        path = [list(p) for p in LineString(path).simplify(0.3).coords]
        status = "fail" if dmax > MAX_TRAVEL_M else "pass"
        x0, y0, x1, y1 = r
        spaces_out.append({"id": sid, "name": name, "long_name": long_name,
                           "polygon": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
                           "area_m2": round((x1 - x0) * (y1 - y0), 2),
                           "max_travel_m": round(dmax, 1), "status": status})
        findings.append({
            "id": nf(), "rule_id": "travel_distance", "severity": status,
            "element": {"ifc_type": "IfcSpace", "global_id": sid, "name": f"{name} {long_name}", "storey_id": "ST-01"},
            "measured": {"value": round(dmax, 1), "unit": "m"},
            "required": {"value": MAX_TRAVEL_M, "unit": "m", "comparator": "<="},
            "message": (f"From the farthest point of {long_name}, the nearest exit is {dmax:.1f} m away"
                        f" ({'over' if status == 'fail' else 'within'} the {MAX_TRAVEL_M:.0f} m limit)."),
            "fix_hint": ("Add an exit closer to this room, or a second door that shortens the route."
                         if status == "fail" else None),
            "geometry": {"type": "path", "coords": path},
        })

    doors_out = []
    for did, name, c, axis, w, is_exit in DOORS:
        line = door_line(c, axis, (w or NOMINAL_WIDTH_MM) / 1000)
        if w is None:
            status = "data_issue"
        elif is_exit:
            status = "pass" if w >= MIN_EXIT_WIDTH_MM else "fail"
        else:
            status = "pass"
        doors_out.append({"id": did, "name": name, "position": list(c), "line": line, "width_mm": w,
                          "is_exit": is_exit,
                          "exit_reason": "Pset_DoorCommon.IsExternal" if is_exit else None,
                          "status": status})
        if w is None:
            findings.append({
                "id": nf(), "rule_id": "door_width", "severity": "data_issue",
                "element": {"ifc_type": "IfcDoor", "global_id": did, "name": name, "storey_id": "ST-01"},
                "measured": {"value": None, "unit": "mm"}, "required": None,
                "message": f"Door {name} has no OverallWidth, so its width cannot be checked.",
                "fix_hint": "Add OverallWidth to the door (or its type) in the authoring tool.",
                "geometry": {"type": "point", "coords": list(c)},
            })
        elif is_exit:
            findings.append({
                "id": nf(), "rule_id": "door_width", "severity": status,
                "element": {"ifc_type": "IfcDoor", "global_id": did, "name": name, "storey_id": "ST-01"},
                "measured": {"value": w, "unit": "mm"},
                "required": {"value": MIN_EXIT_WIDTH_MM, "unit": "mm", "comparator": ">="},
                "message": (f"Exit door {name} is {w} mm wide; exit doors need at least {MIN_EXIT_WIDTH_MM} mm."
                            if status == "fail" else f"Exit door {name} is {w} mm wide (minimum {MIN_EXIT_WIDTH_MM} mm)."),
                "fix_hint": f"Widen the door leaf to at least {MIN_EXIT_WIDTH_MM} mm." if status == "fail" else None,
                "geometry": {"type": "point", "coords": list(c)},
            })

    walls_out = []
    for wid, (x1, y1, x2, y2) in WALL_LINES.items():
        poly = LineString([(x1, y1), (x2, y2)]).buffer(WALL_T / 2, cap_style="square", join_style="mitre")
        walls_out.append({"id": wid, "name": None, "polygon": [list(p) for p in poly.exterior.coords[:-1]]})

    sev = ["fail", "warning", "data_issue", "pass"]
    by_sev = {s: sum(f["severity"] == s for f in findings) for s in sev}
    by_rule = {rid: {s: sum(f["severity"] == s and f["rule_id"] == rid for f in findings) for s in sev}
               for rid in ("door_width", "travel_distance")}
    values = [[None if np.isnan(v) else round(float(v), 1) for v in row] for row in dist]

    out = {
        "schema_version": "1.0",
        "model": {"file_name": "EXAMPLE_office_L1.ifc", "ifc_schema": "IFC4", "project_name": "Example office (illustrative data)",
                  "checked_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                  "tool_version": "0.0.0-example",
                  "element_counts": {"IfcBuildingStorey": 1, "IfcSpace": len(SPACES), "IfcDoor": len(DOORS), "IfcWall": len(WALL_LINES)}},
        "ruleset": {"id": "example-placeholder", "name": "EXAMPLE ruleset (placeholder thresholds, not a real code)", "verified": False,
                    "rules": [
                        {"id": "door_width", "title": "Exit door clear width",
                         "description": "Every door that counts as an exit must be at least the minimum clear width.",
                         "parameters": {"min_clear_width_mm": MIN_EXIT_WIDTH_MM},
                         "citation": {"document": "PLACEHOLDER", "clause": "PLACEHOLDER", "page": None, "url": None, "quote": None},
                         "assumptions": ["OverallWidth is taken as the clear width (no frame deduction)."]},
                        {"id": "travel_distance", "title": "Room-to-exit travel distance",
                         "description": "From any point in a space, the walking distance to the nearest exit must not exceed the limit.",
                         "parameters": {"max_travel_m": MAX_TRAVEL_M, "grid_cell_m": CELL},
                         "citation": {"document": "PLACEHOLDER", "clause": "PLACEHOLDER", "page": None, "url": None, "quote": None},
                         "assumptions": ["Walking distance is computed on a 0.25 m grid with 16 move directions (error about 2%)."]},
                    ]},
        "summary": {"by_severity": by_sev, "by_rule": by_rule},
        "storeys": [{"id": "ST-01", "name": "Level 1", "elevation": 0.0, "bounds": [minx, miny, maxx, maxy],
                     "spaces": spaces_out, "doors": doors_out, "walls": walls_out,
                     "distance_field": {"origin": [minx, miny], "cell_size": CELL, "rows": rows, "cols": cols,
                                        "max_value": round(float(np.nanmax(dist)), 1), "values": values}}],
        "findings": findings,
    }
    (HERE / "sample_results.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for s in spaces_out:
        print(f"{s['name']:>4} {s['long_name']:<14} max {s['max_travel_m']:5.1f} m  {s['status']}")
    print(by_sev)


if __name__ == "__main__":
    main()
