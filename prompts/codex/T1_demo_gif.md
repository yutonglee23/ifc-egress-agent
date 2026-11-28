# Task T1 (Codex): a script that records the web page as a demo GIF

Work in `<repo>` on `main`. Create **only** `tools/ui_demo_gif.py` and `tests/test_ui_demo_gif.py`; commit them with a message starting `[codex]`. Do not touch any other file (other agents are changing `egress/`, `web/static/` and the README in separate branches).

## What the script does
Build on `tools/ui_screenshots.py` (read it: it drives a headless Edge/Chrome over the DevTools protocol with the `websockets` package, picks samples and findings, and takes screenshots). Reuse its approach; you may import from it.

`uv run python tools/ui_demo_gif.py --url http://localhost:8000/ --out docs/demo/demo.gif` should:
1. Start a headless browser at 1280×800, open the page and wait until the first check has loaded.
2. Play a short storyboard (about 20–30 s of page time): select "Dead-end corridor"; click the failing room furthest from the exit and pause on its route and details; click the failing exit door finding; switch to the TU Wien "exits marked" sample, open storey "Floor 0" and select a failing room; end on the overview.
3. Capture frames during the storyboard (e.g. `Page.captureScreenshot` every ~150 ms, or `Page.startScreencast`), hold key moments for ~1.5 s, and write an optimised GIF with Pillow (already installed): width ≤ 1100 px, palette-quantised, duplicate frames merged into longer durations, target size under 8 MB (lower the frame rate or width automatically until it fits). Print the final size and frame count.
4. Optionally also write the key frames as PNG next to the GIF (`--keyframes`).

Keep the browser logic in small functions and the frame-assembly logic (deduplication, duration merging, size fitting) pure and testable.

## Tests
`tests/test_ui_demo_gif.py` tests the pure frame-assembly functions with small synthetic Pillow images (no browser): duplicate frames are merged, durations add up, the size-fitting loop reduces width or frame rate when over the limit.

You cannot run a browser in your environment; that is fine. The reviewer will run the script against the real page. Make sure `python -m pytest tests/test_ui_demo_gif.py -q` passes (run with `.venv\Scripts\python.exe`). In your final message, list the commits and exactly how to run the script.
