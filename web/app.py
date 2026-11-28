"""Web API + static front end.

Run:  uv run uvicorn web.app:app --port 8000   then open http://localhost:8000
No API key is needed: the checks are deterministic Python.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import ifcopenshell
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from egress.report import check_file

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
SAMPLES_INDEX = ROOT / "samples" / "index.json"
MAX_UPLOAD_MB = 50

app = FastAPI(title="ifc-egress-agent", version="0.1.0")


def _samples() -> list[dict]:
    """Models listed in samples/index.json ({id, path, name, description}; path relative to the repo).
    Open models that have not been fetched yet (tools/fetch_samples.py) are left out."""
    if not SAMPLES_INDEX.exists():
        return []
    items = json.loads(SAMPLES_INDEX.read_text(encoding="utf-8"))
    return [s for s in items if (ROOT / s["path"]).exists()]


def _run(path: Path) -> dict:
    try:
        return check_file(path)
    except (ifcopenshell.Error, RuntimeError) as e:  # unreadable or malformed STEP file
        raise HTTPException(400, f"Could not read this file as IFC ({e}).") from e


@app.exception_handler(HTTPException)
async def _error(_, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


@app.get("/api/samples")
def list_samples() -> list[dict]:
    return [{"id": s["id"], "name": s["name"], "description": s.get("description", "")} for s in _samples()]


@app.post("/api/check/sample/{sample_id}")
def check_sample(sample_id: str) -> dict:
    s = next((s for s in _samples() if s["id"] == sample_id), None)
    if s is None:
        raise HTTPException(404, f"No sample called '{sample_id}'.")
    return _run(ROOT / s["path"])


@app.post("/api/check")
def check_upload(file: UploadFile) -> dict:
    if not (file.filename or "").lower().endswith(".ifc"):
        raise HTTPException(400, "Please upload an .ifc file (IFC2X3 or IFC4, STEP format).")
    data = file.file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(400, f"The file is larger than {MAX_UPLOAD_MB} MB.")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / Path(file.filename).name
        path.write_bytes(data)
        results = _run(path)
    return results


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
