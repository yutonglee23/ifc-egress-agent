"""Rule 2: from the most remote point of each space, the nearest exit must be within the limit.

Per storey: rasterise where people can walk (spaces, minus walls, plus door openings),
run a walking-distance search from the exit doors, then read off the farthest point of
each space and the route from it to the exit.

The limit depends on how many exits serve the area a space belongs to: one exit means
the whole route is a deadend (18 m), two or more allow 36 m overall. Only exits that
actually connect to the walkable area are counted, and a space that is only partly
reachable fails rather than being judged on its reachable part.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from math import ceil, sqrt
from typing import Any

import numpy as np
import shapely
from scipy.ndimage import binary_erosion
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from egress.distance import DistanceField, geodesic_distance
from egress.exits import candidates as exit_candidates
from egress.exits import is_shaft, skip_reason
from egress.findings import finding
from egress.ifc_loader import Door, Storey, Wall, largest_polygon, polygon_parts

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
    skipped: dict[str, str]  # space id -> why the rule does not apply to it
    unmeasured: dict[str, str]  # space id -> why it could not be measured
    exits_connected: int = 0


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


def _opening(d: Door, cell: float):
    """The door's body span, extended through its host wall and into both rooms."""
    reach = (d.depth_m or 0.3) / 2 + 2 * cell
    return LineString(d.line).buffer(reach, cap_style="flat")


def _hosts(d: Door, walls: list[Wall]) -> list[str]:
    body = d.footprint
    if body is None and d.depth_m:  # hand-built Door data already describes a rectangular body
        body = LineString(d.line).buffer(d.depth_m / 2, cap_style="flat")
    return [w.global_id for w in walls if w.global_id in d.host_wall_ids
            or (body is not None and w.footprint is not None and body.intersects(w.footprint)
                and body.intersection(w.footprint).area > 0)]


def _blocks(z_min: float | None, z_max: float | None, storey: Storey, p: dict[str, Any]) -> bool:
    """A wall blocks walking only if its body occupies the walking band above this storey's floor.
    Bulkheads and wall segments of the storey above (often assigned to the lower storey) do not."""
    if z_min is None or z_max is None or storey.elevation is None:
        return True
    lo, hi = p.get("wall_block_band_m", [0.5, 1.5])
    return z_min < storey.elevation + hi and z_max > storey.elevation + lo


def wall_passages(wall: Wall, storey: Storey, p: dict[str, Any]):
    """Floor-level unfilled openings, clipped to their host wall."""
    if wall.footprint is None or not wall.voids:
        return None
    _, headroom = p.get("wall_block_band_m", [0.5, 1.5])
    search = float(p.get("space_gap_tolerance_m", 0.0)) / 2
    passages = []
    for footprint, z_min, z_max in wall.voids:
        # Room geometry can start at the finish above the storey's structural datum.
        floor = min((s.z_min for s in storey.spaces
                     if s.z_min is not None and s.footprint is not None and not is_shaft(s)
                     and s.footprint.dwithin(footprint, search + 0.001)),
                    default=storey.elevation)
        if floor is not None and z_min <= floor + 0.001 and z_max >= floor + headroom:
            passages.append(footprint.buffer(0.001).intersection(wall.footprint))
    return unary_union(passages) if passages else None


def _limit(n_exits: int, p: dict[str, Any]) -> tuple[float, str]:
    """With one exit the whole route is a deadend; with two or more the overall limit applies."""
    if n_exits >= 2:
        return (float(p["max_travel_two_or_more_exits_m"]),
                f"{n_exits} exits serve this area; the 18 m deadend part before a point of choice is not checked")
    return float(p["max_deadend_m"]), "one exit serves this area, so the whole route is a deadend"


def _label(s) -> tuple[str, str]:
    label = s.long_name or s.name or s.global_id
    full = f"{s.name} {s.long_name}".strip() if s.name and s.long_name else label
    return label, full


def check_storey(storey: Storey, p: dict[str, Any]) -> StoreyResult:
    warn_ratio = float(p["warning_ratio"])
    sid = storey.global_id
    out: list[dict[str, Any]] = []
    skipped = {s.global_id: r for s in storey.spaces if (r := skip_reason(s))}
    unmeasured: dict[str, str] = {}
    measurable = [s for s in storey.spaces if s.footprint is not None and s.global_id not in skipped]

    for s in storey.spaces:
        if s.footprint is None and s.global_id not in skipped:
            unmeasured[s.global_id] = "no usable geometry"
            out.append(finding(RULE_ID, "data_issue", ifc_type="IfcSpace", global_id=s.global_id, name=s.name,
                               storey_id=sid, message=f"Space {s.name or s.global_id} has no usable geometry, so its travel distance cannot be checked.",
                               fix_hint="Give the space a body representation (a closed footprint) in the authoring tool."))
    hosts_by_door = {}
    for d in storey.doors:
        if d.line:
            hosts_by_door[d.global_id] = _hosts(d, storey.walls)
        location = {"type": "point", "coords": list(d.position)} if d.position else None
        if not d.line and (d.position or d.is_exit):
            out.append(finding(RULE_ID, "data_issue", ifc_type="IfcDoor", global_id=d.global_id, name=d.name,
                               storey_id=sid, geometry=location,
                               message=f"Door {d.name or d.global_id} has no body geometry, so the wall is not opened for it and routes through it are not modelled.",
                               fix_hint="Export the door with its body representation."))
        elif d.is_exit and not hosts_by_door.get(d.global_id):
            out.append(finding(RULE_ID, "data_issue", ifc_type="IfcDoor", global_id=d.global_id, name=d.name,
                               storey_id=sid, geometry=location,
                               message=f"Exit door {d.name or d.global_id} does not fill an opening in a wall and its body does not overlap one.",
                               fix_hint="Place the door in a wall or link it to its wall opening in the IFC."))

    exits = [d for d in storey.doors if d.is_exit and hosts_by_door.get(d.global_id)]
    if not measurable:
        return StoreyResult(out, {}, None, None, skipped, unmeasured)
    if not exits:
        reason = ("none of the marked exit doors has a usable opening in a wall"
                  if any(d.is_exit for d in storey.doors) else "no exit doors are marked")
        _no_exits(storey, out, reason=reason)
        unmeasured.update({s.global_id: reason for s in measurable})
        return StoreyResult(out, {s.global_id: None for s in measurable}, None, None, skipped, unmeasured)

    walls_all = [w.footprint for w in storey.walls if w.footprint is not None]
    extent = unary_union([s.footprint for s in measurable] + walls_all)
    grid = _make_grid(extent.bounds, float(p["grid_cell_m"]), int(p["max_grid_cells"]))

    # People walk through spaces, but never through lift shafts. Small wall-less gaps between
    # spaces (loose boundaries, open stairs) are closed by growing and shrinking half the tolerance.
    route_spaces = [s.footprint for s in storey.spaces if s.footprint is not None and not is_shaft(s)]
    blocked = {}
    for w in storey.walls:
        parts = [fp for fp, lo, hi in (w.parts or [(w.footprint, w.z_min, w.z_max)])
                 if fp is not None and _blocks(lo, hi, storey, p)]
        if not parts:
            continue
        passage = wall_passages(w, storey, p)
        solid = unary_union(parts)
        if passage is not None:
            route_spaces.append(passage)
            solid = solid.difference(passage)
        blocked[w.global_id] = solid
    floor = unary_union(route_spaces)
    tol = float(p.get("space_gap_tolerance_m", 0.0))
    if tol > 0:
        floor = floor.buffer(tol / 2, join_style="mitre").buffer(-tol / 2, join_style="mitre")
    walk = grid.mask(floor)
    walls = unary_union(list(blocked.values()))
    if not walls.is_empty:
        # A wall thinner than one cell would let cells on both sides touch; widen it by half a cell.
        walk &= ~grid.mask(walls.buffer(grid.cell / 2))
    # A doorway can join the floor but cannot, by itself, make a walkable area.
    anchors = walk & grid.mask(unary_union([s.footprint for s in measurable]))
    openings = []
    openings_by_wall = defaultdict(list)
    for d in storey.doors:
        if hosts := hosts_by_door.get(d.global_id):
            opening = _opening(d, grid.cell)
            openings.append(opening)
            for wid in hosts:
                openings_by_wall[wid].append(opening)
    remaining, remaining_buffered = [], []
    for wid, solid in blocked.items():
        cut = unary_union(openings_by_wall[wid])
        # Keep other walls solid even when this doorway's buffer reaches them.
        remaining.append(solid.difference(cut))
        remaining_buffered.append(solid.buffer(grid.cell / 2).difference(cut))
    walk |= grid.mask(unary_union(openings)) & ~grid.mask(unary_union(remaining_buffered))

    # Strip shafts after adding doorways, including any overlap with neighbouring spaces.
    shafts = unary_union([s.footprint for s in storey.spaces if s.footprint is not None and is_shaft(s)])
    walk &= ~grid.mask(shafts)

    # Travel distance is measured to the centre of the exit door (FS Code Part A definition).
    exit_cells = {d.global_id: grid.mask(Point(d.position).buffer(grid.cell * 0.75)) & walk for d in exits}
    sources = np.zeros_like(walk)
    for m in exit_cells.values():
        sources |= m
    barrier = unary_union([*remaining, shafts])
    field = geodesic_distance(walk, sources, grid.cell, barrier=None if barrier.is_empty else barrier,
                              origin=grid.origin, anchors=anchors)
    reachable = np.isfinite(field.dist)
    connected = {gid: m & reachable for gid, m in exit_cells.items() if (m & reachable).any()}
    for d in exits:
        if d.global_id not in connected:
            out.append(finding(RULE_ID, "data_issue", ifc_type="IfcDoor", global_id=d.global_id, name=d.name, storey_id=sid,
                               geometry={"type": "point", "coords": list(d.position)},
                               message=f"Exit door {d.name or d.global_id} does not connect to any walkable space, so it is not counted as an exit.",
                               fix_hint="Check that the door sits in a wall next to a modelled space."))
    if not connected:
        _no_exits(storey, out, reason="none of the marked exit doors connects to a walkable space")
        unmeasured.update({s.global_id: "no marked exit connects to a walkable space" for s in measurable})
        return StoreyResult(out, {s.global_id: None for s in measurable}, grid, None, skipped, unmeasured)

    exits_in = defaultdict(set)  # connected area -> exits that serve it
    for gid, m in connected.items():
        for comp in np.unique(field.component[m]):
            exits_in[int(comp)].add(gid)

    max_travel: dict[str, float | None] = {}
    cell_area = grid.cell ** 2
    interior = binary_erosion(walk)
    for s in measurable:
        label, full = _label(s)
        common = dict(ifc_type="IfcSpace", global_id=s.global_id, name=full, storey_id=sid)
        m = grid.mask(s.footprint) & walk
        outline = {"type": "polygon", "coords": _ring(largest_polygon(s.footprint))}
        if not m.any():
            max_travel[s.global_id] = None
            unmeasured[s.global_id] = f"too small for the {grid.cell:.2f} m grid"
            out.append(finding(RULE_ID, "data_issue", **common, geometry=outline,
                               message=f"Space {label} is too small or too thin for the {grid.cell:.2f} m grid, so it was not checked."))
            continue
        reach = m & reachable
        lost = m & ~reachable
        deadend_limit, _ = _limit(0, p)
        if not reach.any():
            max_travel[s.global_id] = None
            out.append(finding(RULE_ID, "fail", **common, measured=(None, "m"), required=(deadend_limit, "m", "<="), geometry=outline,
                               message=f"No walking route from {label} to any exit was found. This is either a real dead end or a door missing from the model.",
                               fix_hint="Check that the space has a door and that the door sits in the wall between the two spaces."))
            continue

        # Only wall-edge cells get a rasterisation tolerance. An entire polygon part
        # with walkable cells and no route fails even if every cell touches an edge.
        lost_m2 = float(lost.sum() * cell_area)
        sliver_limit = max(0.5, 0.02 * float(m.sum() * cell_area))
        isolated_part = None
        if lost_m2:
            for part in polygon_parts(s.footprint):
                part_mask = grid.mask(part)
                if (part_mask & lost).any() and not (part_mask & reach).any():
                    isolated_part = part
                    outline = {"type": "polygon", "coords": _ring(part)}
                    break
        if isolated_part is not None or lost_m2 > sliver_limit or (lost & interior).any():
            max_travel[s.global_id] = None
            reachable_max = float(field.dist[reach].max())
            out.append(finding(RULE_ID, "fail", **common, measured=(None, "m"), required=(deadend_limit, "m", "<="), geometry=outline,
                               message=(f"About {lost_m2:.1f} m² of {label} has no walking route to any exit "
                                        f"(the reachable part is at most {reachable_max:.1f} m away). Either part of the space is cut off, or a door is missing from the model."),
                               fix_hint="Check the walls and doors inside this space."))
            continue

        rows, cols = np.nonzero(reach)
        labels = field.component[reach]
        distances = field.dist[reach]
        areas = []
        for component in np.unique(labels):
            limit, why = _limit(len(exits_in[component]), p)
            cells = np.flatnonzero(labels == component)
            farthest = cells[np.argmax(distances[cells])]
            areas.append((float(distances[farthest]), limit, why, farthest))
        # A shorter route can be worse when its area has fewer exits and a tighter limit.
        dmax, limit, why, farthest = max(areas, key=lambda area: (area[0] / area[1], area[0]))
        r, c = rows[farthest], cols[farthest]
        max_travel[s.global_id] = round(dmax, 1)
        pts = [grid.xy(rr, cc) for rr, cc in field.path_to_source(r, c)]
        # Remove collinear points only. A tolerance can shortcut a turn around a wall.
        geometry = ({"type": "path", "coords": [list(xy) for xy in LineString(pts).simplify(0).coords]}
                    if len(pts) >= 2 else {"type": "point", "coords": grid.xy(r, c)})
        if dmax > limit:
            sev, verdict = "fail", "over"
            fix = "Add an exit closer to this space, add a second door that shortens the route, or move the space's door toward the exit."
        elif dmax > warn_ratio * limit:
            sev, verdict = "warning", "just within"
            fix = "Close to the limit: the code measures along the route centreline, which is a little longer than this shortest path. Check it on the drawings."
        else:
            sev, verdict, fix = "pass", "within", None
        out.append(finding(RULE_ID, sev, **common, measured=(dmax, "m"), required=(limit, "m", "<="),
                           message=f"From the farthest point of {label}, the nearest exit is {dmax:.1f} m away, {verdict} the {limit:.0f} m limit ({why}).",
                           fix_hint=fix, geometry=geometry))
    return StoreyResult(out, max_travel, grid, field, skipped, unmeasured, exits_connected=len(connected))


def _no_exits(storey: Storey, out: list, reason: str | None = None) -> None:
    candidates = exit_candidates(storey)
    groups: dict[tuple, int] = {}
    for c in candidates:  # doors are often repeated per flat: group identical hints in the message
        key = (c["name"] or c["global_id"], tuple(c["reasons"]))
        groups[key] = groups.get(key, 0) + 1
    listed = "; ".join(f"{name}{f' ×{n}' if n > 1 else ''} ({', '.join(reasons)})"
                       for (name, reasons), n in list(groups.items())[:4])
    extra = f" and {len(groups) - 4} more" if len(groups) > 4 else ""
    more = f" Likely exits: {listed}{extra}." if groups else " No door looks like an exit from its geometry or properties."
    what = reason or "no exit doors are marked"
    out.append(finding(RULE_ID, "data_issue", ifc_type="IfcBuildingStorey", global_id=storey.global_id, name=storey.name,
                       storey_id=storey.global_id,
                       message=f"On storey {storey.name or storey.global_id}, {what}, so travel distance cannot be measured.{more}",
                       fix_hint=("Mark the exit doors with Pset_DoorCommon.FireExit = true in the authoring tool. "
                                 "An AI agent connected through the MCP server can propose exit markings for you to confirm "
                                 "(see README)."),
                       related_elements=[{"global_id": c["global_id"], "name": c["name"], "note": "; ".join(c["reasons"])}
                                         for c in candidates]))


def _ring(poly) -> list[list[float]]:
    return [[round(x, 3), round(y, 3)] for x, y in poly.exterior.coords[:-1]]
