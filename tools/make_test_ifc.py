"""Build synthetic IFC4 fixtures from metre-based JSON floor plans."""

from __future__ import annotations

import argparse
import json
import sys
from math import hypot
from pathlib import Path

from ifcopenshell.api import aggregate, context, feature, geometry, profile, project, pset, root, spatial, unit
from ifcopenshell.util.placement import a2p

SYNTHETIC_DIR = Path(__file__).resolve().parents[1] / "samples" / "synthetic"
NOMINAL_DOOR_WIDTH = 0.80
UP = (0.0, 0.0, 1.0)
EAST = (1.0, 0.0, 0.0)


def add_source_object(model, ifc_class, source_id, *, name=None, predefined_type=None):
    element = root.create_entity(
        model, ifc_class=ifc_class, name=name or source_id, predefined_type=predefined_type
    )
    source = pset.add_pset(model, product=element, name="EgressTest")
    pset.edit_pset(model, pset=source, properties={"SourceId": source_id})
    return element


def assign_extrusion(model, body, element, footprint, height):
    representation = geometry.add_profile_representation(
        model, context=body, profile=footprint, depth=height, cardinal_point=None
    )
    geometry.assign_representation(model, product=element, representation=representation)


def assign_box(model, body, element, width, thickness, height):
    rectangle = profile.add_parameterized_profile(model, ifc_class="IfcRectangleProfileDef")
    rectangle.XDim = width
    rectangle.YDim = thickness
    assign_extrusion(model, body, element, rectangle, height)


def add_storey(model, building, body, floor):
    elevation = floor["elevation"]
    height = floor["height"]
    storey = root.create_entity(model, ifc_class="IfcBuildingStorey", name=floor["name"])
    storey.Elevation = elevation
    aggregate.assign_object(model, products=[storey], relating_object=building)
    geometry.edit_object_placement(model, product=storey, matrix=a2p((0, 0, elevation), UP, EAST))

    walls = {}
    for spec in floor["walls"]:
        x, y = spec["start"]
        end_x, end_y = spec["end"]
        axis = (end_x - x, end_y - y, 0.0)
        length = hypot(*axis[:2])
        if length == 0:
            raise ValueError(f"Wall {spec['id']} has coincident endpoints")
        thickness = spec["thickness"]
        wall = add_source_object(model, "IfcWall", spec["id"])
        spatial.assign_container(model, products=[wall], relating_structure=storey)
        # The wall API extrudes from local Y=0 to Y=thickness.
        representation = geometry.add_wall_representation(
            model, context=body, length=length, height=height, thickness=thickness,
            offset=-thickness / 2,
        )
        geometry.assign_representation(model, product=wall, representation=representation)
        geometry.edit_object_placement(model, product=wall, matrix=a2p((x, y, elevation), UP, axis))
        walls[spec["id"]] = wall, axis, thickness

    for spec in floor["spaces"]:
        space = add_source_object(model, "IfcSpace", spec["id"], name=spec["name"])
        space.LongName = spec["long_name"]
        aggregate.assign_object(model, products=[space], relating_object=storey)
        polygon = spec["polygon"]
        if polygon[0] != polygon[-1]:
            polygon = [*polygon, polygon[0]]
        footprint = profile.add_arbitrary_profile(model, profile=polygon)
        assign_extrusion(model, body, space, footprint, height)
        geometry.edit_object_placement(
            model, product=space, matrix=a2p((0, 0, elevation), UP, EAST)
        )

    for spec in floor["doors"]:
        wall, axis, thickness = walls[spec["wall"]]
        add_door(model, body, storey, wall, axis, thickness, spec)


def add_door(model, body, storey, wall, axis, thickness, spec):
    source_id = spec["id"]
    width = spec["width"]
    height = spec["height"]
    body_width = NOMINAL_DOOR_WIDTH if width is None else width
    placement = a2p((*spec["center"], storey.Elevation), UP, axis)

    opening = add_source_object(model, "IfcOpeningElement", f"OPEN-{source_id}", predefined_type="OPENING")
    # Extend the void past both wall faces for a reliable geometric subtraction.
    assign_box(model, body, opening, body_width, thickness + 0.02, height)
    feature.add_feature(model, feature=opening, element=wall)
    geometry.edit_object_placement(model, product=opening, matrix=placement)

    door = add_source_object(model, "IfcDoor", source_id, name=spec["name"], predefined_type="DOOR")
    door.OverallHeight = height
    if width is not None:
        door.OverallWidth = width
    assign_box(model, body, door, body_width, thickness, height)
    spatial.assign_container(model, products=[door], relating_structure=storey)
    feature.add_filling(model, opening=opening, element=door)
    # The placement API uses the void/fill relationships to choose the local parent.
    geometry.edit_object_placement(model, product=door, matrix=placement)
    common = pset.add_pset(model, product=door, name="Pset_DoorCommon")
    pset.edit_pset(
        model, pset=common, properties={"IsExternal": spec["is_external"], "FireExit": spec["fire_exit"]}
    )


def build_ifc(source_path: Path, output_path: Path | None = None) -> Path:
    """Build one model, writing beside the source unless an output path is supplied."""
    if output_path is None:
        output_path = source_path.with_suffix(".ifc")
    plan = json.loads(source_path.read_text(encoding="utf-8"))
    if plan["units"] != "m":
        raise ValueError("Floor plans must use metres (units must be 'm')")
    if not plan["storeys"]:
        raise ValueError("A floor plan must have at least one storey")

    model = project.create_file(version="IFC4")
    ifc_project = root.create_entity(model, ifc_class="IfcProject", name=plan["name"])
    # assign_unit() with no arguments would select millimetres for length.
    unit.assign_unit(
        model,
        units=[unit.add_si_unit(model, unit_type=kind) for kind in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT")],
    )
    model_context = context.add_context(model, context_type="Model")
    body = context.add_context(
        model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW",
        parent=model_context,
    )
    site = root.create_entity(model, ifc_class="IfcSite", name="Site")
    building = root.create_entity(model, ifc_class="IfcBuilding", name=plan["name"])
    aggregate.assign_object(model, products=[site], relating_object=ifc_project)
    geometry.edit_object_placement(model, product=site)
    aggregate.assign_object(model, products=[building], relating_object=site)
    geometry.edit_object_placement(model, product=building)
    for floor in plan["storeys"]:
        add_storey(model, building, body, floor)

    # Reserve a new filename exclusively before passing it to the IFC writer.
    output_path.touch(exist_ok=False)
    model.write(output_path)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("floor_plan", type=Path, nargs="?", help="JSON floor plan")
    inputs.add_argument("--all", action="store_true", help="build all JSON plans in samples/synthetic")
    args = parser.parse_args()

    plans = sorted(SYNTHETIC_DIR.glob("*.json")) if args.all else [args.floor_plan]
    had_error = False
    for plan in plans:
        try:
            print(f"Wrote {build_ifc(plan)}")
        except (OSError, ValueError, KeyError) as error:
            had_error = True
            print(f"{plan}: {error}", file=sys.stderr)
    return int(had_error)


if __name__ == "__main__":
    raise SystemExit(main())
