"""Rule 1: exit doors must be at least the minimum clear width.

Also reports any door without a usable width as a data issue: a missing or
implausible value is a modelling problem to fix, not a pass or a fail.
"""

from __future__ import annotations

from typing import Any

from egress.findings import finding
from egress.ifc_loader import BuildingModel, Door

RULE_ID = "door_width"


def _label(d: Door) -> str:
    return d.name or d.global_id


def check(model: BuildingModel, p: dict[str, Any]) -> list[dict[str, Any]]:
    min_w, margin = float(p["min_clear_width_mm"]), float(p["warning_margin_mm"])
    lo, hi = p["plausible_range_mm"]
    out = []
    for storey in model.storeys:
        for d in storey.doors:
            common = dict(ifc_type="IfcDoor", global_id=d.global_id, name=d.name, storey_id=storey.global_id,
                          geometry={"type": "point", "coords": list(d.position)} if d.position else None)
            kind = "Exit door" if d.is_exit else "Door"

            if d.width_mm is None:
                hint = (f" Its geometry suggests about {d.geometry_width_mm:.0f} mm."
                        if d.geometry_width_mm else "")
                consequence = ("so it cannot be checked against the exit-width minimum."
                               if d.is_exit else "so routes through it use the width of its geometry.")
                out.append(finding(RULE_ID, "data_issue", **common, measured=(None, "mm"),
                                   message=f"{kind} {_label(d)} has no OverallWidth, {consequence}{hint}",
                                   fix_hint="Add OverallWidth to the door in the authoring tool, or let the agent propose it from the geometry for you to confirm."))
                continue
            if not d.is_exit:
                continue  # the width minimum applies to exits only
            if not lo <= d.width_mm <= hi:
                out.append(finding(RULE_ID, "data_issue", **common, measured=(d.width_mm, "mm"),
                                   message=f"Exit door {_label(d)} reports a width of {d.width_mm:.0f} mm, outside the plausible {lo}-{hi} mm range; the unit may be wrong.",
                                   fix_hint="Check the door's width and the model's length unit."))
                continue

            required = (min_w, "mm", ">=")
            w = d.width_mm
            if w < min_w:
                sev, msg = "fail", f"Exit door {_label(d)} is {w:.0f} mm wide; exit doors need at least {min_w:.0f} mm."
                fix = f"Widen the door to at least {min_w:.0f} mm, or stop counting it as an exit and check the other exits."
            elif w < min_w + margin:
                sev, msg = "warning", (f"Exit door {_label(d)} is {w:.0f} mm wide, only {w - min_w:.0f} mm above the {min_w:.0f} mm minimum; "
                                       "the clear width after the frame and door leaf may fall below it.")
                fix = "Confirm the clear width between the stops with the door schedule."
            else:
                sev, msg, fix = "pass", f"Exit door {_label(d)} is {w:.0f} mm wide (minimum {min_w:.0f} mm).", None
            out.append(finding(RULE_ID, sev, **common, measured=(w, "mm"), required=required, message=msg, fix_hint=fix))
    return out
