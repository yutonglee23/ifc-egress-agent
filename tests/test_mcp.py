"""MCP tools: the agent's propose -> confirm -> write-a-copy loop, and its guard rails."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import ifcopenshell
import pytest

from egress import mcp_server as m

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def office(tmp_path) -> Path:
    src = ROOT / "samples" / "synthetic" / "office_l1.json"
    shutil.copy(src, tmp_path / src.name)
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_test_ifc.py"), str(tmp_path / src.name)], check=True)
    return tmp_path / "office_l1.ifc"


def test_fill_missing_width_from_geometry(office):
    summary = m.check_model(str(office))
    issue = next(i for i in summary["issues"] if i["severity"] == "data_issue")
    detail = m.get_finding(str(office), issue["id"])  # touches IFC entities: must not crash
    assert detail["element_properties"]["OverallWidth"] is None

    d05 = next(d for d in m.list_doors(str(office)) if d["name"] == "D05")
    prop = m.propose_fix(str(office), d05["global_id"], "OverallWidth", str(d05["geometry_width_mm"]), "from geometry")

    refused = m.apply_fixes(str(office), [prop["id"]])  # no confirm
    assert refused["written"] is False and not office.with_suffix(".fixed.ifc").exists()

    done = m.apply_fixes(str(office), [prop["id"]], confirm=True)
    assert done["written"] and done["before"]["data_issue"] == 1 and done["after"]["data_issue"] == 0
    assert Path(done["output_path"]).name == "office_l1.fixed.ifc"
    assert m.check_model(str(office))["counts"]["data_issue"] == 1  # the original is untouched


def test_guard_rails(office):
    m.check_model(str(office))
    door = m.list_doors(str(office))[0]
    with pytest.raises(ValueError, match="not editable"):
        m.propose_fix(str(office), door["global_id"], "Name", "x", "y")
    with pytest.raises(ValueError, match="between 500 and 3000"):
        m.propose_fix(str(office), door["global_id"], "OverallWidth", "90", "wrong unit")
    prop = m.propose_fix(str(office), door["global_id"], "Pset_DoorCommon.FireExit", "true", "test")
    with pytest.raises(ValueError, match="overwrite"):
        m.apply_fixes(str(office), [prop["id"]], confirm=True, output_path=str(office))


def test_output_created_by_another_writer_is_never_overwritten(office, monkeypatch):
    d = next(d for d in m.list_doors(str(office)) if d["name"] == "D05")
    prop = m.propose_fix(str(office), d["global_id"], "OverallWidth", "800", "test")
    output = office.with_suffix(".fixed.ifc")
    other_writer = b"published by another writer"
    output.write_bytes(other_writer)
    exists = Path.exists
    selected = False

    def stale_exists(path):
        # Simulate a check whose answer is stale by the time the writer opens the path.
        nonlocal selected
        if path == output and not selected:
            selected = True
            return False
        return exists(path)

    monkeypatch.setattr(Path, "exists", stale_exists)
    result = m.apply_fixes(str(office), [prop["id"]], confirm=True)
    assert output.read_bytes() == other_writer
    assert Path(result["output_path"]).name == "office_l1.fixed-2.ifc"


@pytest.mark.parametrize("keep_timestamp", [True, False])
def test_model_change_refreshes_findings_and_invalidates_proposals(office, keep_timestamp):
    path = str(office)
    summary = m.check_model(path)
    issue = next(i for i in summary["issues"] if i["element"] == "Exit North")
    f = m.get_finding(path, issue["id"])
    gid = f["finding"]["element"]["global_id"]
    assert f["finding"]["measured"]["value"] == 750
    old = m.propose_fix(path, gid, "OverallWidth", "850", "old model")
    stat = office.stat()

    model = ifcopenshell.open(office)
    model.by_guid(gid).OverallWidth = 0.76
    model.write(office)
    offset = 0 if keep_timestamp else 2_000_000_000
    os.utime(office, ns=(stat.st_atime_ns, stat.st_mtime_ns + offset))
    assert office.stat().st_size == stat.st_size

    updated = m.get_finding(path, issue["id"])
    assert updated["finding"]["measured"]["value"] == 760
    assert updated["element_properties"]["OverallWidth"] == 0.76
    new = m.propose_fix(path, gid, "OverallWidth", "850", "updated model")
    assert new["current"] == 760
    with pytest.raises(ValueError, match="file changed"):
        m.apply_fixes(path, [old["id"]], confirm=True)
