# ifc-egress-agent

Checks two fire-escape rules in an IFC building model, shows the result on an interactive plan, and lets an AI agent explain each problem against the cited code clause and, once you confirm, fix the model data.

1. **Exit door width.** The checker compares each marked exit door's reported width with the Table B2 minimum for its storey's estimated occupant capacity.
2. **Travel distance.** The checker measures the walk from the most remote point of a space to the nearest exit in each connected walking area. The limit is 18 m where one exit serves the area and 36 m overall where two or more do.

Thresholds come from Hong Kong's *Code of Practice for Fire Safety in Buildings 2011* (2024 edition), use classification 4a (offices). Each one is cited by clause and page in [`rules.yaml`](rules.yaml).

![Demo: pick a model, select a failing room or exit door, read the route and the cited clause](docs/demo/demo.gif)

[![Walkthrough video: the two rules on a test floor, missing exit data in a published model, a recorded agent review that stops for approval, and a limit of the check](docs/img/walkthrough_poster.jpg)](https://yutonglee.com/files/ifc-egress-agent/walkthrough-v3.mp4)

**[Walkthrough video](https://yutonglee.com/files/ifc-egress-agent/walkthrough-v3.mp4)** (2:40, English subtitles burnt in, synthetic voice). It is also on the [project page](https://yutonglee.com/project.html?id=2026-ifc-egress-agent), next to the interactive demo.

![Web checker showing the walking-distance heatmap and a selected office route on TU Wien Floor 0](docs/img/ui_overview.png)

*Ground floor of TU Wien's escape-route test model in the marked-exits demo. The office area has one connected exit. The selected office route is 33.8 m against an 18 m limit. Model from TU Wien Research Data, CC BY 4.0. [doi:10.48436/a185k-86v39](https://doi.org/10.48436/a185k-86v39)*

> Every threshold in `rules.yaml` has been compared with its cited page twice, by two different AI tools working separately, and all match (`verified: true`; the `verification` block lists who checked what and when). A person has not re-read the pages. If you copy `rules.yaml` for another code, set `verified: false` until it is checked: the web page then flags the thresholds as unverified, and the Claude Code skill tells the agent to flag them too.

## Quick start

Requires [uv](https://docs.astral.sh/uv/). No API key is needed for the checker or the web page.

```bash
git clone https://github.com/yutonglee23/ifc-egress-agent.git && cd ifc-egress-agent
uv sync
uv run python tools/fetch_samples.py          # optional: six open IFC models into data/raw/

# Web page: upload an .ifc or pick a sample
uv run uvicorn web.app:app --port 8000        # open http://localhost:8000

# CLI exit codes for a completed report: 1 = any fail, 2 = data issues without fails, 0 = neither
uv run python -m egress.report samples/synthetic/dead_end_l1.ifc -o results.json

uv run pytest                                # Python tests, run by CI on Linux and Windows
node web/static/lib.test.mjs                  # 14 front-end tests (requires Node.js)
```

**With an AI agent.** Open the repo in Claude Code. `.mcp.json` registers the `ifc-egress` MCP server and `.claude/skills/egress-review` tells the agent how to use it. After fetching the samples, ask *"Review the egress in data/raw/tuwien_custom/CustomTestModel-EscapeRouteAnalysis-ZDB-v2.ifc."* The checker finds no marked exits. The skill has the agent propose the likely ones with its evidence ("opens into a stair space, fire rated EI2 30-C-S200") and wait for your yes before writing a new IFC and re-checking it. Other MCP clients can launch the server over stdio with `uv run python -m egress.mcp_server`.

## How it works

```
 .ifc ─► ifc_loader ─► door_width ──────┐
         (storeys, spaces,  travel_distance ─► results.json ─► web page (plan, heatmap, findings)
          doors, walls)     exits (hints)  │   (contract)   └► MCP server ─► agent ─► proposals
                                           │                                   │ you confirm
                                           └───────────────────────────────────┴► <model>.fixed.ifc
```

| Module | What it does |
|---|---|
| `egress/ifc_loader.py` | Reads storeys, spaces, doors, walls and their openings into plain dataclasses. It projects tessellated bodies onto XY, retains wall heights and can recover missing wall bodies from assembly parts. Storey heights come from world placement, with the bottom of the lowest space body as the fallback. The rules are unit-tested on hand-built data. |
| `egress/rules/door_width.py` | Rounds up the storey's total space area divided by 9 m²/person (Table B1). It uses the Table B2 band to set the minimum per marked exit door, with a 750 mm floor where a band applies. If some space areas are missing, the known capacity is a lower bound. |
| `egress/rules/travel_distance.py` | Builds the walkable grid from space footprints, subtracts walls and shafts, and accounts for hosted doors and qualifying floor-level unfilled openings. It runs Dijkstra from connected exit doors, then finds the most remote point and its route for each connected area of a space. The finding reports the area with the highest distance-to-limit ratio. |
| `egress/exits.py` | Finds likely exits among unmarked doors and records the reasons. The web findings link the candidates to doors with a plan position, and the MCP server exposes the evidence for proposals. Candidate status alone never counts a door as an exit. |
| `egress/report.py` | Combines findings and plan geometry. For models with multiple storeys, unassigned doors and spaces become data issues outside the storey checks, and loader warnings appear in the report when present. |
| `egress/mcp_server.py` | `check_model`, `get_finding`, `list_doors`, `propose_fix`, `apply_fixes`, `explain_rules`. |
| `contracts/results.schema.json` | The one contract shared by the checker, the web page and the agent. |

## What running it on real models taught me

The synthetic tests passed early. The checker was tested on six published IFC models, whose geometry and properties exposed problems the synthetic cases had missed. [Six-model sweep](docs/qa/model_sweep.md)

| What happened | Cause | Change |
|---|---|---|
| Routes went straight through walls | A 0.2 m wall is thinner than a 0.25 m grid cell, so cells on both sides touched | Widen the blocked wall mask by half a cell and reopen only the walls that host a door. A plot caught it and a test guards it. |
| FZK-Haus and TU Wien's custom test model give the checker no exit at all | Neither original file marks an exit. Of the six published models in the sweep, only TU Wien's real-world test model sets `FireExit=true` | Report "no exits marked" as a data issue and list likely exits with evidence (opens to the outside or into an unmodelled area, opens into a stair, fire rating, external wall, name). An agent can propose markings for a person to confirm. |
| The Duplex stairs looked unreachable | Walls modelled from 2.61 m upward (the enclosure of the stair above) are assigned to the ground floor | Where elevations are known, only wall geometry that overlaps the 0.5–1.5 m walking band above the floor blocks routing. |
| Spaces with no wall between them stayed disconnected | Space boundaries leave small gaps | A 0.3 m morphological closing joins gaps that hold no wall. |
| Lift shafts and balconies "failed" | The checker had tried to measure their travel distance | Recognised shafts, balconies, terraces and spaces flagged external are shown as *not checked*. Shaft footprints also block routes, even after door openings are added. |
| The MCP server crashed on the first proposal | An IfcOpenShell file object was garbage-collected while one of its entities was still in use | Files are kept open per path (and re-opened when the file changes); a regression test covers the loop. |
| Walls were missing in TU Wien's real-world model and DigitalHub | Some wall assemblies put the solid geometry on their parts | Recover the footprint from the parts when the wall has no usable footprint, and test each part against the walking height band. |
| DigitalHub's toilet stalls looked unreachable | Their entrances are unfilled IFC openings at floor level | Reopen the host wall where the opening reaches the nearby space floor and clears the top of the walking band. |
| Routes clipped door jambs in DigitalHub | The endpoints of a diagonal grid move could be clear while the segment crossed a wall | Test accepted moves against solid wall geometry after deducting the doorways. |
| A plotted route cut across a corner on TU Wien Floor 0 | Simplifying the route with a one-cell tolerance removed a turn that cleared the wall | Remove only collinear points from the reported route. |

An independent review by a second model reproduced false passes and unsafe edits. These are the cases and the fixes now in the checker, with regression tests in `tests/test_review_regressions.py`. [Review prompt](prompts/codex/R1_review.md), [full output](docs/reviews/R1_codex.md)

| False pass or unsafe edit | Fix |
|---|---|
| A room cut in two by a wall passed on the reachable half | An isolated polygon part with walkable cells and no route makes the space fail at any size. Only small unreachable slivers along blocked cells can be tolerated. |
| A marked exit outside every room still raised the limit from 18 to 36 m | Count marked exits per connected area. A marked exit outside the walking network produces a data issue. |
| Routes went through a lift shaft, and a door with no geometry punched a hole in a nearby wall | Subtract shafts after adding doorways. A door needs body geometry and a host wall relationship or body overlap to open a wall. |
| Moving the whole building up 100 m changed the distances | Use the storey's world placement or, when it is missing, the lowest world height of its space bodies. |
| With some spaces' area unknown, the occupant band was too low and a door passed | Use the known capacity as a lower bound. A width that would pass becomes a data issue. A failure at the lower bound still stands. If a space has no footprint, use its `Qto_SpaceBaseQuantities` area when available. |
| A storey with no exits showed its rooms as checked and passing | Unmeasured rooms on the plan have `checked: false` and a reason. That storey's data issue gives CLI exit code 2 if the report has no failures. |
| Editing `FireExit` on one door changed another door that shared the property set. A second run replaced the first output. | Give the edited door its own property set when shared, create outputs exclusively, and bind proposals to the IFC content hash. |

A second review of those fixes found two of the ten P1/P2 items complete and eight partly fixed. The C6 commits address those counter-examples and the related upload and result-contract issues. [Review prompt](prompts/codex/R2_review.md), [full output](docs/reviews/R2_codex.md)

| C6 commit | Fix |
|---|---|
| `587b5f4` | Keep small space fragments and fail isolated parts with walkable cells. |
| `0a51ae0` | Apply each connected area's own limit and report the worst ratio. |
| `e47096e` | Cut a doorway only into its linked or geometrically intersecting host walls. |
| `5b27c4c` | Keep lift shafts blocked after adding doorways, including overlapping space footprints. |
| `665a763` | Derive unplaced storey heights from space geometry in world coordinates. |
| `c63d375` | Apply the occupant lower bound before every possible width pass. |
| `e1b673f` | Detect and unshare property sets used through separate IFC relationships. |
| `47d1f38` | Claim output paths exclusively so concurrent writes cannot overwrite one another. |
| `7b27ef1` | Report unassigned doors and spaces and include the loader's warnings. |
| `fee5a6c` | Apply full SI unit scales to IFC quantities, including squared prefixes for area. |
| `a33afbb` | Version MCP findings and edits by IFC content hash and refresh reports for changed files. |
| `f9949bf` | Reject an oversized declared upload before parsing multipart data and return readable file-write errors. |
| `7caf64b` | Export multipart space outlines and the number of connected exits on each storey. |

The web page now shows mixed travel limits and multipart room outlines. A heatmap can still be downsampled, so nearby cells can share an approximate hover reading. Uploads without a `Content-Length` header can reach the multipart parser before the file-size check.

## Design decisions

- **Code decides, the model explains.** Pass/fail comes from deterministic code. The skill has the language model explain findings against the cited clauses and prepare data fixes for a person to approve.
- **Thresholds are data.** Values, citations and assumptions live in `rules.yaml`. Changing a value for an existing check takes a YAML edit. Measuring a different endpoint or using occupancy per space type still needs code.
- **Data quality before compliance.** Missing widths and storeys with no marked exits are data issues. Where available, the findings include geometry-based width estimates or likely exits with their reasons. A completed CLI report returns 1 for any failure, 2 for data issues without failures, and 0 for neither. Warnings and an empty findings list are both compatible with exit code 0.
- **Measure like the code, as far as a grid can.** The search seeds walkable cells within ¾ of a grid cell of marked exit door centres (Part A definition). A door counts for travel distance only in a connected area that reaches a walkable cell inside a space eligible for measurement. The exit count sets the area's limit (B11.2 or B11.3). Door width uses the estimated occupant capacity of the whole storey (Table B2).
- **Say where it is weak.** The shortest path can hug corners, while the code measures along the route centreline. Distances over 90% of the limit and within it get a warning. That margin is a screening choice. A width that meets its minimum by less than 50 mm also gets a warning when capacity is known, because the code measures clear width between the frame members.
- **Safe edits only.** The server allows edits to three door properties (`OverallWidth`, `Pset_DoorCommon.FireExit`, `Pset_DoorCommon.IsExternal`). Applying them requires `confirm=true` and creates a new file. The skill tells the agent to show the proposals as a table and wait for the user's yes. The architect makes design changes such as adding an exit or moving a door.
- **16-direction grid.** On an unobstructed grid, adding knight moves cuts the worst direction error from about 8% to about 3%. On a plan, rasterising walls and openings adds uncertainty. The graph avoids corner cuts and tests move segments against solid walls and shafts. Dijkstra runs on `scipy.sparse.csgraph`.
- **Bounded upload size.** The web API uses a 50 MiB limit. It rejects a request whose declared `Content-Length` exceeds that limit before multipart parsing, and checks the IFC file size after parsing. A multipart request's declared size includes the form overhead.
- **Runs without a key.** Once dependencies are installed, reviewers can run the checker, the web page with local samples, and the tests offline. The MCP agent layer is optional.

## Limitations

- Each storey is checked in 2D on its own. The check leaves out vertical escape, the minimum number of exits and their total width (the rest of Table B2), exit-route widths (B8.1), and the 18 m deadend portion before a point of choice in an area with two or more exits (B11.2 with the 30° rule of B11.7). For those areas the travel-distance check covers the 36 m overall limit.
- The plan grid cannot verify how sloped or split-level spaces connect in 3D. The two reachability findings for the ramp and storage room in TU Wien's real-world basement need review against the sloped geometry. [Six-model sweep](docs/qa/model_sweep.md)
- The width rule uses `Pset_DoorCommon.FireExit=true` or `Pset_DoorCommon.IsExternal=true` to identify exit doors. It compares their reported width with the storey's Table B2 band where one applies. One occupancy factor (offices, 9 m²/person) applies to all spaces, including circulation. Missing area can make the occupant estimate a lower bound.
- The width rule uses `OverallWidth` or, if absent, `Qto_DoorBaseQuantities.Width`. Either can overstate the measured clearance between frame members. The check leaves out the 600 mm minimum per leaf of double doors (B13.4).
- `IsExternal` can flag a door leading to a balcony with no onward route. The routing check verifies its connection to eligible walkable space, and `list_doors` exposes the marking for review. Whether the door leads to safety still needs a person to check.
- Furniture and fixed obstructions are not modelled.
- Spaces eligible for travel measurement need usable geometry. A missing footprint is a data issue. Where routing runs, a space with no walkable grid cells also produces a data issue. A small fragment can fall between grid cells.

## How this was built

The test asks for code **and prompts**. See the [prompt index](prompts/README.md) for the AI task prompts. Each commit is prefixed with the tool that wrote it (`[claude]`, `[codex]`, `[antigravity]` or `[human]`).

| Who | What |
|---|---|
| **Author (Yutong Li)** | Chose the two rules and the jurisdiction; set the ground rules (code decides, AI explains, edits only after confirmation, no API key needed); decided which open models could be downloaded. <!-- add: tested the web page and asked for changes --> |
| **Claude Code** | Led the project, built the core checker, contracts, MCP server and skill, web API and initial tests. Transcribed the thresholds, fixed the first review's findings and wrote the original README. Reviewed and merged the other tools' contributions. Later re-checked every threshold against the PDF pages. Made the walkthrough video from Codex's first cut: re-timed it to a new synthetic voice, replaced the agent section with a recorded Codex CLI run through the MCP server, and changed the colours to black, white and red. |
| **Codex CLI** | Researched open IFC samples and FS Code clauses (`sources/`), wrote the synthetic IFC generator, built the web front end (FE1 and FE2) and set up CI. Ran the six-model sweep, made the R2 fixes and did this final pass. Conducted both independent reviews in read-only sessions. Made the first cut of the walkthrough video. |
| **Antigravity** | Added the project to the author's portfolio site in a separate repository, tested the web page, and prepared a threshold evidence sheet kept outside the repo because it reproduces pages of the code (three of its six page images were rendered by Codex afterwards). [Browser QA review](docs/qa/ui_review.md) |

## What I would do next

- Check the rest of Table B2 (number of exits and total width) and the deadend portion before a point of choice (B11.2 with the 30° rule in B11.7).
- Occupant capacity per space type, using the use of each space.
- Vertical escape: connect storeys through the stairs.
- BCF export, so findings open at the right element in Revit, ArchiCAD or Solibri.

## Credits

The six open IFC models keep the licences listed below. [Sample manifest and download sources](samples/open_samples.json)

- KIT IAI FZK-Haus and Smiley West (unrestricted use).
- buildingSMART Duplex Apartment (BSI 2020, CC BY 4.0).
- TU Wien Research Data's custom and real-world escape-route test models (CC BY 4.0). [Custom model](https://doi.org/10.48436/a185k-86v39), [real-world model](https://doi.org/10.48436/wzp90-dmf60)
- RWTH Aachen University, E3D, DigitalHub (MIT). [DigitalHub](https://github.com/RWTH-E3D/DigitalHub)

See [Attribution](ATTRIBUTION.md) for the source credits and changes for each TU Wien-derived asset.

## Licence

The code is released under the [MIT Licence](LICENSE). The open IFC models keep their own licences and are fetched from the sources listed in [Credits](#credits). The repository does not redistribute those IFC files. Licences for the TU Wien-derived results and figures are listed in [Attribution](ATTRIBUTION.md). The DigitalHub sweep figure carries its attribution in the [six-model sweep](docs/qa/model_sweep.md).
