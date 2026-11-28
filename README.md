# ifc-egress-agent

Checks two fire-escape rules in an IFC building model, shows the result on an interactive plan, and lets an AI agent explain each problem against the cited code clause and, once you confirm, fix the model data.

1. **Exit door width.** Each exit door must be at least as wide as Table B2 requires for the number of people it serves.
2. **Travel distance.** From the most remote point of every room, the walk to the nearest exit must be within the limit: 18 m where only one exit serves that part of the storey, 36 m where two or more do.

Thresholds come from Hong Kong's *Code of Practice for Fire Safety in Buildings 2011* (2024 edition), use classification 4a (offices). Each one is cited by clause and page in [`rules.yaml`](rules.yaml).

<!-- DEMO: video link and docs/demo/demo.gif go here -->

![Travel distance on the ground floor of the TU Wien escape-route test model](docs/img/tuwien_floor0.png)

*Ground floor of TU Wien's published escape-route test model, after the agent proposed and the user confirmed which doors are exits. The office unit has a single exit, so the 18 m deadend limit applies; the dashed lines are the routes from each failing room's most remote point. Model: TU Wien Research Data, [doi:10.48436/a185k-86v39](https://doi.org/10.48436/a185k-86v39), CC BY 4.0.*

> `rules.yaml` stays `verified: false` until a person has compared every threshold with the cited page. The page and the agent both say so while it is false.

## Quick start

Requires [uv](https://docs.astral.sh/uv/). No API key is needed for the checker or the web page.

```bash
git clone <this repo> && cd ifc-egress-agent
uv sync
uv run python tools/fetch_samples.py          # optional: three open IFC models into data/raw/

# Web page: upload an .ifc or pick a sample
uv run uvicorn web.app:app --port 8000        # open http://localhost:8000

# Command line: exit code 1 = something fails, 2 = no fails but incomplete (data issues), 0 = neither (warnings allowed)
uv run python -m egress.report samples/synthetic/dead_end_l1.ifc -o results.json

uv run pytest                                  # 32 tests, also run by CI on Linux and Windows
```

**With an AI agent.** Open the repo in Claude Code. `.mcp.json` registers the `ifc-egress` MCP server and `.claude/skills/egress-review` tells the agent how to use it. Then ask, for example: *"Review the egress in data/raw/tuwien_custom/CustomTestModel-EscapeRouteAnalysis-ZDB-v2.ifc."* The checker finds no marked exits; the agent proposes the likely ones with its evidence ("opens into the stair, fire rated EI2 30"), waits for your yes, writes a copy of the model and re-checks it. Any MCP client works: `uv run python -m egress.mcp_server` (stdio).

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
| `egress/ifc_loader.py` | Reads storeys, spaces, doors and walls into plain dataclasses with plan geometry (tessellated bodies projected onto XY) and each wall's height range. The rules never touch IfcOpenShell, so they are unit-tested on hand-built data. |
| `egress/rules/door_width.py` | Storey occupant capacity = space area ÷ 9 m²/person (Table B1) → Table B2 band → minimum per exit door, never below 750 mm (B13.4). Exits are doors with `Pset_DoorCommon.FireExit` or `IsExternal`. |
| `egress/rules/travel_distance.py` | Rasterises where people can walk (spaces − walls + door openings), runs Dijkstra from the exit door centres (`egress/distance.py`), and reads off each room's most remote point and its route. |
| `egress/exits.py` | Unmarked doors that are probably exits, with reasons. These are hints for the agent only; the checker never acts on them. |
| `egress/mcp_server.py` | `check_model`, `get_finding`, `list_doors`, `propose_fix`, `apply_fixes`, `explain_rules`. |
| `contracts/results.schema.json` | The one contract shared by the checker, the web page and the agent. |

## What running it on real models taught me

The synthetic models passed early. The three open models (KIT FZK-Haus, the buildingSMART Duplex, and TU Wien's escape-route test model) exposed the real problems, and each one changed the design:

| What happened | Cause | Change |
|---|---|---|
| Routes went straight through walls | A 0.2 m wall is thinner than a 0.25 m grid cell, so cells on both sides touched | Walls are widened by half a cell before being subtracted; door openings are added back across the wall. A plot caught it; a test guards it. |
| No model sets `FireExit`. Only the Duplex marks external doors (`IsExternal`), and only on its ground floor; FZK-Haus and the TU Wien model give the checker no exit at all | Authoring tools rarely fill `Pset_DoorCommon.FireExit` | Report "no exits marked" as a data issue and list likely exits with evidence (opens to the outside, into a stair, fire rated, external wall, name). The agent proposes them and a person confirms. Guessing would turn a data gap into a false pass or fail. |
| The Duplex stairs looked unreachable | Walls modelled from 2.61 m upward (the enclosure of the stair above) are assigned to the ground floor | A wall blocks only if its body occupies 0.5–1.5 m above the floor. |
| Spaces with no wall between them stayed disconnected | Space boundaries leave small gaps | A 0.3 m morphological closing joins gaps that hold no wall. |
| Lift shafts and balconies "failed" | They are not part of an exit route (the code excludes lifts) | They are skipped and shown as *not checked*, never as passing. |
| The MCP server crashed on the first proposal | An IfcOpenShell file object was garbage-collected while one of its entities was still in use | Files are kept open per path (and re-opened when the file changes); a regression test covers the loop. |

An independent review by a second model ([prompt](prompts/codex/R1_review.md), [full output](docs/reviews/R1_codex.md)) then reproduced cases where the checker passed something it should not. Each got a fix and a test in `tests/test_review_regressions.py`:

| False pass or unsafe edit | Fix |
|---|---|
| A room cut in two by a wall passed on the reachable half | Unreachable parts of a space make it fail; spaces keep all their parts |
| A marked exit outside every room still raised the limit from 18 to 36 m | Only exits that connect to the walkable area count, per connected area; others are data issues |
| Routes went through a lift shaft; a door with no geometry punched a hole in a nearby wall | Shafts are removed from the walkable area; walls only open for doors with a body |
| Moving the whole building up 100 m changed the distances | Storey heights come from the storey's world placement, the same frame as the wall geometry |
| With some spaces' area unknown, the occupant band was too low and a door passed | The capacity is then a lower bound: fails stand, passes become data issues; areas fall back to `Qto_SpaceBaseQuantities` |
| A storey with no exits showed its rooms as checked and passing | Unmeasured rooms are `checked: false` with a reason; the CLI returns 2 |
| Editing `FireExit` on one door changed another door that shared the property set; a second run replaced the first output | The edited door gets its own copy of the set; outputs never replace an existing file; proposals are bound to the file version |

A second review of those fixes ([prompt](prompts/codex/R2_review.md), [full output](docs/reviews/R2_codex.md)) judged 2 of them complete and 8 only partly fixed, with new counter-examples: a fully isolated 0.25 m² fragment of a room still passed under the unreachable-area tolerance; a 1 m wide lift shaft let the door openings on both sides meet; a marked door outside a continuous wall opened the wall; a property set shared through separate relationships was still edited for both doors. These are being fixed next; this README is updated when they land.

## Design decisions

- **Code decides, the model explains.** Compliance results must be reproducible, so pass/fail comes from deterministic code. The language model reads the code document to locate clauses, explains findings in plain words and prepares data fixes, and a person approves each fix.
- **Thresholds are data.** Values, citations and assumptions live in `rules.yaml`, so a different use classification or a revised code edition is a YAML change. Measuring something new (a different endpoint, occupancy per space type) still needs code.
- **Data quality before compliance.** A missing door width or an unmarked exit is reported as its own category, together with the evidence needed to fix it (e.g. the width measured from the door's geometry). Silently assuming something would produce a confident wrong answer.
- **Measure like the code, as far as a grid can.** The search ends at the exit door's *centre* (Part A definition; within ¾ of a grid cell). The limit depends on how many exits serve the area (B11.2 vs B11.3). The required door width follows occupant capacity (Table B2), not one fixed number.
- **Say where it is weak.** The shortest path hugs corners, while the code measures along the route centreline, so anything above 90% of the limit is a warning. That margin is a screening choice, not a proven bound. A door exactly at the minimum is also a warning, because the code measures clear width between the frame members.
- **Safe edits only.** The server allows three properties (`OverallWidth`, `Pset_DoorCommon.FireExit`, `IsExternal`), writes nothing without `confirm=true`, and always writes a new file. The server cannot tell who set that flag, so the other half of the guarantee is the skill's workflow: show the proposals as a table and wait for the user's yes. Design changes such as adding an exit or moving a door are described for the architect, not automated.
- **16-direction grid.** On an 8-direction grid a diagonal route can come out up to about 8% too long; adding the knight moves cuts that error to about 2–3%, with no corner cutting. Rasterising rooms, walls and openings adds its own error of about one cell. scikit-image's `MCP_Geometric` allows only 8 directions, so it was replaced with a small Dijkstra on `scipy.sparse.csgraph`.
- **Runs without a key.** Reviewers can clone and run the page and the tests offline. The agent layer is optional and works with any MCP client.

## Limitations

- Each storey is checked on its own. Vertical escape, the number of exits and their total width (the rest of Table B2), exit-route widths (B8.1), and the 18 m deadend limit inside multi-exit storeys (B11.2 with the 30° rule of B11.7) are not checked. On a multi-exit storey a pass means "within 36 m overall" only.
- Every marked exit door is checked against the exit-door column of Table B2 with its storey's occupant capacity. One occupancy factor applies to the whole building (offices, 9 m²/person; Table B1 lists other factors for rooms such as conference rooms), and circulation area is included, which errs on the strict side.
- `OverallWidth` is the opening's overall size, not the clear width between the frame members, so a pass outside the warning band can still be optimistic. The 600 mm per leaf of double doors (B13.4) is not checked.
- `IsExternal` counts a door as an exit, but an external door can lead to a balcony with no onward route. The agent shows each exit's reason so a person can catch this.
- Furniture and fixed obstructions are not modelled.
- Spaces without geometry are reported as data issues, not checked.

## How this was built

The test asks for code **and prompts**. Every prompt given to an AI tool is in [`prompts/`](prompts/), and each commit is prefixed with the tool that wrote it: `[claude]`, `[codex]`, `[antigravity]` or `[human]`.

| Who | What |
|---|---|
| **Author (Yutong Li)** | Chose the two rules and the jurisdiction; set the ground rules (code decides, AI explains, edits only after confirmation, no API key needed); decided which open models could be downloaded. <!-- add: checked thresholds against the PDF; tested the web page and asked for changes; recorded the video --> |
| **Claude Code** | Plan and contracts; IFC loader, both rules, distance algorithm, exit hints, report; MCP server and skill; web API; tests; transcribing and checking thresholds against the PDF; fixing what the review found; this README. Reviewed and integrated the other tools' work. |
| **Codex CLI** | Research on open IFC samples and on the FS Code clauses (`sources/`); the synthetic IFC generator (`tools/make_test_ifc.py`); the web front end (`web/static/`); CI; and, in a separate read-only session, the independent review that found the false passes listed above. |
| **Antigravity** | Added the project to the author's portfolio site (separate repository). Browser testing of this page: in progress. |

## What I would do next

- Check the rest of Table B2 (number of exits and total width) and the deadend portion before a point of choice (B11.2 with the 30° rule in B11.7).
- Occupant capacity per space type, using the use of each space.
- Vertical escape: connect storeys through the stairs.
- BCF export, so findings open at the right element in Revit, ArchiCAD or Solibri.

## Credits

Open models: KIT IAI FZK-Haus (unrestricted use); buildingSMART Duplex Apartment (BSI 2020, CC BY 4.0); TU Wien escape-route test model ([doi:10.48436/a185k-86v39](https://doi.org/10.48436/a185k-86v39), CC BY 4.0). They are fetched by script and not redistributed here.

## Licence

The code is released under the [MIT Licence](LICENSE). The open IFC models keep their own licences and are fetched from the sources listed in [Credits](#credits). The repository does not redistribute those IFC files. Figures in `docs/qa/img` derived from those models carry the attributions given with the figures where they are published.
