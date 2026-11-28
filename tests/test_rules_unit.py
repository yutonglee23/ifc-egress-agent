"""Rule logic on hand-built models (no IFC parsing involved)."""

import numpy as np
from shapely.geometry import LineString, box

from egress.distance import geodesic_distance
from egress.ifc_loader import BuildingModel, Door, Space, Storey, Wall
from egress.rules import door_width, travel_distance

DW = {"occupancy_factor_m2_per_person": 9, "absolute_min_mm": 750, "warning_margin_mm": 50,
      "plausible_range_mm": [500, 3000],
      "exit_door_min_width_by_capacity": [[4, 30, 750], [31, 200, 850], [201, 500, 1050]]}
TD = {"max_deadend_m": 18, "max_travel_two_or_more_exits_m": 36, "warning_ratio": 0.9,
      "grid_cell_m": 0.25, "max_grid_cells": 250000, "nominal_door_width_mm": 800}


def door(gid, width, exit_=False, centre=(0.0, 0.0), axis="x"):
    x, y = centre
    line = [(x - 0.45, y), (x + 0.45, y)] if axis == "x" else [(x, y - 0.45), (x, y + 0.45)]
    return Door(gid, gid, "S1", centre, line, 0.2, width, "OverallWidth" if width else None,
                900.0, exit_, "Pset_DoorCommon.FireExit" if exit_ else None)


def model_with(doors, area_m2=900.0):
    """One storey whose spaces total area_m2 (900 m2 / 9 = 100 occupants -> 850 mm band)."""
    side = area_m2 ** 0.5
    spaces = [Space("SP", "SP", None, "S1", box(0, 0, side, side), area_m2=area_m2)] if area_m2 else []
    return BuildingModel("t.ifc", "IFC4", None, [Storey("S1", "L1", 0.0, spaces=spaces, doors=doors)], {}, [])


def severities(findings):
    return {f["element"]["global_id"]: f["severity"] for f in findings}


def test_door_width_classifies_exits_and_data_issues():
    doors = [door("narrow", 800, True), door("edge", 870, True), door("wide", 1000, True),
             door("nowidth_exit", None, True), door("nowidth_inner", None, False),
             door("inner_narrow", 700, False), door("units", 0.9, True)]
    sev = severities(door_width.check(model_with(doors), DW))
    assert sev == {"narrow": "fail", "edge": "warning", "wide": "pass", "nowidth_exit": "data_issue",
                   "nowidth_inner": "data_issue", "units": "data_issue"}
    assert "inner_narrow" not in sev  # the minimum applies to exits only


def test_required_width_follows_occupant_capacity():
    d = [door("E", 790, True)]
    assert severities(door_width.check(model_with(d, 200.0), DW))["E"] == "warning"  # 23 people -> 750 mm (+50 margin)
    assert severities(door_width.check(model_with(d, 900.0), DW))["E"] == "fail"  # 100 people -> 850 mm
    assert severities(door_width.check(model_with(d, 2700.0), DW))["E"] == "fail"  # 300 people -> 1050 mm
    assert severities(door_width.check(model_with(d, 18.0), DW))["E"] == "pass"  # 2 people -> no minimum
    assert severities(door_width.check(model_with(d, 0), DW))["E"] == "data_issue"  # no spaces -> unknown


def test_distance_straight_and_diagonal_accuracy():
    walk = np.ones((41, 41), bool)
    src = np.zeros_like(walk)
    src[0, 0] = True
    f = geodesic_distance(walk, src, 1.0)
    assert f.dist[0, 40] == 40
    assert abs(f.dist[40, 40] - 40 * 2 ** 0.5) < 1e-6
    true = (40 ** 2 + 20 ** 2) ** 0.5  # a 26.6 degree line: worst case for 8 directions
    assert abs(f.dist[20, 40] - true) / true < 0.03


def test_distance_does_not_cut_wall_corners():
    walk = np.ones((3, 3), bool)
    walk[0, 1] = walk[1, 0] = False  # a corner between (0,0) and (1,1)
    src = np.zeros_like(walk)
    src[0, 0] = True
    f = geodesic_distance(walk, src, 1.0)
    assert np.isnan(f.dist[1, 1])  # the only way through is the diagonal across the corner


def two_rooms(exit_width=1.0):
    """Room A (0..10) | wall at x=10 with a door | room B (10..20) with an exit on its far wall."""
    a, b = box(0.1, 0.1, 9.9, 5.9), box(10.1, 0.1, 19.9, 5.9)
    walls = [Wall(f"W{i}", None, "S1", LineString(l).buffer(0.1)) for i, l in enumerate(
        [[(0, 0), (20, 0)], [(0, 6), (20, 6)], [(0, 0), (0, 6)], [(20, 0), (20, 6)], [(10, 0), (10, 6)]])]
    inner = Door("D1", "D1", "S1", (10, 3), [(10, 2.55), (10, 3.45)], 0.2, 900, "OverallWidth", 900, False, None)
    exit_ = Door("E1", "E1", "S1", (20, 3), [(20, 3 - exit_width / 2), (20, 3 + exit_width / 2)], 0.2,
                 exit_width * 1000, "OverallWidth", exit_width * 1000, True, "Pset_DoorCommon.FireExit")
    spaces = [Space("A", "A", "Room A", "S1", a, area_m2=a.area), Space("B", "B", "Room B", "S1", b, area_m2=b.area)]
    return Storey("S1", "L1", 0.0, spaces=spaces, doors=[inner, exit_], walls=walls)


def test_travel_distance_routes_through_the_door():
    res = travel_distance.check_storey(two_rooms(), TD)
    sev = severities(res.findings)
    # Room A's far corner walks to the door at (10,3) then to the exit centre at (20,3): ~10.4 + 10 m
    assert 19.5 < res.max_travel["A"] < 21.5
    assert sev["A"] == "fail"  # one exit, so the 18 m deadend limit applies
    assert res.max_travel["B"] < 11
    assert sev["B"] == "pass"
    path = next(f for f in res.findings if f["element"]["global_id"] == "A")["geometry"]["coords"]
    crossing = LineString(path).intersection(LineString([(10, 0), (10, 6)]))
    assert 2.55 <= crossing.y <= 3.45  # the route crosses the dividing wall inside the door opening


def test_limit_depends_on_number_of_exits():
    st = two_rooms()
    second = Door("E2", "E2", "S1", (0, 3), [(0, 2.5), (0, 3.5)], 0.2, 1000, "OverallWidth", 1000, True, "x")
    st.doors.append(second)
    res = travel_distance.check_storey(st, TD)
    f = {x["element"]["global_id"]: x for x in res.findings}
    assert f["A"]["required"]["value"] == 36 and f["A"]["severity"] == "pass"
    assert "2 exits" in f["A"]["message"]


def test_near_limit_is_a_warning():
    res = travel_distance.check_storey(two_rooms(), {**TD, "max_deadend_m": 21})  # A is ~20.3 m, > 90% of 21
    assert severities(res.findings)["A"] == "warning"


def test_lift_shafts_and_balconies_are_not_checked():
    st = two_rooms()
    st.spaces.append(Space("L", "L1", "Lift shaft", "S1", box(21, 0.1, 23, 2)))  # unreachable on purpose
    st.spaces.append(Space("BAL", "B1", "Balkon", "S1", box(21, 3, 23, 5.9)))
    res = travel_distance.check_storey(st, TD)
    assert set(res.skipped) == {"L", "BAL"}
    assert {"L", "BAL"}.isdisjoint(severities(res.findings))


def test_room_without_route_fails_and_storey_without_exits_is_data_issue():
    st = two_rooms()
    st.doors = [d for d in st.doors if d.global_id != "D1"]  # remove the connecting door
    res = travel_distance.check_storey(st, TD)
    assert severities(res.findings)["A"] == "fail"
    st2 = two_rooms()
    for d in st2.doors:
        d.is_exit = False
    res2 = travel_distance.check_storey(st2, TD)
    assert [f["severity"] for f in res2.findings] == ["data_issue"]
    assert res2.findings[0]["element"]["ifc_type"] == "IfcBuildingStorey"
