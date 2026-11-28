"""Record the live egress checker in headless Edge or Chrome.

Start the app with `uv run uvicorn web.app:app --port 8000`, then run:
uv run python tools/ui_demo_gif.py --url http://localhost:8000/ --out docs/demo/demo.gif
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import subprocess
import tempfile
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass, replace
from io import BytesIO
from itertools import groupby
from pathlib import Path

import websockets
from PIL import Image

if __package__:
    from .ui_screenshots import Page, browser
else:
    from ui_screenshots import Page, browser


VIEW_WIDTH, VIEW_HEIGHT = 1280, 800
FRAME_INTERVAL_MS = 150
MAX_WIDTH = 1100
MAX_BYTES = 8_000_000


@dataclass(frozen=True)
class Frame:
    image: Image.Image
    duration_ms: int
    keyframe: bool = False


def extend_frame(frame: Frame, following: Frame) -> Frame:
    return replace(frame, duration_ms=frame.duration_ms + following.duration_ms,
                   keyframe=frame.keyframe or following.keyframe)


def merge_duplicates(frames: Sequence[Frame]) -> list[Frame]:
    """Combine consecutive frames with identical pixels, preserving their keyframe status."""
    merged: list[Frame] = []
    for frame in frames:
        if merged and frame.image == merged[-1].image:
            merged[-1] = extend_frame(merged[-1], frame)
        else:
            merged.append(frame)
    return merged


def thin_frames(frames: Sequence[Frame], stride: int) -> list[Frame]:
    """Keep the endpoints, keyframes and every stride-th frame, preserving playback time."""
    kept: list[Frame] = []
    for index, frame in enumerate(frames):
        if frame.keyframe or index % stride == 0 or index == len(frames) - 1:
            kept.append(frame)
        else:
            kept[-1] = extend_frame(kept[-1], frame)
    return kept


def encode_gif(frames: Sequence[Frame], width: int) -> bytes:
    images = []
    for frame in frames:
        image = frame.image.convert("RGB")
        if image.width != width:
            height = max(1, round(image.height * width / image.width))
            image = image.resize((width, height), Image.Resampling.LANCZOS)
        images.append(image.quantize(colors=128, dither=Image.Dither.NONE))

    buffer = BytesIO()
    images[0].save(buffer, format="GIF", save_all=True, append_images=images[1:],
                   duration=[frame.duration_ms for frame in frames], loop=0, optimize=True)
    return buffer.getvalue()


def fit_gif(frames: Sequence[Frame], max_width: int = MAX_WIDTH, max_bytes: int = MAX_BYTES) -> bytes:
    """Encode within the size budget, first thinning motion and then reducing the width."""
    if not frames or max_width < 1 or max_bytes < 1:
        raise ValueError("GIF encoding needs frames and positive width and byte limits.")

    merged = merge_duplicates(frames)
    width = min(max_width, merged[0].image.width)
    candidates = [merged]
    for stride in (2, 4):
        thinned = thin_frames(merged, stride)
        if len(thinned) < len(candidates[-1]):
            candidates.append(thinned)

    for candidate in candidates:
        data = encode_gif(candidate, width)
        if len(data) <= max_bytes:
            return data

    while width > 1:
        width = max(1, width * 4 // 5)
        data = encode_gif(candidates[-1], width)
        if len(data) <= max_bytes:
            return data
    raise ValueError(f"Cannot encode the GIF within {max_bytes:,} bytes.")


@dataclass(frozen=True)
class Capture:
    png: bytes
    duration_ms: int
    name: str | None = None


class Recorder:
    def __init__(self, page: Page):
        self.page = page
        self.captures: list[Capture] = []

    async def hold(self, duration_ms: int, keyframe: str | None = None) -> None:
        loop = asyncio.get_running_loop()
        deadline = loop.time()
        for offset in range(0, duration_ms, FRAME_INTERVAL_MS):
            shot = await self.page.call("Page.captureScreenshot", format="png")
            delay = min(FRAME_INTERVAL_MS, duration_ms - offset)
            self.captures.append(Capture(base64.b64decode(shot["data"]), delay,
                                         keyframe if offset == 0 else None))
            deadline += delay / 1000
            await asyncio.sleep(max(0, deadline - loop.time()))

    def frames(self) -> list[Frame]:
        frames = []
        # Decode identical screenshots once. The pure encoder also compares pixels.
        for png, group in groupby(self.captures, key=lambda capture: capture.png):
            captures = list(group)
            with Image.open(BytesIO(png)) as image:
                frames.append(Frame(image.convert("RGB"), sum(c.duration_ms for c in captures),
                                    any(c.name is not None for c in captures)))
        return frames


async def evaluate(page: Page, script: str, *args):
    arguments = ", ".join(json.dumps(arg) for arg in args)
    result = await page.call("Runtime.evaluate", expression=f"({script})({arguments})", returnByValue=True)
    if error := result.get("exceptionDetails"):
        raise RuntimeError(error.get("exception", {}).get("description", error["text"]))
    return result["result"].get("value")


async def wait_for_check(page: Page) -> None:
    await page.wait_for("document.querySelector('#progress')?.hidden && "
                        "(document.querySelector('#model-name')?.textContent.trim() || "
                        "document.querySelector('#error:not([hidden])')?.textContent)", timeout=120)
    error = await page.js("document.querySelector('#error:not([hidden])')?.textContent.trim()")
    if error:
        raise RuntimeError(f"Sample check failed: {error}")


async def check_sample(recorder: Recorder, sample: str) -> None:
    await evaluate(recorder.page, """sample => {
      const select = document.querySelector('#sample');
      if (![...select.options].some(option => option.value === sample)) {
        throw new Error(`Sample ${sample} is unavailable. Check the sample setup on the server.`);
      }
      select.value = sample;
      select.dispatchEvent(new Event('change', {bubbles: true}));
      document.querySelector('#check-sample').click();
    }""", sample)
    # Show the transition, then leave any extra backend processing time out of the GIF.
    await recorder.hold(900)
    await wait_for_check(recorder.page)


async def scroll_to(recorder: Recorder, selector: str | None = None) -> None:
    await evaluate(recorder.page, """selector => {
      const top = selector ? document.querySelector(selector).getBoundingClientRect().top + scrollY - 12 : 0;
      window.scrollTo({top, behavior: 'smooth'});
    }""", selector)
    await recorder.hold(750)


async def select_room(page: Page) -> None:
    await evaluate(page, r"""() => {
      const distance = room => Number(room.dataset.info.match(/ · ([\d,.]+) m max$/)?.[1]?.replaceAll(',', ''));
      const rooms = [...document.querySelectorAll('#rooms .status-fail[data-finding]')]
        .filter(room => Number.isFinite(distance(room)))
        .sort((a, b) => distance(b) - distance(a));
      if (!rooms.length) throw new Error('No failing room with a measured distance on the current storey.');
      rooms[0].dispatchEvent(new MouseEvent('click', {bubbles: true}));
    }""")


async def select_exit_finding(page: Page) -> None:
    await evaluate(page, """() => {
      const exit = document.querySelector('#doors .is-exit.status-fail[data-finding]');
      const row = [...document.querySelectorAll('#findings-list [data-finding]')]
        .find(row => row.dataset.finding === exit?.dataset.finding);
      if (!row) throw new Error('No failing exit door finding on the current storey.');
      row.click();
      document.querySelector('#fit-plan').click();
    }""")


async def open_floor_zero(page: Page, clear_selection: bool = False) -> None:
    await evaluate(page, """clear => {
      const tabs = [...document.querySelectorAll('#storey-tabs [data-storey]')];
      const floor = tabs.find(tab => tab.textContent.trim() === 'Floor 0');
      if (!floor) throw new Error('No Floor 0 tab in the current model.');
      // Changing storeys clears the active finding and refits the plan.
      if (clear && floor.getAttribute('aria-selected') === 'true') {
        tabs.find(tab => tab !== floor).click();
      }
      floor.click();
      if (clear) document.querySelector('#findings-list').scrollTop = 0;
    }""", clear_selection)


async def storyboard(recorder: Recorder) -> None:
    page = recorder.page
    await recorder.hold(1800)
    await check_sample(recorder, "dead_end_l1")
    await recorder.hold(1500, "01-dead-end")
    await scroll_to(recorder, "#workspace")
    await select_room(page)
    await recorder.hold(1500)
    await scroll_to(recorder, "#detail-heading")
    await recorder.hold(1500, "02-room-route")

    await scroll_to(recorder, "#workspace")
    await select_exit_finding(page)
    await recorder.hold(1500)
    await scroll_to(recorder, "#detail-heading")
    await recorder.hold(1500, "03-exit-door")

    await scroll_to(recorder)
    await check_sample(recorder, "tuwien_exits")
    await recorder.hold(1500)
    await scroll_to(recorder, "#workspace")
    await open_floor_zero(page)
    await recorder.hold(1500)
    await select_room(page)
    await recorder.hold(1500)
    await scroll_to(recorder, "#detail-heading")
    await recorder.hold(1500, "04-tuwien-room")

    await open_floor_zero(page, clear_selection=True)
    await scroll_to(recorder, "#summary")
    await recorder.hold(2250, "05-overview")


async def debugger_url(process: subprocess.Popen, profile: Path) -> str:
    for _ in range(80):
        if process.poll() is not None:
            raise RuntimeError(f"The headless browser exited with status {process.returncode}.")
        try:
            port = (profile / "DevToolsActivePort").read_text(encoding="ascii").partition("\n")[0]
            if port.isdecimal():
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=1) as response:
                    for target in json.load(response):
                        if target["type"] == "page":
                            return target["webSocketDebuggerUrl"]
        except OSError:
            pass
        await asyncio.sleep(0.25)
    raise TimeoutError("The headless browser did not expose a DevTools page.")


async def record(url: str) -> Recorder:
    with tempfile.TemporaryDirectory(prefix="egress-gif-", ignore_cleanup_errors=True) as profile:
        command = [browser(), "--headless=new", "--disable-gpu", "--hide-scrollbars",
                   "--remote-debugging-port=0", f"--user-data-dir={profile}",
                   f"--window-size={VIEW_WIDTH},{VIEW_HEIGHT}", "about:blank"]
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            websocket = await debugger_url(process, Path(profile))
            async with websockets.connect(websocket, max_size=2**26) as connection:
                page = Page(connection)
                await page.call("Emulation.setDeviceMetricsOverride", width=VIEW_WIDTH, height=VIEW_HEIGHT,
                                deviceScaleFactor=1, mobile=False)
                navigation = await page.call("Page.navigate", url=url)
                if error := navigation.get("errorText"):
                    raise RuntimeError(f"Could not open {url}: {error}")
                await wait_for_check(page)
                recorder = Recorder(page)
                await storyboard(recorder)
                return recorder
        finally:
            process.terminate()
            process.wait(timeout=10)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000/")
    parser.add_argument("--out", type=Path, default=Path("docs/demo/demo.gif"))
    parser.add_argument("--keyframes", action="store_true", help="also save storyboard frames as PNGs")
    args = parser.parse_args()
    if args.out.exists():
        parser.exit(1, f"Output already exists: {args.out}\n")

    recorder = asyncio.run(record(args.url))
    pngs = {args.out.with_name(f"{args.out.stem}-{capture.name}.png"): capture.png
            for capture in recorder.captures if args.keyframes and capture.name is not None}
    for path in pngs:
        if path.exists():
            parser.exit(1, f"Output already exists: {path}\n")

    data = fit_gif(recorder.frames())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    for path, content in [(args.out, data), *pngs.items()]:
        with path.open("xb") as output:
            output.write(content)

    with Image.open(BytesIO(data)) as gif:
        print(f"{args.out}: {len(data):,} bytes, {gif.n_frames} frames, {gif.width}×{gif.height} px")


if __name__ == "__main__":
    main()
