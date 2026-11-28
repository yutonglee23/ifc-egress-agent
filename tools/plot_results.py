"""Static plan image of a results JSON (fallback view and README figures).

uv run python tools/plot_results.py outputs/office_l1.json -o docs/office_l1.png
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STATUS_COLOUR = {"pass": "#2e9d5b", "warning": "#d9a400", "data_issue": "#e07b00", "fail": "#d1342f"}


def plot(results: dict, out: Path, storey_index: int = 0) -> None:
    st = results["storeys"][storey_index]
    findings = [f for f in results["findings"] if f["element"]["storey_id"] == st["id"]]
    limits = sorted({f["required"]["value"] for f in findings if f["rule_id"] == "travel_distance" and f["required"]})
    fig, ax = plt.subplots(figsize=(11, 6.5))
    f = st.get("distance_field")
    if f:
        v = np.array([[np.nan if x is None else x for x in row] for row in f["values"]], dtype=float)
        x0, y0, c = f["origin"][0], f["origin"][1], f["cell_size"]
        im = ax.imshow(v, origin="lower", extent=[x0, x0 + f["cols"] * c, y0, y0 + f["rows"] * c],
                       cmap="viridis", vmin=0, vmax=max(max(limits, default=0.0) * 1.2, np.nanmax(v)))
        cb = plt.colorbar(im, ax=ax, fraction=0.03, pad=0.02, label="walking distance to nearest exit (m)")
        for limit in limits:
            cb.ax.axhline(limit, color="#d1342f", lw=2)
    for w in st["walls"]:
        ax.fill(*zip(*w["polygon"]), color="#222", lw=0)
    for s in st["spaces"]:
        xs, ys = zip(*(s["polygon"] + s["polygon"][:1]))
        failing = s["status"] == "fail"
        colour = STATUS_COLOUR["fail"] if failing else "#555"
        ax.plot(xs, ys, color=colour, lw=2.2 if failing else 0.6)
        cx, cy = np.mean(s["polygon"], axis=0)
        label = f"{s['name'] or ''}\n{s['max_travel_m']:.1f} m" if s["max_travel_m"] is not None else s["name"] or ""
        ax.text(cx, cy, label, ha="center", va="center", fontsize=8, color="white",
                bbox=dict(boxstyle="round,pad=0.2", fc="#0008", ec="none"))
    for d in st["doors"]:
        if d["line"]:
            (a, b), (e, g) = d["line"]
            ax.plot([a, e], [b, g], lw=6 if d["is_exit"] else 4, color=STATUS_COLOUR[d["status"]], solid_capstyle="butt")
    for fi in findings:
        if fi["severity"] == "fail" and fi["geometry"] and fi["geometry"]["type"] == "path":
            ax.plot(*zip(*fi["geometry"]["coords"]), color="white", lw=1.6, ls="--")
    s = Counter(f["severity"] for f in findings)
    limit_label = " / ".join(f"{limit:g} m" for limit in limits)
    ax.set_title(f"{results['model']['file_name']} - {st['name']}: {s['fail']} fail, {s['data_issue']} data issue, "
                 f"{s['warning']} warning, {s['pass']} pass" + (f" (limit {limit_label})" if limits else ""), fontsize=10)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=110, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--storey", type=int, default=0)
    a = ap.parse_args()
    plot(json.loads(Path(a.results).read_text(encoding="utf-8")), Path(a.out), a.storey)


if __name__ == "__main__":
    main()
