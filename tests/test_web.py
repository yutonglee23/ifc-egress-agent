"""Web API: samples, uploads and readable errors."""

from pathlib import Path

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from web.app import app

ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app)


def test_samples_listed_and_checkable():
    ids = [s["id"] for s in client.get("/api/samples").json()]
    if "dead_end_l1" not in ids:
        pytest.skip("synthetic samples not generated")
    r = client.post("/api/check/sample/dead_end_l1")
    assert r.status_code == 200 and r.json()["summary"]["by_severity"]["fail"] >= 1


def test_upload_ifc():
    path = ROOT / "samples" / "synthetic" / "dead_end_l1.ifc"
    if not path.exists():
        pytest.skip("synthetic samples not generated")
    with path.open("rb") as fh:
        r = client.post("/api/check", files={"file": (path.name, fh, "application/octet-stream")})
    assert r.status_code == 200 and r.json()["model"]["file_name"] == path.name


@pytest.mark.parametrize("name,body,needle", [
    ("notes.txt", b"hello", ".ifc"),
    ("broken.ifc", b"not a STEP file", "Could not read"),
])
def test_bad_uploads_get_readable_errors(name, body, needle):
    r = client.post("/api/check", files={"file": (name, body, "application/octet-stream")})
    assert r.status_code == 400 and needle in r.json()["error"]


def test_oversized_request_is_rejected_before_form_parsing(monkeypatch):
    def unexpected_form(*args, **kwargs):
        pytest.fail("The oversized request reached the multipart parser")

    monkeypatch.setattr(Request, "form", unexpected_form)
    r = client.post("/api/check", content=b"", headers={
        "Content-Length": str(50 * 1024 * 1024 + 1),
        "Content-Type": "multipart/form-data; boundary=test",
    })
    assert r.status_code == 413
    assert "50 MB" in r.json()["error"]


def test_upload_file_write_errors_are_readable(monkeypatch):
    def fail_write(path, data):
        raise OSError("cannot create temporary file")

    monkeypatch.setattr(Path, "write_bytes", fail_write)
    r = client.post("/api/check", files={"file": ("test.ifc", b"body")})
    assert r.status_code == 400
    assert "cannot create temporary file" in r.json()["error"]


def test_unknown_sample_is_404():
    r = client.post("/api/check/sample/nope")
    assert r.status_code == 404 and "nope" in r.json()["error"]
