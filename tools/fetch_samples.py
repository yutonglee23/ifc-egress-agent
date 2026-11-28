"""Download the open IFC samples listed in samples/open_samples.json into data/raw/<id>/.

They are not committed (licences allow redistribution, but the repo stays small);
this script fetches them and prints each file's SHA-256 so results are reproducible.

uv run python tools/fetch_samples.py
"""

from __future__ import annotations

import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "samples" / "open_samples.json"
RAW = ROOT / "data" / "raw"


def fetch(item: dict) -> Path:
    dest_dir = RAW / item["id"]
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / item["file"]
    if not dest.exists():
        req = urllib.request.Request(item["url"], headers={"User-Agent": "ifc-egress-agent sample fetcher"})
        with urllib.request.urlopen(req, timeout=120) as r:
            dest.write_bytes(r.read())
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    print(f"{item['id']:<14} {dest.stat().st_size / 1e6:5.1f} MB  sha256 {digest[:16]}  ({item['licence']})")
    return dest


if __name__ == "__main__":
    for item in json.loads(MANIFEST.read_text(encoding="utf-8")):
        fetch(item)
