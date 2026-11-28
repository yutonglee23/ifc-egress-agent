"""Rule 1: exit doors must be at least the width required for the occupants they serve.

The required width comes from the storey's occupant capacity (space area / occupancy
factor) looked up in the code's width table, with an absolute minimum. Doors without
a usable width are reported as data issues: a modelling problem to fix, not a pass
or a fail.
"""

from __future__ import annotations

from math import ceil
from typing import Any

from egress.findings import finding
from egress.ifc_loader import UNASSIGNED_STOREY_ID, BuildingModel, Door, Storey

RULE_ID = "door_width"


def _label(d: Door) -> str:
    return d.name or d.global_id


def occupant_capacity(storey: Storey, factor_m2: float) -> tuple[int | None, float, int]:
    """Persons on a storey from the area of its spaces (rounded up), that area, and how many
    spaces had no area at all (if any, the capacity is only a lower bound)."""
    area = sum(s.area_m2 for s in storey.spaces if s.area_m2)
    missing = sum(1 for s in storey.spaces if not s.area_m2)
    return (ceil(area / factor_m2) if area > 0 else None), area, missing


def required_width(capacity: int, p: dict[str, Any]) -> float | None:
    """Minimum exit door width for a capacity, or None when no minimum applies / the table ends."""
    if capacity <= 3:
        return None
    for lo, hi, mm in p["exit_door_min_width_by_capacity"]:
        if lo <= capacity <= hi:
            return max(float(mm), float(p["absolute_min_mm"]))
    return None


def check(model: BuildingModel, p: dict[str, Any]) -> list[dict[str, Any]]:
    margin = float(p["warning_margin_mm"])
    lo_ok, hi_ok = p["plausible_range_mm"]
    top = max(hi for _, hi, _ in p["exit_door_min_width_by_capacity"])
    out = []
    for storey in model.storeys:
        if storey.global_id == UNASSIGNED_STOREY_ID:
            continue
        capacity, area, missing = occupant_capacity(storey, float(p["occupancy_factor_m2_per_person"]))
        at_least = "at least " if missing else ""
        basis = (f"{at_least}{capacity} occupants on {storey.name or 'this storey'} "
                 f"({area:.0f} m² ÷ {p['occupancy_factor_m2_per_person']} m²/person)") if capacity else None
        for d in storey.doors:
            common = dict(ifc_type="IfcDoor", global_id=d.global_id, name=d.name, storey_id=storey.global_id,
                          geometry={"type": "point", "coords": list(d.position)} if d.position else None)
            kind = "Exit door" if d.is_exit else "Door"

            if d.width_mm is None:
                hint = f" Its geometry suggests about {d.geometry_width_mm:.0f} mm." if d.geometry_width_mm else ""
                consequence = ("so it cannot be checked against the exit-width minimum."
                               if d.is_exit else "so routes through it use the width of its geometry.")
                out.append(finding(RULE_ID, "data_issue", **common, measured=(None, "mm"),
                                   message=f"{kind} {_label(d)} has no OverallWidth, {consequence}{hint}",
                                   fix_hint=("Add OverallWidth to the door in the authoring tool. If the door body is available, "
                                             "an AI agent connected through the MCP server can propose a width from its geometry "
                                             "for you to confirm (see README).")))
                continue
            if not d.is_exit:
                continue  # the width minimum applies to exits only
            w = d.width_mm
            if not lo_ok <= w <= hi_ok:
                out.append(finding(RULE_ID, "data_issue", **common, measured=(w, "mm"),
                                   message=f"Exit door {_label(d)} reports a width of {w:.0f} mm, outside the plausible {lo_ok}-{hi_ok} mm range; the unit may be wrong.",
                                   fix_hint="Check the door's width and the model's length unit."))
                continue
            if capacity is None:
                out.append(finding(RULE_ID, "data_issue", **common, measured=(w, "mm"),
                                   message=f"Exit door {_label(d)} is {w:.0f} mm wide, but the storey has no spaces with area, so its occupant capacity and the required width are unknown.",
                                   fix_hint="Model the storey's spaces (IfcSpace) so occupant capacity can be estimated."))
                continue
            if capacity > top:
                out.append(finding(RULE_ID, "warning", **common, measured=(w, "mm"),
                                   message=f"{basis.capitalize()} is above the table's range; exit widths are then set by the Building Authority.",
                                   fix_hint="Agree exit provisions with the authority (or a fire-engineered solution)."))
                continue
            need = required_width(capacity, p)
            required = (need, "mm", ">=") if need is not None else None
            if missing and (need is None or w >= need):
                # Missing areas can raise the capacity band, even when the known
                # capacity is below the first band. A failure at the lower bound stands.
                out.append(finding(RULE_ID, "data_issue", **common, measured=(w, "mm"), required=required,
                                   message=(f"Exit door {_label(d)} is {w:.0f} mm wide. The known area gives {basis}, "
                                            f"but {missing} space(s) have no area, so the occupant capacity and required width may be higher."),
                                   fix_hint="Give those spaces geometry or a NetFloorArea quantity, then re-check."))
                continue
            if need is None:
                out.append(finding(RULE_ID, "pass", **common, measured=(w, "mm"),
                                   message=f"Exit door {_label(d)} is {w:.0f} mm wide; with {capacity} occupants no minimum applies."))
                continue

            if w < need:
                sev = "fail"
                msg = f"Exit door {_label(d)} is {w:.0f} mm wide; for {basis} each exit door needs at least {need:.0f} mm."
                fix = f"Widen the door to at least {need:.0f} mm clear, or reduce the occupancy it serves."
            elif w < need + margin:
                sev = "warning"
                gap = "exactly" if w - need < 1 else f"only {w - need:.0f} mm above"
                msg = (f"Exit door {_label(d)} is {w:.0f} mm wide, {gap} the {need:.0f} mm needed for {basis}; "
                       "the clear width between the frame members may fall below it.")
                fix = "Confirm the clear width between the frame members with the door schedule."
            else:
                sev, fix = "pass", None
                msg = f"Exit door {_label(d)} is {w:.0f} mm wide; {need:.0f} mm is needed for {basis}."
            out.append(finding(RULE_ID, sev, **common, measured=(w, "mm"), required=required, message=msg, fix_hint=fix))
    return out
