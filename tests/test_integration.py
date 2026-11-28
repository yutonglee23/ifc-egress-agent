"""End to end: synthetic IFC with known violations -> results JSON that matches the contract."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest

from egress.report import check_file

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "contracts" / "results.schema.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def office(tmp_path_factory) -> Path:
    """Build office_l1.ifc from its JSON layout in a temp dir (same layout as the contract example)."""
    src = ROOT / "samples" / "synthetic" / "office_l1.json"
    tmp = tmp_path_factory.mktemp("ifc")
    shutil.copy(src, tmp / src.name)
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_test_ifc.py"), str(tmp / src.name)], check=True)
    return tmp / "office_l1.ifc"


@pytest.fixture(scope="module")
def results(office):
    return check_file(office)


def by_name(results, rule_id):
    return {f["element"]["name"]: f for f in results["findings"] if f["rule_id"] == rule_id}


def test_results_match_contract(results):
    jsonschema.validate(results, SCHEMA)


@pytest.mark.parametrize("geometry", [
    {"type": "point", "coords": [[0, 0], [1, 1]]},
    {"type": "path", "coords": []},
    {"type": "polygon", "coords": [[0, 0], [1, 1]]},
])
def test_contract_rejects_invalid_finding_geometry(results, geometry):
    finding = {**results["findings"][0], "geometry": geometry}
    with pytest.raises(jsonschema.ValidationError) as exc:
        jsonschema.validate({**results, "findings": [finding]}, SCHEMA)
    assert list(exc.value.absolute_path)[:3] == ["findings", 0, "geometry"]


def test_door_width_findings(results):
    f = by_name(results, "door_width")
    # 268 m2 of spaces / 9 m2 per person = 30 occupants -> Table B2 band 4-30 -> 750 mm
    north = f["Exit North"]
    assert north["required"]["value"] == 750 and north["measured"]["value"] == pytest.approx(750, abs=1)
    assert north["severity"] == "warning"  # exactly at the minimum: clear width may be less
    assert "30 occupants" in north["message"]
    assert f["Exit East"]["severity"] == "pass"
    assert f["D05"]["severity"] == "data_issue"  # no OverallWidth
    assert f["D05"]["message"].count("geometry suggests") == 1  # the agent gets a width estimate to propose
    assert set(f) == {"Exit North", "Exit East", "D05"}  # inner doors are not width-checked


def test_travel_distance_findings(results):
    f = {k.split()[0]: v for k, v in by_name(results, "travel_distance").items()}
    # Same layout as the contract example; the distances should agree with it (measured there to the door line).
    expected = {"101": 22.2, "102": 17.2, "103": 9.3, "C01": 20.5, "104": 10.3, "105": 22.6}
    for room, metres in expected.items():
        assert f[room]["measured"]["value"] == pytest.approx(metres, abs=0.8), room
        assert f[room]["required"]["value"] == 36, room  # two exits -> B11.3 limit
        assert f[room]["severity"] == "pass", room
    route = f["101"]["geometry"]["coords"]
    assert route[-1][1] == pytest.approx(12, abs=0.5)  # Open Office A escapes via the north exit


def test_single_exit_model_uses_deadend_limit(tmp_path):
    src = ROOT / "samples" / "synthetic" / "dead_end_l1.json"
    shutil.copy(src, tmp_path / src.name)
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_test_ifc.py"), str(tmp_path / src.name)], check=True)
    res = check_file(tmp_path / "dead_end_l1.ifc")
    td = [f for f in res["findings"] if f["rule_id"] == "travel_distance"]
    assert {f["required"]["value"] for f in td} == {18}
    assert sum(f["severity"] == "fail" for f in td) >= 3
    exit_door = next(f for f in res["findings"] if f["rule_id"] == "door_width" and f["element"]["name"] == "Exit West")
    assert exit_door["severity"] == "fail"  # 700 mm < 750 mm (B13.4 / Table B2)


def test_storey_geometry_present(results):
    (st,) = results["storeys"]
    assert len(st["spaces"]) == 6 and len(st["doors"]) == 7 and st["walls"]
    assert st["distance_field"]["max_value"] > 20
