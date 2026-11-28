"""MCP server: lets an AI agent run the checks, explain findings and propose property fixes.

Run (stdio):  uv run python -m egress.mcp_server
Claude Code picks it up from .mcp.json in the repo root.

Design: the agent never decides pass/fail; it calls `check_model`, which runs the same
deterministic rules as the web page. Model edits are limited to a short allow-list of
properties, are proposed first, and are only written when `apply_fixes` is called with
confirm=true after the user has agreed. Edits always go to a new file.
"""

from __future__ import annotations

import itertools
from hashlib import file_digest
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.api.attribute
import ifcopenshell.api.pset
import ifcopenshell.util.element as uel
import ifcopenshell.util.unit as uunit
from mcp.server.mcpserver import MCPServer

from egress.exits import candidates as exit_candidates
from egress.ifc_edit import own_pset, write_new_model
from egress.ifc_loader import load_model
from egress.report import build_results
from egress.ruleset import load_ruleset

server = MCPServer(
    "ifc-egress",
    instructions=(
        "Checks exit-door width and room-to-exit travel distance in IFC models. "
        "Pass/fail comes only from check_model; explain findings with the cited clause; "
        "never call apply_fixes with confirm=true unless the user has explicitly agreed to the listed changes."
    ),
)

_results: dict[str, tuple[str, dict[str, Any]]] = {}  # resolved path -> content hash and results
_proposals: dict[str, dict[str, Any]] = {}
_ids = itertools.count(1)

# Properties the agent may change, and how to read the proposed value.
EDITABLE = {
    ("IfcDoor", "OverallWidth"): "length_mm",
    ("IfcDoor", "Pset_DoorCommon.FireExit"): "bool",
    ("IfcDoor", "Pset_DoorCommon.IsExternal"): "bool",
}


def _key(path: str) -> str:
    p = Path(path).expanduser().resolve()
    if not p.exists():
        raise ValueError(f"File not found: {p}")
    return str(p)


_files: dict[str, tuple[str, ifcopenshell.file]] = {}


def _version(key: str) -> str:
    with Path(key).open("rb") as model_file:
        return file_digest(model_file, "sha256").hexdigest()


def _open_version(key: str, version: str) -> ifcopenshell.file:
    model = ifcopenshell.open(key)
    if _version(key) != version:
        raise ValueError("The model file changed while being opened; retry with the current file.")
    return model


def _ifc(key: str) -> tuple[str, ifcopenshell.file]:
    """Open the current version and keep a reference: an entity whose file object is
    garbage-collected points at freed memory, and touching it crashes the process.
    Re-opens when the file on disk changes (e.g. re-exported from the authoring tool)."""
    version = _version(key)
    cached = _files.get(key)
    if cached is None or cached[0] != version:
        cached = _files[key] = (version, _open_version(key, version))
    return cached


def _run(key: str, snapshot: tuple[str, ifcopenshell.file]) -> dict[str, Any]:
    version, model = snapshot
    results = build_results(load_model(key, ifc=model), load_ruleset())
    _results[key] = (version, results)
    return results


def _latest_results(key: str, snapshot: tuple[str, ifcopenshell.file]) -> dict[str, Any]:
    cached = _results.get(key)
    if cached is None or cached[0] != snapshot[0]:
        return _run(key, snapshot)
    return cached[1]


def _summary(res: dict[str, Any]) -> dict[str, Any]:
    return {
        "model": res["model"]["file_name"],
        "ruleset": res["ruleset"]["name"],
        "thresholds_verified": res["ruleset"]["verified"],
        "counts": res["summary"]["by_severity"],
        "issues": [{"id": f["id"], "rule": f["rule_id"], "severity": f["severity"],
                    "element": f["element"]["name"] or f["element"]["global_id"], "message": f["message"]}
                   for f in res["findings"] if f["severity"] != "pass"],
        "passed": sum(f["severity"] == "pass" for f in res["findings"]),
    }


@server.tool()
def check_model(path: str) -> dict[str, Any]:
    """Run both egress rules on an IFC file and return the counts and every non-passing finding.

    Use the finding ids with get_finding for details. If thresholds_verified is false,
    say so when reporting results: the limits are placeholders until a person checks them.
    """
    key = _key(path)
    return _summary(_run(key, _ifc(key)))


@server.tool()
def get_finding(path: str, finding_id: str) -> dict[str, Any]:
    """Full detail of one finding: measured vs required, the rule's citation and assumptions,
    and the element's current properties (so you can explain it and suggest a fix)."""
    key = _key(path)
    snapshot = _ifc(key)
    res = _latest_results(key, snapshot)
    f = next((f for f in res["findings"] if f["id"] == finding_id), None)
    if f is None:
        raise ValueError(f"No finding {finding_id}; run check_model again to refresh ids.")
    rule = next(r for r in res["ruleset"]["rules"] if r["id"] == f["rule_id"])
    el = snapshot[1].by_guid(f["element"]["global_id"])
    props = {"Name": el.Name}
    if el.is_a("IfcDoor"):
        props.update(OverallWidth=el.OverallWidth, OverallHeight=el.OverallHeight,
                     Pset_DoorCommon=uel.get_pset(el, "Pset_DoorCommon") or None)
    return {"finding": {k: v for k, v in f.items() if k != "geometry"},
            "rule": {"title": rule["title"], "parameters": rule["parameters"], "citation": rule["citation"],
                     "assumptions": rule["assumptions"]},
            "element_properties": props}


@server.tool()
def list_doors(path: str, only_exit_candidates: bool = False) -> list[dict[str, Any]]:
    """Every door with its width, whether it counts as an exit and why, a width estimate from its
    geometry, its fire rating, and - for unmarked doors - reasons it may be an exit (e.g. no space on
    one side, opens into a stair). Use the reasons as evidence when proposing FireExit fixes."""
    model = load_model(_key(path))
    rows = []
    for st in model.storeys:
        hints = {c["global_id"]: c for c in exit_candidates(st)}
        for d in st.doors:
            c = hints.get(d.global_id)
            if only_exit_candidates and c is None:
                continue
            rows.append({"global_id": d.global_id, "name": d.name, "storey": st.name, "width_mm": d.width_mm,
                         "width_source": d.width_source,
                         "geometry_width_mm": round(d.geometry_width_mm) if d.geometry_width_mm else None,
                         "fire_rating": d.fire_rating, "is_exit": d.is_exit, "exit_reason": d.exit_reason,
                         "exit_candidate_reasons": c["reasons"] if c else []})
    return rows


@server.tool()
def propose_fix(path: str, global_id: str, property: str, value: str, reason: str) -> dict[str, Any]:
    """Record a proposed property change for the user to review. Nothing is written.

    property: one of "OverallWidth" (value in mm), "Pset_DoorCommon.FireExit" or
    "Pset_DoorCommon.IsExternal" (value "true"/"false"). Design changes such as moving
    walls are out of scope: describe those to the user instead.
    """
    key = _key(path)
    version, model = _ifc(key)
    el = model.by_guid(global_id)
    kind = EDITABLE.get((el.is_a(), property))
    if kind is None:
        allowed = ", ".join(f"{t}.{p}" for t, p in EDITABLE)
        raise ValueError(f"{el.is_a()}.{property} is not editable here. Allowed: {allowed}.")
    if kind == "length_mm":
        new = float(value)
        if not 500 <= new <= 3000:
            raise ValueError("A door width must be between 500 and 3000 mm.")
        scale_mm = uunit.calculate_unit_scale(model) * 1000
        current = round(el.OverallWidth * scale_mm, 1) if el.OverallWidth else None  # shown in mm, like `new`
    else:
        new = str(value).strip().lower() in ("true", "1", "yes")
        pset_name, prop = property.split(".")
        current = (uel.get_pset(el, pset_name) or {}).get(prop)
    pid = f"P{next(_ids):03d}"
    _proposals[pid] = {"id": pid, "path": key, "version": version, "global_id": global_id, "element": el.Name,
                       "property": property, "unit": "mm" if kind == "length_mm" else None,
                       "current": current, "new": new, "reason": reason}
    return {k: v for k, v in _proposals[pid].items() if k != "version"}


@server.tool()
def apply_fixes(path: str, proposal_ids: list[str], confirm: bool = False, output_path: str | None = None) -> dict[str, Any]:
    """Write the listed proposals to a NEW IFC file and re-run the checks on it.

    Only call with confirm=true after the user has seen the proposals and said yes.
    The input file is never modified; output defaults to <name>.fixed.ifc next to it.
    """
    key = _key(path)
    chosen = [_proposals[p] for p in proposal_ids if p in _proposals and _proposals[p]["path"] == key]
    if not chosen:
        raise ValueError("No matching proposals for this model.")
    if not confirm:
        return {"written": False, "message": "Not written. Show these changes to the user and ask for confirmation.",
                "proposals": [{k: v for k, v in p.items() if k != "version"} for p in chosen]}
    version = _version(key)
    if any(p["version"] != version for p in chosen):
        raise ValueError("The model file changed after these proposals were made; run check_model and propose again.")
    out = Path(output_path).expanduser().resolve() if output_path else Path(key).with_suffix(".fixed.ifc")
    if str(out) == key:
        raise ValueError("Refusing to overwrite the original model; choose a different output_path.")
    model = _open_version(key, version)  # edit a fresh instance, leaving the cached model intact
    before = _latest_results(key, (version, model))
    to_model_units = 1 / (uunit.calculate_unit_scale(model) * 1000)  # mm -> model length unit
    for p in chosen:
        el = model.by_guid(p["global_id"])
        if p["property"] == "OverallWidth":
            ifcopenshell.api.attribute.edit_attributes(model, product=el, attributes={"OverallWidth": p["new"] * to_model_units})
        else:
            pset_name, prop = p["property"].split(".")
            ifcopenshell.api.pset.edit_pset(model, pset=own_pset(model, el, pset_name), properties={prop: p["new"]})
    if _version(key) != version:
        raise ValueError("The model file changed while applying these proposals; run check_model and propose again.")
    out = str(write_new_model(model, out, next_free=True))
    after = _run(out, _ifc(out))
    applied = [{k: v for k, v in p.items() if k != "version"} for p in chosen]
    return {"written": True, "output_path": out, "applied": applied,
            "before": before["summary"]["by_severity"], "after": after["summary"]["by_severity"],
            "remaining_issues": _summary(after)["issues"]}


@server.tool()
def explain_rules() -> dict[str, Any]:
    """The active ruleset: each rule's thresholds, the clause and page they come from, and the assumptions."""
    return load_ruleset()


if __name__ == "__main__":
    server.run()
