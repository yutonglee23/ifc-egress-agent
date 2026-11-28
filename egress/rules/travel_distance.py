"""Rule 2: from any point in a space, the nearest exit must be within the limit.

Per storey: rasterise where people can walk (spaces, minus walls, plus door
openings), run a walking-distance search from the exit doors, then read off the
farthest point of each space and the route from it to the exit.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, sqrt
from typing import Any

import numpy as np
import shapely
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from egress.distance import DistanceField, geodesic_distance
from egress.exits import candidates as exit_candidates
from egress.exits import skip_reason
from egress.findings import finding
from egress.ifc_loader import Door, Storey, Wall

RULE_ID = "travel_distance"


@dataclass
class Grid:
    origin: tuple[float, float]
    cell: float
    rows: int
    cols: int
    gx: np.ndarray
    gy: np.ndarray

    def mask(self, geom) -> np.ndarray:
        if geom is None or geom.is_empty:
            return np.zeros((self.rows, self.cols), bool)
        return shapely.contains_xy(geom, self.gx, self.gy)

    def xy(self, r: int, c: int) -> list[float]:
        return [round(self.origin[0] + (c + 0.5) * self.cell, 3), round(self.origin[1] + (r + 0.5) * self.cell, 3)]


@dataclass
class StoreyResult:
    findings: list[dict[str, Any]]
    max_travel: dict[str, float | None]  # space id -> metres
    grid: Grid | None
    field: DistanceField | None
    skipped: dict[str, str] | None = None  # space id -> why it was not checked


def _make_grid(bounds, cell: float, max_cells: int) -> Grid:
    minx, miny, maxx, maxy = bounds
    minx, miny, maxx, maxy = minx - 1, miny - 1, maxx + 1, maxy + 1
    area = (maxx - minx) * (maxy - miny)
    cell = max(cell, sqrt(area / max_cells))
    cols, rows = int(ceil((maxx - minx) / cell)), int(ceil((maxy - miny) / cell))
    xs = minx + (np.arange(cols) + 0.5) * cell
    ys = miny + (np.arange(rows) + 0.5) * cell
    gx, gy = np.meshgrid(xs, ys)
    return Grid((minx, miny), cell, rows, cols, gx, gy)


def _opening(d: Door, cell: float, nominal_m: float):
    """Area that reopens the wall at a door: its span, extended through the wall into both rooms."""
    reach = (d.depth_m or 0.3) / 2 + 2 * cell
    if d.line:
        return LineString(d.line).buffer(reach, cap_style="flat")
    if d.position:
        return Point(d.position).buffer(max(nominal_m / 2, reach), cap_style="square")
    return None


def _blocks(w: Wall, storey: Storey, p: dict[str, Any]) -> bool:
    """A wall blocks walking only if its body occupies the walking band above this storey's floor.
    Bulkheads and wall segments of the storey above (often assigned to the lower storey) do not."""
    if w.z_min is None or w.z_max is None or storey.elevation is None:
        return True
    lo, hi = p.get("wall_block_band_m", [0.5, 1.5])
    return w.z_min < storey.elevation + hi and w.z_max > storey.elevation + lo


def storey_limit(n_exits: int, p: dict[str, Any]) -> tuple[float, str]:
    """With one exit the whole route is a deadend; with two or more the overall limit applies."""
    if n_exits >= 2:
        return float(p["max_travel_two_or_more_exits_m"]), f"{n_exits} exits on this storey"
    return float(p["max_deadend_m"]), "single exit, so the whole route is a deadend"


def check_storey(storey: Storey, p: dict[str, Any]) -> StoreyResult:
    nominal_m = float(p["nominal_door_width_mm"]) / 1000
    warn_ratio = float(p["warning_ratio"])
    sid = storey.global_id
    out: list[dict[str, Any]] = []
    spaces = [s for s in storey.spaces if s.footprint is not None]

    for s in storey.spaces:
        if s.footprint is None:
            out.append(finding(RULE_ID, "data_issue", ifc_type="IfcSpace", global_id=s.global_id, name=s.name,
                               storey_id=sid, message=f"Space {s.name or s.global_id} has no usable geometry, so its travel distance cannot be checked.",
                               fix_hint="Give the space a body representation (a closed footprint) in the authoring tool."))
    exits = [d for d in storey.doors if d.is_exit and (d.line or d.position)]
    if not spaces:
        return StoreyResult(out, {}, None, None)
    if not exits:
        groups: dict[tuple, int] = {}
        for c in exit_candidates(storey):  # doors are often repeated per flat: group identical hints
            key = (c["name"] or c["global_id"], tuple(c["reasons"]))
            groups[key] = groups.get(key, 0) + 1
        listed = "; ".join(f"{name}{f' ×{n}' if n > 1 else ''} ({', '.join(reasons)})"
                           for (name, reasons), n in list(groups.items())[:4])
        extra = f" and {len(groups) - 4} more" if len(groups) > 4 else ""
        more = f" Likely exits: {listed}{extra}." if groups else " No door looks like an exit from its geometry or properties."
        out.append(finding(RULE_ID, "data_issue", ifc_type="IfcBuildingStorey", global_id=sid, name=storey.name,
                           storey_id=sid, message=f"No exit doors are marked on storey {storey.name or sid}, so travel distance cannot be measured.{more}",
                           fix_hint="Mark the exit doors with Pset_DoorCommon.FireExit = true, or ask the agent to propose them from these hints for you to confirm."))
        return StoreyResult(out, {s.global_id: None for s in spaces}, None, None)
    limit, why = storey_limit(len(exits), p)

    extent = unary_union([s.footprint for s in spaces] + [w.footprint for w in storey.walls if w.footprint is not None])
    grid = _make_grid(extent.bounds, float(p["grid_cell_m"]), int(p["max_grid_cells"]))

    # Close small gaps between neighbouring spaces (loose boundaries, railings modelled as nothing):
    # grow then shrink by half the tolerance. Gaps that hold a wall are blocked again below.
    tol = float(p.get("space_gap_tolerance_m", 0.0))
    floor = unary_union([s.footprint for s in spaces])
    if tol > 0:
        floor = floor.buffer(tol / 2, join_style="mitre").buffer(-tol / 2, join_style="mitre")
    walk = grid.mask(floor)
    walls = unary_union([w.footprint for w in storey.walls if w.footprint is not None and _blocks(w, storey, p)])
    if not walls.is_empty:
        # A wall thinner than one cell would let cells on both sides touch; widen it by half a cell.
        walk &= ~grid.mask(walls.buffer(grid.cell / 2))
    for d in storey.doors:
        walk |= grid.mask(_opening(d, grid.cell, nominal_m))
    # Travel distance is measured to the centre of the exit door (FS Code Part A definition).
    sources = np.zeros_like(walk)
    for d in exits:
        sources |= grid.mask(Point(d.position).buffer(grid.cell * 0.75))
    sources &= walk

    field = geodesic_distance(walk, sources, grid.cell)
    max_travel: dict[str, float | None] = {}
    skipped: dict[str, str] = {}
    for s in spaces:
        reason = skip_reason(s)
        if reason:
            skipped[s.global_id] = reason
            continue
        m = grid.mask(s.footprint) & walk
        label = s.long_name or s.name or s.global_id
        full = f"{s.name} {s.long_name}".strip() if s.name and s.long_name else label
        common = dict(ifc_type="IfcSpace", global_id=s.global_id, name=full, storey_id=sid)
        if not m.any():
            max_travel[s.global_id] = None
            out.append(finding(RULE_ID, "data_issue", **common,
                               message=f"Space {label} is too small or too thin for the {grid.cell:.2f} m grid, so it was not checked.",
                               geometry={"type": "polygon", "coords": _ring(s.footprint)}))
            continue
        d = np.where(m, field.dist, np.nan)
        if np.all(np.isnan(d)):
            max_travel[s.global_id] = None
            out.append(finding(RULE_ID, "fail", **common, measured=(None, "m"), required=(limit, "m", "<="),
                               message=f"No walking route from {label} to any exit was found. This is either a real dead end or a door missing from the model.",
                               fix_hint="Check that the space has a door and that the door sits in the wall between the two spaces.",
                               geometry={"type": "polygon", "coords": _ring(s.footprint)}))
            continue
        r, c = np.unravel_index(np.nanargmax(d), d.shape)
        dmax = float(d[r, c])
        max_travel[s.global_id] = round(dmax, 1)
        path = LineString([grid.xy(rr, cc) for rr, cc in field.path_to_source(r, c)] or [grid.xy(r, c)] * 2)
        path = [[round(x, 3), round(y, 3)] for x, y in path.simplify(grid.cell).coords]
        if dmax > limit:
            sev, verdict = "fail", "over"
            fix = "Add an exit closer to this space, add a second door that shortens the route, or move the space's door toward the exit."
        elif dmax > warn_ratio * limit:
            sev, verdict = "warning", "just within"
            fix = "Close to the limit: the code measures along the route centreline, which is a little longer than this shortest path. Check it on the drawings."
        else:
            sev, verdict, fix = "pass", "within", None
        out.append(finding(
            RULE_ID, sev, **common, measured=(dmax, "m"), required=(limit, "m", "<="),
            message=(f"From the farthest point of {label}, the nearest exit is {dmax:.1f} m away, "
                     f"{verdict} the {limit:.0f} m limit ({why})."),
            fix_hint=fix, geometry={"type": "path", "coords": path}))
    return StoreyResult(out, max_travel, grid, field, skipped)


def _ring(poly) -> list[list[float]]:
    return [[round(x, 3), round(y, 3)] for x, y in poly.exterior.coords[:-1]]
