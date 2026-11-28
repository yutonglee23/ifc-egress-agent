# ifc-egress-agent

Checks two fire-escape rules in an IFC building model and shows the result on an interactive plan; an AI agent can then explain each problem against the cited code clause and, with your confirmation, fix the model data.

1. **Exit door clear width** – every exit door is at least the minimum width.
2. **Travel distance** – from any point in a room, the walking route to the nearest exit is within the limit.

<!-- DEMO: docs/demo/demo.gif and the video link go here -->

> Built for the HKU AI+BIM capability test. Thresholds in `rules.yaml` are marked `verified: false` until each value has been checked by a person against the cited page of Hong Kong's *Code of Practice for Fire Safety in Buildings 2011*.

## Quick start

Requires [uv](https://docs.astral.sh/uv/). No API key is needed for the checker or the web page.

```bash
git clone <this repo> && cd ifc-egress-agent
uv sync

# Web page: upload an .ifc or pick a bundled sample
uv run uvicorn web.app:app --port 8000          # then open http://localhost:8000

# Command line
uv run python -m egress.report samples/synthetic/office_l1.ifc -o results.json

# Tests
uv run pytest
```

**With an AI agent.** Open the repo in Claude Code: `.mcp.json` registers the `ifc-egress` MCP server and `.claude/skills/egress-review` tells the agent how to use it. Then ask, for example, *"Review the egress in samples/synthetic/office_l1.ifc and fix what you safely can."* Any MCP client can use the server: `uv run python -m egress.mcp_server` (stdio).

## How it works

```
 .ifc ──► ifc_loader ──► door_width ─┐
          (IfcOpenShell:   travel_    ├─► results.json ──► web page (plan, heatmap, findings)
           storeys, spaces, distance ─┘   (contract)   └─► MCP server ──► AI agent ──► proposals
           doors, walls)                                                     │ user confirms
                                                                             ▼
                                                                      <model>.fixed.ifc
```

- `egress/ifc_loader.py` reads storeys, spaces, doors and walls into plain dataclasses with plan geometry (tessellated bodies projected onto XY), so the rules never touch IfcOpenShell and can be unit-tested on hand-built data.
- `egress/rules/door_width.py`: exits are doors with `Pset_DoorCommon.FireExit` or `IsExternal`. Width from `OverallWidth` (or `Qto_DoorBaseQuantities.Width`). Missing or implausible widths are **data issues**, not passes or fails.
- `egress/rules/travel_distance.py`: per storey, rasterise where people can walk (spaces − walls + door openings), run Dijkstra from the exit doors (`egress/distance.py`), then take each room's farthest point and trace its route back to the exit.
- `contracts/results.schema.json` is the single contract between the checker, the web page and the agent.

## Design decisions

- **Code decides, the model explains.** Compliance results must be reproducible, so pass/fail is computed by deterministic code. The language model is used where it is good: reading the code document to locate clauses, explaining a finding in plain words, and preparing data fixes for a human to approve.
- **Rules are data.** Thresholds, citations (document, clause, page) and assumptions live in `rules.yaml`. Another jurisdiction means another YAML file, not new code. The web page shows a banner while thresholds are unverified.
- **Data quality first.** A missing door width or an unmarked exit would silently turn into a wrong pass/fail. Those are reported as their own category, with the evidence the agent needs to propose a fix (e.g. the width measured from the door's geometry).
- **Safe edits only.** The agent can change three properties (`OverallWidth`, `Pset_DoorCommon.FireExit`, `IsExternal`), only after a proposal is shown and confirmed, and always into a new file. Design changes (moving a wall, adding an exit) are described, not automated.
- **Walking distance on a grid, 16 directions.** 8-direction grids overestimate diagonal routes by up to ~8%; adding the knight moves brings that to ~2–3%, with no corner cutting. scikit-image's `MCP_Geometric` was tried first and dropped because it only allows 8 directions.
- **A bug worth recording.** The first version let routes pass straight through walls: a 0.2 m wall is thinner than a 0.25 m cell, so cells on both sides touched. Walls are now widened by half a cell before being subtracted, and door openings are added back across the wall. A plot of the distance field caught it; a test now guards it.
- **Runs without a key.** Reviewers can clone and run the page and the tests offline; the agent layer is optional and works with any MCP client.

## Limitations

- Each storey is checked on its own; stairs are reached through doors marked `FireExit`. Vertical escape, exit capacity versus occupancy, and dead-end corridor rules are not checked.
- Furniture and fixed obstructions are not modelled, so real routes can be longer than reported.
- Clear width is taken as the door's overall width; frame and leaf deductions are not applied (near-minimum widths are flagged as warnings instead).
- Plan geometry comes from projected bodies; spaces modelled without geometry cannot be checked and are reported as data issues.

## How this was built

The test asks for code **and prompts**. Every prompt given to an AI tool is in [`prompts/`](prompts/), and each commit is prefixed with the tool that wrote it (`[claude]`, `[codex]`, `[antigravity]`, `[human]`).

| Who | What |
|---|---|
| **Author (Yutong Li)** | Chose the two rules and the jurisdiction; set the ground rules (code decides, AI explains, edits only after confirmation); checked thresholds against the code PDF; tested the web page as a user and asked for changes; recorded the video. <!-- update with what was actually done --> |
| **Claude Code** | Plan and contracts; IFC loader, both rules, distance algorithm, report; MCP server and skill; web API; tests; this README; reviewed and integrated the other tools' work. |
| **Codex CLI** | Research on open IFC samples and on the fire-code clauses; the synthetic IFC generator and its tests (`tools/make_test_ifc.py`). |
| **Antigravity** | The web front end in `web/static/`, built against the JSON contract and sample. |
| **Gemini CLI** | A read-only second review of the code and this README. |

<!-- Decision log and review notes: see PROGRESS.md -->

## What I would do next

- Model stairs and check vertical escape across storeys.
- Exit capacity: compare total exit width with occupancy from space areas and use classification.
- BCF export so findings open directly in Revit/ArchiCAD/Solibri at the right element.
- A 3D view (web-ifc) linked to the plan.
