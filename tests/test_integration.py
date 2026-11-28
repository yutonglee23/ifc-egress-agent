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
    if not src.exists():
        pytest.skip("synthetic layout not generated yet")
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


def test_door_width_findings(results):
    f = by_name(results, "door_width")
    assert f["Exit North"]["severity"] == "fail" and f["Exit North"]["measured"]["value"] == pytest.approx(750, abs=1)
    assert f["Exit East"]["severity"] == "pass"
    assert f["D05"]["severity"] == "data_issue"  # no OverallWidth
    assert f["D05"]["message"].count("geometry suggests") == 1  # the agent gets a width estimate to propose
    assert {k for k, v in f.items()} == {"Exit North", "Exit East", "D05"}  # inner doors are not width-checked


def test_travel_distance_findings(results):
    f = {k.split()[0]: v for k, v in by_name(results, "travel_distance").items()}
    # Expected from the contract example, which uses the same layout and a 20 m placeholder limit.
    expected = {"101": 22.2, "102": 17.2, "103": 9.3, "C01": 20.5, "104": 10.3, "105": 22.6}
    for room, metres in expected.items():
        assert f[room]["measured"]["value"] == pytest.approx(metres, abs=0.6), room
        assert f[room]["severity"] == ("fail" if metres > 20 else "pass"), room
    route = f["101"]["geometry"]["coords"]
    assert route[-1][1] == pytest.approx(12, abs=0.5)  # Open Office A escapes via the north exit


def test_storey_geometry_present(results):
    (st,) = results["storeys"]
    assert len(st["spaces"]) == 6 and len(st["doors"]) == 7 and st["walls"]
    assert st["distance_field"]["max_value"] > 20
