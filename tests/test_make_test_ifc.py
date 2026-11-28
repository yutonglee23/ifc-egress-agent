import json
from pathlib import Path

import ifcopenshell
import pytest
from ifcopenshell.util.element import get_container, get_pset
from ifcopenshell.util.placement import get_local_placement

from tools.make_test_ifc import build_ifc

SYNTHETIC_DIR = Path(__file__).resolve().parents[1] / "samples" / "synthetic"


@pytest.mark.parametrize(
    "name, counts, widths, exits",
    [
        pytest.param(
            "office_l1",
            (1, 9, 6, 7, 7),
            {"D-01": 0.9, "D-02": 0.9, "D-03": 0.9, "D-04": 0.9, "D-05": None,
             "E-01": 1.05, "E-02": 0.75},
            {"E-01", "E-02"},
            id="office",
        ),
        pytest.param(
            "dead_end_l1",
            (1, 9, 6, 6, 6),
            {"D-01": 0.9, "D-02": 0.9, "D-03": 0.9, "D-04": 0.9, "D-05": 0.9, "E-01": 0.70},
            {"E-01"},
            id="dead-end",
        ),
    ],
)
def test_build_ifc(tmp_path, name, counts, widths, exits):
    source_path = SYNTHETIC_DIR / f"{name}.json"
    output_path = tmp_path / f"{name}.ifc"
    build_ifc(source_path, output_path)
    model = ifcopenshell.open(output_path)
    assert model.schema == "IFC4"
    classes = ("IfcBuildingStorey", "IfcWall", "IfcSpace", "IfcDoor", "IfcOpeningElement")
    assert tuple(len(model.by_type(kind)) for kind in classes) == counts
    assert all(product.GlobalId for product in model.by_type("IfcProduct"))

    ifc_project, = model.by_type("IfcProject")
    length_unit, = (unit for unit in ifc_project.UnitsInContext.Units if unit.UnitType == "LENGTHUNIT")
    assert (length_unit.is_a(), length_unit.Name, length_unit.Prefix) == ("IfcSIUnit", "METRE", None)
    storey, = model.by_type("IfcBuildingStorey")
    building = storey.Decomposes[0].RelatingObject
    site = building.Decomposes[0].RelatingObject
    assert building.is_a("IfcBuilding")
    assert site.is_a("IfcSite")
    assert site.Decomposes[0].RelatingObject == ifc_project
    assert all(space.Decomposes[0].RelatingObject == storey for space in model.by_type("IfcSpace"))

    walls = {get_pset(wall, "EgressTest", "SourceId"): wall for wall in model.by_type("IfcWall")}
    assert all(wall.Name == source_id and get_container(wall) == storey for source_id, wall in walls.items())
    doors = {get_pset(door, "EgressTest", "SourceId"): door for door in model.by_type("IfcDoor")}
    assert {source_id: door.OverallWidth for source_id, door in doors.items()} == widths

    floor = json.loads(source_path.read_text(encoding="utf-8"))["storeys"][0]
    for spec in floor["doors"]:
        source_id = spec["id"]
        door = doors[source_id]
        is_exit = source_id in exits
        assert get_pset(door, "Pset_DoorCommon", "IsExternal") is is_exit
        assert get_pset(door, "Pset_DoorCommon", "FireExit") is is_exit
        assert get_container(door) == storey
        assert door.Name == spec["name"]
        assert door.OverallHeight == spec["height"]

        opening = door.FillsVoids[0].RelatingOpeningElement
        assert get_pset(opening, "EgressTest", "SourceId") == f"OPEN-{source_id}"
        wall = opening.VoidsElements[0].RelatingBuildingElement
        assert wall == walls[spec["wall"]]
        door_placement = get_local_placement(door.ObjectPlacement)
        assert door_placement[:3, 3] == pytest.approx([*spec["center"], floor["elevation"]])
        assert door_placement[:3, 0] == pytest.approx(get_local_placement(wall.ObjectPlacement)[:3, 0])
        assert get_local_placement(opening.ObjectPlacement) == pytest.approx(door_placement)
        solid, = door.Representation.Representations[0].Items
        assert solid.SweptArea.XDim == (0.80 if widths[source_id] is None else widths[source_id])
