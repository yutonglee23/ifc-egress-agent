"""Screenshots of the web page in a headless Chromium (Edge or Chrome) over the DevTools protocol.

Start the app first (uv run uvicorn web.app:app --port 8000), then:
uv run python tools/ui_screenshots.py --out docs/img
Each shot picks a sample, optionally a storey and a finding, and saves a PNG. Used to review
the page and to produce the README images; no browser automation library is needed.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "msedge", "google-chrome", "chromium", "chromium-browser",
]

# name, sample id, storey name (or None), finding to select: (rule_id, severity, index) or None
SHOTS = [
    ("ui_dead_end", "dead_end_l1", None, ("travel_distance", "fail", 0)),
    ("ui_dead_end_door", "dead_end_l1", None, ("door_width", "fail", 0)),
    ("ui_tuwien_floor0", "tuwien_exits", "Floor 0", ("travel_distance", "fail", 0)),
    ("ui_tuwien_no_exits", "tuwien", None, ("travel_distance", "data_issue", 0)),
    ("ui_office", "office_l1", None, None),
]


def browser() -> str:
    for b in BROWSERS:
        if Path(b).exists() or shutil.which(b):
            return b
    raise SystemExit("No Edge or Chrome found.")


class Page:
    def __init__(self, ws):
        self.ws, self.n = ws, 0

    async def call(self, method, **params):
        self.n += 1
        await self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg.get("result", {})

    async def js(self, expr):
        r = await self.call("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        return r.get("result", {}).get("value")

    async def wait_for(self, expr, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            if await self.js(expr):
                return
            await asyncio.sleep(0.25)
        raise TimeoutError(expr)


SELECT = """
(async ({sample, storey, finding}) => {
  const sel = document.querySelector('#sample');
  sel.value = sample; sel.dispatchEvent(new Event('change', {bubbles: true}));
  const before = document.querySelector('#model-name').textContent;
  document.querySelector('#check-sample').click();
  // the same model may already be shown; then wait for the progress indicator to clear instead
  for (let i = 0; i < 240; i++) {
    await new Promise(r => setTimeout(r, 250));
    const busy = !document.querySelector('#progress')?.hidden;
    if (!busy && (document.querySelector('#model-name').textContent !== before || i > 8)) break;
  }
  await new Promise(r => setTimeout(r, 500));
  if (storey) [...document.querySelectorAll('[data-storey]')].find(b => b.textContent.includes(storey))?.click();
  if (finding) {
    const setSel = (id, v) => { const s = document.querySelector(id);
      if ([...s.options].some(o => o.value === v)) { s.value = v; s.dispatchEvent(new Event('change', {bubbles: true})); } };
    setSel('#rule-filter', finding.rule);
    setSel('#severity-filter', finding.severity);
    await new Promise(r => setTimeout(r, 200));
    document.querySelectorAll('#findings-list [data-finding]')[finding.index]?.click();
  }
  await new Promise(r => setTimeout(r, 600));
  return document.querySelector('#model-name').textContent;
})
"""


async def shoot(url: str, out: Path, width: int, height: int) -> None:
    exe = browser()
    profile = tempfile.mkdtemp(prefix="egress-ui-")
    port = 9333
    proc = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--remote-debugging-port={port}",
                             f"--user-data-dir={profile}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                break
            except OSError:
                await asyncio.sleep(0.25)
        page_ws = next(t["webSocketDebuggerUrl"] for t in targets if t["type"] == "page")
        async with websockets.connect(page_ws, max_size=2**26) as ws:
            page = Page(ws)
            await page.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=False)
            for name, sample, storey, finding in SHOTS:
                await page.call("Page.navigate", url=url)
                # wait for the sample list and for the page's own first check to finish
                await page.wait_for("document.querySelector('#sample')?.options.length > 1 && "
                                    "document.querySelector('#model-name')?.textContent.trim().length > 0")
                if not await page.js(f"[...document.querySelector('#sample').options].some(o => o.value === {json.dumps(sample)})"):
                    print(f"skip {name}: sample {sample} not available")
                    continue
                arg = {"sample": sample, "storey": storey,
                       "finding": None if finding is None else {"rule": finding[0], "severity": finding[1], "index": finding[2]}}
                model = await page.js(f"{SELECT}({json.dumps(arg)})")
                shot = await page.call("Page.captureScreenshot", format="png")
                path = out / f"{name}.png"
                path.write_bytes(base64.b64decode(shot["data"]))
                print(f"{path}  ({model})")
    finally:
        proc.terminate()
        shutil.rmtree(profile, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000/")
    ap.add_argument("--out", default="outputs/ui")
    ap.add_argument("--size", default="1440x900")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    w, h = (int(v) for v in a.size.split("x"))
    asyncio.run(shoot(a.url, out, w, h))


if __name__ == "__main__":
    main()
