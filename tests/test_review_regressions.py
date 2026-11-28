"""Regression tests for the false passes and unsafe edits found in the independent review (prompts/codex/R1_review.md)."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.util.element as ue
import jsonschema
import pytest
from shapely.geometry import LineString, box

from egress import mcp_server as m
from egress.ifc_loader import BuildingModel, Door, Space, Storey, Wall, _polygonal, load_model
from egress.report import build_results, check_file
from egress.rules import door_width, travel_distance
from egress.ruleset import load_ruleset

ROOT = Path(__file__).resolve().parent.parent
TD = {"max_deadend_m": 18, "max_travel_two_or_more_exits_m": 36, "warning_ratio": 0.9,
      "grid_cell_m": 0.25, "max_grid_cells": 250000, "nominal_door_width_mm": 800, "space_gap_tolerance_m": 0.3}


def wall(i, a, b):
    return Wall(f"W{i}", None, "S1", LineString([a, b]).buffer(0.1))


def door(gid, centre, axis, exit_=False, width=900):
    x, y = centre
    h = width / 2000
    line = [(x - h, y), (x + h, y)] if axis == "x" else [(x, y - h), (x, y + h)]
    return Door(gid, gid, "S1", centre, line, 0.2, width, "OverallWidth", width, exit_, "FireExit" if exit_ else None)


def sev(findings, gid):
    return next(f["severity"] for f in findings if f["element"]["global_id"] == gid)


def box_room(gid, name, x0, y0, x1, y1):
    g = box(x0, y0, x1, y1)
    return Space(gid, gid, name, "S1", g, area_m2=g.area)


def test_partly_reachable_space_fails():
    """One IfcSpace split by a full wall; only its left half has a door to the exit."""
    room = box_room("R", "Split room", 0.1, 0.1, 19.9, 5.9)
    walls = [wall(0, (0, 0), (20, 0)), wall(1, (0, 6), (20, 6)), wall(2, (0, 0), (0, 6)),
             wall(3, (20, 0), (20, 6)), wall(4, (10, 0), (10, 6))]
    st = Storey("S1", "L1", 0.0, spaces=[room], doors=[door("E", (0, 3), "y", exit_=True)], walls=walls)
    res = travel_distance.check_storey(st, TD)
    f = next(f for f in res.findings if f["element"]["global_id"] == "R")
    assert f["severity"] == "fail" and "no walking route" in f["message"]
    assert 9 < res.max_travel["R"] < 11


def test_isolated_fragment_fails_even_if_every_cell_touches_a_blocked_cell():
    room = box_room("R", "Room", 0, 0, 5, 5)
    room.footprint = room.footprint.union(box(10, 1, 10.5, 1.5))
    st = Storey("S1", "L1", 0, spaces=[room], doors=[door("E", (0, 2.5), "y", exit_=True)],
                walls=[wall(0, (0, 0), (0, 5))])
    (result,) = travel_distance.check_storey(st, TD).findings
    assert result["severity"] == "fail"
    assert min(x for x, _ in result["geometry"]["coords"]) == 10


def test_space_polygon_keeps_fragments_smaller_than_005_m2():
    footprint = box(0, 0, 5, 5).union(box(10, 1, 10.2, 1.2))
    assert _polygonal(footprint).equals(footprint)


@pytest.mark.parametrize("tail_end, expected", [(7, "pass"), (12, "fail")])
def test_wall_edge_tolerance_is_capped_for_a_partly_reachable_polygon(tail_end, expected):
    room = box_room("R", "Room", 0, 0, 5, 5)
    room.footprint = room.footprint.union(box(5, 2.5, tail_end, 2.75))
    walls = [wall(0, (0, 0), (0, 5)), wall(1, (6, 2), (6, 3))]
    st = Storey("S1", "L1", 0, spaces=[room], doors=[door("E", (0, 2.5), "y", exit_=True)], walls=walls)
    assert sev(travel_distance.check_storey(st, TD).findings, "R") == expected


def test_multipart_space_reports_the_longest_distance_and_the_worst_ratio():
    room = box_room("R", "Split room", 0, 0, 23, 6)
    room.footprint = room.footprint.union(box(30, 0, 62, 6))
    walls = [wall(0, (0, 0), (0, 6)), wall(1, (30, 0), (30, 6))]
    exits = [door("E1", (0, 3), "y", exit_=True), door("E2", (30, 2), "y", exit_=True),
             door("E3", (30, 4), "y", exit_=True)]
    st = Storey("S1", "L1", 0, spaces=[room], doors=exits, walls=walls)
    report = build_results(BuildingModel("multipart.ifc", "IFC4", None, [st], {}, []), load_ruleset())
    (result,) = [f for f in report["findings"] if f["rule_id"] == "travel_distance"]
    (space,) = report["storeys"][0]["spaces"]
    assert result["severity"] == "fail"
    assert result["required"]["value"] == 18
    assert 22 < result["measured"]["value"] < 24
    assert 31 < space["max_travel_m"] < 33
    assert all(x < 24 for x, _ in result["geometry"]["coords"])


def test_report_exposes_space_parts_and_counts_only_connected_exits():
    room = box_room("R", "Room", 0, 0, 6, 5)
    fragment = box(12, 1, 12.2, 1.2)
    room.footprint = room.footprint.union(fragment)
    terrace = box_room("T", "Terrace", 20, 0, 24, 5)
    walls = [wall(0, (0, 0), (0, 5)), wall(1, (20, 0), (20, 5))]
    doors = [door("E", (0, 2.5), "y", exit_=True), door("T1", (20, 2.5), "y", exit_=True)]
    st = Storey("S1", "L1", 0, spaces=[room, terrace], walls=walls, doors=doors)
    result = build_results(BuildingModel("t.ifc", "IFC4", None, [st], {}, ["Load warning"]), load_ruleset())
    (storey,) = result["storeys"]
    space = next(s for s in storey["spaces"] if s["id"] == "R")
    assert len(space["parts"]) == 2
    assert space["polygon"] in space["parts"] and max(x for x, _ in space["polygon"]) == 6
    assert max(x for part in space["parts"] for x, _ in part) == 12.2
    assert sum(d["is_exit"] for d in storey["doors"]) == 2
    assert storey["exits_connected"] == 1
    schema = json.loads((ROOT / "contracts" / "results.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(result, schema)


def test_exit_outside_the_walkable_area_does_not_relax_the_limit():
    room = box_room("R", "Long room", 0.1, 0.1, 21.9, 5.9)
    walls = [wall(0, (0, 0), (22, 0)), wall(1, (0, 6), (22, 6)), wall(2, (0, 0), (0, 6)), wall(3, (22, 0), (22, 6))]
    stray = door("STRAY", (60, 60), "x", exit_=True)  # marked as an exit but nowhere near a space
    st = Storey("S1", "L1", 0.0, spaces=[room], doors=[door("E", (0, 3), "y", exit_=True), stray], walls=walls)
    res = travel_distance.check_storey(st, TD)
    f = next(f for f in res.findings if f["element"]["global_id"] == "R")
    assert f["required"]["value"] == 18 and f["severity"] == "fail"  # ~22 m, single real exit
    assert sev(res.findings, "STRAY") == "data_issue"


def test_exit_body_outside_a_wall_cannot_punch_an_opening():
    room = box_room("R", "Long room", 0.1, 0.1, 22.9, 5.9)
    walls = [wall(0, (0, 0), (0, 6)), wall(1, (23, 0), (23, 6))]
    exits = [door("E", (0, 3), "y", exit_=True), door("STRAY", (23.375, 3), "y", exit_=True)]
    res = travel_distance.check_storey(Storey("S1", "L1", 0, spaces=[room], doors=exits, walls=walls), TD)
    assert sev(res.findings, "STRAY") == "data_issue"
    assert sev(res.findings, "R") == "fail"


def test_door_opens_its_host_wall_only():
    a = box_room("A", "Room A", 0, 0, 5.25, 5)
    b = box_room("B", "Room B", 5.25, 0, 10, 5)
    walls = [wall(0, (0, 0), (0, 5)), wall(1, (5, 0), (5, 5)),
             wall(2, (5.375, 0), (5.375, 5))]
    doors = [door("E", (0, 2.5), "y", exit_=True), door("D", (5, 2.5), "y")]
    res = travel_distance.check_storey(Storey("S1", "L1", 0, spaces=[a, b], doors=doors, walls=walls), TD)
    assert sev(res.findings, "B") == "fail"


def test_exit_opening_inside_the_grid_needs_a_walkable_interior():
    room = box_room("R", "Room", 0, 0, 5, 5)
    terrace = box_room("T", "Terrace", 7, 0, 11, 5)
    # A separate terrace is inside the grid extent if it also has an enclosing wall.
    st = Storey("S1", "L1", 0.0, spaces=[room, terrace], doors=[door("E", (7, 3), "y", exit_=True)],
                walls=[wall(0, (7, 0), (7, 5)), wall(1, (11, 0), (11, 5))])
    res = travel_distance.check_storey(st, TD)
    assert sev(res.findings, "E") == "data_issue"
    assert res.field is None and "no marked exit connects" in res.unmeasured["R"]


def test_routes_do_not_pass_through_lift_shafts():
    a, lift, b = box_room("A", "Room A", 0.1, 0.1, 4.9, 4.9), box_room("L", "Lift", 5.1, 0.1, 6.9, 4.9), box_room("B", "Room B", 7.1, 0.1, 11.9, 4.9)
    walls = [wall(0, (0, 0), (12, 0)), wall(1, (0, 5), (12, 5)), wall(2, (0, 0), (0, 5)), wall(3, (12, 0), (12, 5)),
             wall(4, (5, 0), (5, 5)), wall(5, (7, 0), (7, 5))]
    doors = [door("E", (0, 2.5), "y", exit_=True), door("D1", (5, 2.5), "y"), door("D2", (7, 2.5), "y")]
    res = travel_distance.check_storey(Storey("S1", "L1", 0.0, spaces=[a, lift, b], doors=doors, walls=walls), TD)
    assert sev(res.findings, "B") == "fail"  # B's only way out is through the shaft
    assert "L" in res.skipped


@pytest.mark.parametrize("overlapping_space", [False, True])
def test_shaft_survives_door_openings_and_overlapping_space_outlines(overlapping_space):
    a = box_room("A", "Room A", 0.1, 0.1, 5.9 if overlapping_space else 4.9, 4.9)
    lift = box_room("L", "Lift shaft", 5.1, 0.1, 5.9, 4.9)
    b = box_room("B", "Room B", 6.1, 0.1, 10.9, 4.9)
    walls = [wall(0, (0, 0), (0, 5)), wall(1, (5, 0), (5, 5)), wall(2, (6, 0), (6, 5))]
    doors = [door("E", (0, 2.5), "y", exit_=True), door("D1", (5, 2.5), "y"), door("D2", (6, 2.5), "y")]
    res = travel_distance.check_storey(Storey("S1", "L1", 0, spaces=[a, lift, b], walls=walls, doors=doors), TD)
    assert (res.field.index[res.grid.mask(lift.footprint)] == -1).all()
    assert sev(res.findings, "B") == "fail"


def test_door_without_geometry_does_not_open_walls():
    a, b = box_room("A", "Room A", 0.1, 0.1, 4.9, 4.9), box_room("B", "Room B", 5.1, 0.1, 9.9, 4.9)
    walls = [wall(0, (0, 0), (10, 0)), wall(1, (0, 5), (10, 5)), wall(2, (0, 0), (0, 5)), wall(3, (10, 0), (10, 5)), wall(4, (5, 0), (5, 5))]
    ghost = Door("G", "G", "S1", (5, 2.5), None, None, 900, "OverallWidth", None, False, None)
    st = Storey("S1", "L1", 0.0, spaces=[a, b], doors=[door("E", (0, 2.5), "y", exit_=True), ghost], walls=walls)
    res = travel_distance.check_storey(st, TD)
    assert sev(res.findings, "B") == "fail" and sev(res.findings, "G") == "data_issue"


def test_unknown_space_area_blocks_a_pass_but_not_a_fail():
    known = box_room("K", "Known", 0, 0, 15, 12)  # 180 m2 -> 20 people -> 750 mm
    unknown = Space("U", "U", "No geometry", "S1", None)  # its area might push the band up
    p = load_ruleset()["rules"][0]["parameters"]
    for width, expected in ((800, "data_issue"), (700, "fail")):
        st = Storey("S1", "L1", 0.0, spaces=[known, unknown], doors=[door("E", (0, 6), "y", exit_=True, width=width)])
        out = door_width.check(BuildingModel("t", "IFC4", None, [st], {}, []), p)
        assert sev(out, "E") == expected


def test_capacity_below_table_is_a_lower_bound_when_area_is_missing():
    known = box_room("K", "Known", 0, 0, 6, 3)  # 18 m² -> 2 people
    unknown = Space("U", "U", None, "S1", None)
    p = load_ruleset()["rules"][0]["parameters"]
    st = Storey("S1", "L1", 0, spaces=[known, unknown], doors=[door("E", (0, 1.5), "y", exit_=True, width=800)])
    model = BuildingModel("t", "IFC4", None, [st], {}, [])
    (result,) = door_width.check(model, p)
    assert result["severity"] == "data_issue" and result["required"] is None
    unknown.area_m2 = 360
    (result,) = door_width.check(model, p)
    assert result["severity"] == "fail" and result["required"]["value"] == 850


def test_unmeasured_spaces_are_not_reported_as_passing():
    st = Storey("S1", "L1", 0.0, spaces=[box_room("R", "Room", 0, 0, 5, 5)], doors=[door("D", (5, 2.5), "y")])
    res = build_results(BuildingModel("t", "IFC4", None, [st], {}, []), load_ruleset())
    (space,) = res["storeys"][0]["spaces"]
    assert space["checked"] is False and space["status"] == "data_issue" and "no exit" in space["note"]


def test_no_marked_exits_reports_each_candidate_and_its_reasons():
    first = door("D1", (0, 1), "y")
    second = door("D2", (0, 4), "y")
    for candidate in (first, second):
        candidate.name = "Repeated door type"
        candidate.host_wall_external = True
    unnamed = door("D3", (3, 5), "x")
    unnamed.name = None
    st = Storey("S1", "L1", 0, spaces=[box_room("R", "Room", 0, 0, 5, 5)],
                doors=[first, second, unnamed, door("D4", (2, 2), "y")])
    results = build_results(BuildingModel("t", "IFC4", None, [st], {}, []), load_ruleset())
    (issue,) = results["findings"]
    assert issue["severity"] == "data_issue"
    assert "no exit doors are marked" in issue["message"]
    outside = "no space on one side (opens to the outside or to an unmodelled area)"
    assert issue["related_elements"] == [
        {"global_id": d.global_id, "name": d.name,
         "note": outside + "; in an external wall (Pset_WallCommon.IsExternal)"}
        for d in (first, second)
    ] + [{"global_id": "D3", "name": None, "note": outside}]
    assert results["storeys"][0]["exits_connected"] == 0
    schema = json.loads((ROOT / "contracts" / "results.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(results, schema)


@pytest.fixture()
def office(tmp_path) -> Path:
    src = ROOT / "samples" / "synthetic" / "office_l1.json"
    shutil.copy(src, tmp_path / src.name)
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_test_ifc.py"), str(tmp_path / src.name)], check=True)
    return tmp_path / "office_l1.ifc"


def test_results_do_not_change_when_the_building_is_moved_up(office, tmp_path):
    model = ifcopenshell.open(str(office))
    loc = model.by_type("IfcBuilding")[0].ObjectPlacement.RelativePlacement.Location
    loc.Coordinates = (0.0, 0.0, 100.0)
    moved = tmp_path / "moved.ifc"
    model.write(str(moved))
    dist = lambda r: {f["element"]["name"]: f["measured"]["value"] for f in r["findings"] if f["rule_id"] == "travel_distance"}
    assert dist(check_file(moved)) == dist(check_file(office))


def test_storey_without_placement_uses_the_world_height_of_its_spaces(tmp_path):
    source = ROOT / "samples" / "synthetic" / "dead_end_l1.ifc"
    model = ifcopenshell.open(source)
    (storey_entity,) = model.by_type("IfcBuildingStorey")
    storey_entity.ObjectPlacement = None
    storey_entity.Elevation = 0.0
    loc = model.by_type("IfcBuilding")[0].ObjectPlacement.RelativePlacement.Location
    loc.Coordinates = (0.0, 0.0, 100.0)
    moved = tmp_path / "moved_without_storey_placement.ifc"
    model.write(moved)

    (storey,) = load_model(moved).storeys
    assert storey.elevation == pytest.approx(100)
    assert check_file(moved)["findings"] == check_file(source)["findings"]


def test_unassigned_doors_and_spaces_are_data_issues(office, tmp_path):
    model = ifcopenshell.open(office)
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuildingStorey", name="Level 2")
    (building,) = model.by_type("IfcBuilding")
    d = next(d for d in model.by_type("IfcDoor") if d.Name == "Exit North")
    s = next(s for s in model.by_type("IfcSpace") if s.Name == "101")
    ifcopenshell.api.spatial.assign_container(model, products=[d], relating_structure=building)
    ifcopenshell.api.aggregate.assign_object(model, products=[s], relating_object=building)
    path = tmp_path / "unassigned.ifc"
    model.write(path)

    result = check_file(path)
    assert "__unassigned__" not in {st["id"] for st in result["storeys"]}
    issues = [f for f in result["findings"] if f["element"]["global_id"] in (d.GlobalId, s.GlobalId)]
    assert len(issues) == 2
    assert {f["element"]["global_id"] for f in issues} == {d.GlobalId, s.GlobalId}
    assert all(f["severity"] == "data_issue" and f["element"]["storey_id"] is None for f in issues)
    assert result["model"]["warnings"] == load_model(path).load_warnings
    assert any("not in any storey" in warning for warning in result["model"]["warnings"])


def test_door_width_quantity_in_decametres(office, tmp_path):
    model = ifcopenshell.open(office)
    d = next(d for d in model.by_type("IfcDoor") if d.Name == "D05")
    qto = ifcopenshell.api.pset.add_qto(model, product=d, name="Qto_DoorBaseQuantities")
    unit = model.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="DECA", Name="METRE")
    qto.Quantities = [model.create_entity("IfcQuantityLength", Name="Width", Unit=unit, LengthValue=0.09)]
    path = tmp_path / "decametres.ifc"
    model.write(path)
    (storey,) = load_model(path).storeys
    result = next(d for d in storey.doors if d.name == "D05")
    assert result.width_mm == pytest.approx(900)
    assert result.width_source == "Qto_DoorBaseQuantities.Width"


@pytest.mark.parametrize("explicit", [True, False])
def test_space_area_quantity_in_square_centimetres(office, tmp_path, explicit):
    model = ifcopenshell.open(office)
    s = next(s for s in model.by_type("IfcSpace") if s.Name == "101")
    s.Representation = None
    qto = ifcopenshell.api.pset.add_qto(model, product=s, name="Qto_SpaceBaseQuantities")
    unit = model.create_entity("IfcSIUnit", UnitType="AREAUNIT", Prefix="CENTI", Name="SQUARE_METRE")
    if not explicit:
        assignment = model.by_type("IfcProject")[0].UnitsInContext
        assignment.Units = [u for u in assignment.Units if u.UnitType != "AREAUNIT"] + [unit]
    qto.Quantities = [model.create_entity("IfcQuantityArea", Name="NetFloorArea",
                                          Unit=unit if explicit else None, AreaValue=20000.0)]
    path = tmp_path / "square_centimetres.ifc"
    model.write(path)
    (storey,) = load_model(path).storeys
    result = next(s for s in storey.spaces if s.name == "101")
    assert result.area_m2 == pytest.approx(2)
    assert result.area_source == "Qto_SpaceBaseQuantities.NetFloorArea"


def test_fills_voids_identifies_the_host_when_a_door_body_is_offset(office, tmp_path):
    model = ifcopenshell.open(str(office))
    exit_door = next(d for d in model.by_type("IfcDoor") if d.Name == "Exit North")
    (filling,) = exit_door.FillsVoids
    (void,) = filling.RelatingOpeningElement.VoidsElements
    location = exit_door.ObjectPlacement.RelativePlacement.Location
    x, y, z = location.Coordinates
    location.Coordinates = (x, y + 0.3, z)
    path = tmp_path / "offset.ifc"
    model.write(path)

    (storey,) = load_model(path).storeys
    d = next(d for d in storey.doors if d.global_id == exit_door.GlobalId)
    host = next(w for w in storey.walls if w.global_id == void.RelatingBuildingElement.GlobalId)
    assert d.footprint.disjoint(host.footprint)
    assert host.global_id in d.host_wall_ids
    assert not any(f["element"]["global_id"] == d.global_id
                   for f in travel_distance.check_storey(storey, TD).findings)


def test_wall_geometry_can_live_in_its_aggregated_parts(office, tmp_path):
    model = ifcopenshell.open(str(office))
    parent = next(w for w in model.by_type("IfcWall") if w.Name == "W-C1")
    part = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuildingElementPart")
    ifcopenshell.api.aggregate.assign_object(model, products=[part], relating_object=parent)
    part.ObjectPlacement = parent.ObjectPlacement
    part.Representation = parent.Representation
    parent.Representation = None
    assembled = tmp_path / "assembled.ifc"
    model.write(assembled)

    (storey,) = load_model(assembled).storeys
    drawn_wall = next(w for w in storey.walls if w.global_id == parent.GlobalId)
    assert drawn_wall.footprint.bounds == pytest.approx((0, 4.9, 24, 5.1))
    assert (drawn_wall.z_min, drawn_wall.z_max) == pytest.approx((0, 3))
    assert check_file(assembled)["summary"] == check_file(office)["summary"]


def test_only_parts_intersecting_the_walking_band_block_routes():
    a = box_room("A", "Room A", 0, 0, 5, 5)
    b = box_room("B", "Room B", 5, 0, 10, 5)
    low = box(4.9, 0, 5.1, 2)
    high = box(4.9, 2, 5.1, 5)
    assembled = Wall("W", None, "S1", low.union(high), 0, 3, [(low, 0, 3), (high, 2, 3)])
    st = Storey("S1", "L1", 0.0, spaces=[a, b], walls=[assembled, wall(0, (0, 0), (0, 5))],
                doors=[door("E", (0, 3), "y", exit_=True)])
    res = travel_distance.check_storey(st, TD)
    assert sev(res.findings, "B") == "pass"


def test_reported_path_keeps_a_turn_around_a_partition():
    partition = box(2.15, 0, 2.25, 2.25)
    room = box_room("R", "Room", 0, 0, 6, 6)
    st = Storey("S1", "L1", 0.0, spaces=[room], walls=[Wall("W", None, "S1", partition), wall(0, (0, 0), (0, 6))],
                doors=[door("E", (0, 3), "y", exit_=True)])
    (result,) = travel_distance.check_storey(st, TD).findings
    assert LineString(result["geometry"]["coords"]).disjoint(partition)


def test_grid_route_does_not_clip_a_door_jamb():
    partition = box(2.025, 0, 2.175, 6)
    room = box_room("R", "Room", 0, 0, 6, 6)
    st = Storey("S1", "L1", 0.0, spaces=[room], walls=[Wall("W", None, "S1", partition), wall(0, (0, 0), (0, 6))],
                doors=[door("E", (0, 2.5), "y", exit_=True), door("D", (2.1, 1), "y", width=800)])
    (result,) = travel_distance.check_storey(st, TD).findings
    solid = partition.difference(box(2, 0.6, 2.2, 1.4))
    assert LineString(result["geometry"]["coords"]).disjoint(solid)


@pytest.mark.parametrize("kind, reachable", [("opening", True), ("raised", False), ("recess", False), ("window", False)])
def test_only_floor_level_unfilled_through_openings_connect_rooms(office, tmp_path, kind, reachable):
    model = ifcopenshell.open(str(office))
    d = next(d for d in model.by_type("IfcDoor") if d.Name == "D01")
    (filling,) = d.FillsVoids
    opening = filling.RelatingOpeningElement
    if kind == "window":
        filling.RelatedBuildingElement = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWindow")
    else:
        model.remove(filling)
    model.remove(d)
    if kind == "raised":
        loc = opening.ObjectPlacement.RelativePlacement.Location
        x, y, z = loc.Coordinates
        loc.Coordinates = (x, y, z + 0.4)
    if kind == "recess":
        opening.PredefinedType = "RECESS"
    altered = tmp_path / f"{kind}.ifc"
    model.write(altered)

    results = check_file(altered)
    room = next(s for s in results["storeys"][0]["spaces"] if s["name"] == "101")
    assert (room["max_travel_m"] is not None) is reachable
    assert all(d["name"] != "D01" for d in results["storeys"][0]["doors"])


@pytest.mark.parametrize("separate_relationships", [False, True])
def test_editing_a_shared_pset_changes_only_the_confirmed_door(office, tmp_path, separate_relationships):
    model = ifcopenshell.open(str(office))
    d1, d2 = [d for d in model.by_type("IfcDoor") if d.Name in ("D01", "D02")]
    shared = ue.get_pset(d1, "Pset_DoorCommon", should_inherit=False)
    pset = model.by_id(shared["id"])
    for rel in list(d2.IsDefinedBy):  # make D02 use D01's Pset_DoorCommon
        if rel.is_a("IfcRelDefinesByProperties") and rel.RelatingPropertyDefinition.Name == "Pset_DoorCommon":
            model.remove(rel)
    if separate_relationships:
        rel = ifcopenshell.api.root.create_entity(model, ifc_class="IfcRelDefinesByProperties")
        rel.RelatedObjects = [d2]
        rel.RelatingPropertyDefinition = pset
    else:
        ifcopenshell.api.pset.assign_pset(model, products=[d2], pset=pset)
    path = tmp_path / "shared.ifc"
    model.write(str(path))

    m.check_model(str(path))
    prop = m.propose_fix(str(path), d1.GlobalId, "Pset_DoorCommon.FireExit", "true", "test")
    first = m.apply_fixes(str(path), [prop["id"]], confirm=True)
    out = ifcopenshell.open(first["output_path"])
    assert ue.get_pset(out.by_guid(d1.GlobalId), "Pset_DoorCommon")["FireExit"] is True
    assert ue.get_pset(out.by_guid(d2.GlobalId), "Pset_DoorCommon")["FireExit"] is False

    second = m.apply_fixes(str(path), [prop["id"]], confirm=True)
    assert second["output_path"] != first["output_path"]  # an earlier output is never replaced
