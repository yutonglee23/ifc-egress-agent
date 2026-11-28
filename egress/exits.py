"""Which unmarked doors are probably exits, and why.

Real models rarely set Pset_DoorCommon.FireExit, so a storey often has no exits the
checker can use. These hints let the agent propose marking doors as exits; a person
confirms each one. The checker itself never treats a candidate as an exit.
"""

from __future__ import annotations

import re

import numpy as np
from shapely.geometry import Point

from egress.ifc_loader import Door, Space, Storey

STAIR_WORDS = re.compile(r"stair|treppe|stiege|staircase|樓梯|楼梯", re.I)
EXIT_WORDS = re.compile(r"exit|fire ?escape|ausgang|flucht|haust(ü|ue)r|eingang|entrance|出口|安全", re.I)
LIFT_WORDS = re.compile(r"\blift|elevator|aufzug|fahrstuhl|shaft|schacht|升降機|电梯|電梯", re.I)
OUTDOOR_WORDS = re.compile(r"balcon|balkon|terrace|terrasse|loggia|露台|阳台|陽台", re.I)
PROBE = 0.6  # metres beyond the door face where we look for a space on each side


def is_shaft(space: Space) -> bool:
    """Lift shafts are never part of a walking route."""
    return bool(LIFT_WORDS.search(f"{space.name or ''} {space.long_name or ''}"))


def skip_reason(space: Space) -> str | None:
    """Spaces the travel-distance rule does not apply to, and why."""
    text = f"{space.name or ''} {space.long_name or ''}"
    if space.is_external:
        return "external space (Pset_SpaceCommon.IsExternal)"
    if LIFT_WORDS.search(text):
        return "lift or shaft (lifts are not part of an exit route)"
    if OUTDOOR_WORDS.search(text):
        return "balcony or terrace (outside the storey's escape routes)"
    return None


def _space_at(spaces: list[Space], p: Point) -> Space | None:
    return next((s for s in spaces if s.footprint is not None and s.footprint.covers(p)), None)


def _sides(d: Door) -> tuple[Point, Point] | None:
    if not d.line or not d.position:
        return None
    (x1, y1), (x2, y2) = d.line
    v = np.array([x2 - x1, y2 - y1], dtype=float)
    if not np.linalg.norm(v):
        return None
    n = np.array([-v[1], v[0]]) / np.linalg.norm(v)
    off = (d.depth_m or 0.2) / 2 + PROBE
    c = np.array(d.position)
    return Point(*(c + n * off)), Point(*(c - n * off))


def candidates(storey: Storey) -> list[dict]:
    """Unmarked doors with reasons to think they are exits, strongest first."""
    out = []
    for d in storey.doors:
        if d.is_exit:
            continue
        reasons, score = [], 0
        sides = _sides(d)
        if sides:
            a, b = (_space_at(storey.spaces, p) for p in sides)
            if (a is None) != (b is None):
                reasons.append("no space on one side (opens to the outside or to an unmodelled area)")
                score += 3
            for s in (a, b):
                if s is not None and STAIR_WORDS.search(f"{s.name or ''} {s.long_name or ''}"):
                    reasons.append(f"opens into a stair space ({s.long_name or s.name})")
                    score += 3
                    break
        if d.host_wall_external:
            reasons.append("in an external wall (Pset_WallCommon.IsExternal)")
            score += 2
        if d.fire_rating:
            reasons.append(f"fire rated ({d.fire_rating})")
            score += 1
        if d.name and EXIT_WORDS.search(d.name):
            reasons.append(f"name suggests an exit ('{d.name}')")
            score += 1
        if score >= 2:
            out.append({"global_id": d.global_id, "name": d.name, "score": score, "reasons": reasons})
    return sorted(out, key=lambda c: -c["score"])
