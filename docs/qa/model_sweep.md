# Six-model IFC egress sweep

The checker ran against the six original IFCs in the sample manifest and three scratch copies with candidate doors marked. The sweep rendered and inspected 26 original storeys and 10 storeys from the marked scenarios. The slab-only Smiley West roof required a blank plot because the checker exports only storeys with a space, door or wall. JSON, CLI logs, full-size plots and marked IFCs were written to scratch. Model names, sources and licences are in [the sample manifest](../../samples/open_samples.json).

Results below use **fail / warning / data issue / pass** and count findings from both rules. “In file” counts distinct doors with `FireExit=true` or `IsExternal=true`. The parenthesis gives the number with `FireExit=true`. The proposed column gives the number of *additional* marks. Timings are elapsed Windows CLI runs including process startup, model loading and JSON writing. The ruleset was unverified during the sweep.

| Model | IFC storeys | Spaces | Doors | Exits in file (FireExit) | Original findings | With proposed exits | CLI time, original / proposed |
| --- | ---: | ---: | ---: | ---: | --- | --- | ---: |
| `fzk_haus` | 2 | 7 | 5 | 0 (0) | 0 / 0 / 2 / 0 | +2, 0 / 0 / 1 / 8 | 1.7 / 1.6 s |
| `duplex` | 4 | 21 | 14 | 4 (0) | 0 / 0 / 2 / 14 | Dry run found zero candidates | 1.4 s / — |
| `tuwien_custom` | 5 | 109 | 73 | 0 (0) | 0 / 0 / 5 / 0 | +16, 9 / 0 / 0 / 103 | 5.7 / 6.1 s |
| `rwth_digitalhub` | 3 | 64 | 64 | 8 (0) | 0 / 3 / 1 / 51 | +15, 0 / 1 / 0 / 80 | 10.8 / 13.6 s |
| `kit_smiley_west` | 5 | 140 | 170 | 70 (0) | 0 / 0 / 1 / 180 | Dry run found zero candidates | 13.5 s / — |
| `tuwien_realworld` | 7 | 111 | 81 | 34 (32) | 2 / 0 / 1 / 107 | Original flags used | 16.7 s / — |

Every checker run produced a JSON report. The longest finished in 16.7 s. The DigitalHub marked copy is an additional sensitivity run for the unmarked basement. The CLI marked all 15 hints, including 13 in the basement and two at the ground-floor façade. These scenarios use automatically generated candidates and still require review of the doors' escape function.

## Assembly walls missing from the plan

The TU Wien real-world report initially had six wall polygons on OG1 and 109 passes across the model. In the IFC, for example, wall `#181024` has an axis representation and an `IfcRelAggregates` relationship whose parts carry the solid geometry. On EG the corresponding wall `#54160` aggregates insulation `#54212` and gypsum board `#54267` and `#54319`. DigitalHub curtain wall `#169081` likewise has no direct body and aggregates glazing, mullions and doors. The loader now recovers wall geometry from the parts where the parent has no usable footprint. The routing mask tests each part's height against the walking band. All wall entities in the two affected files then had a footprint. Commit `692219e`. [buildingSMART IFC wall decomposition](https://standards.buildingsmart.org/IFC/DEV/IFC4_3/HTML/lexical/IfcWall.html)

![Before and after loading assembled walls on OG1](img/sweep_tuwien_realworld_og1.png)

*Checker-generated comparison of OG1 walls and door spans. The model is from TU Wien Research Data, CC BY 4.0. [doi:10.48436/wzp90-dmf60](https://doi.org/10.48436/wzp90-dmf60)*

## DigitalHub toilet stalls reported unreachable

Eight toilet rooms on E00_OKRD and E01_OKRD had partly unreachable areas. Wall `#222108` has three 700 mm wide unfilled openings `#222292`, `#222336` and `#222379` at 0.00–2.00 m. The room body `#3782` starts at 0.00 m while the storey datum is −0.15 m. The checker disables automatic wall void subtraction and previously reopened only filled doors, so all three stall entrances disappeared. The fix uses floor-level unfilled openings from their host relationships, checks the opening against the nearby space floor and the existing walking band, and exposes the resulting gaps in the plan. All eight toilet-room failures became passes. Commit `22d0311`. [buildingSMART IfcOpeningElement](https://standards.buildingsmart.org/IFC/DEV/IFC4_3/HTML/lexical/IfcOpeningElement.html)

![DigitalHub toilet-stall distance field before and after the opening fix](img/sweep_rwth_stalls.png)

*Checker-generated comparison of the west women's WC on E00_OKRD. Grey stall interiors had no route before the fix. The red line shows one route through a recovered opening. The model is from RWTH Aachen University, E3D, under the MIT license. [DigitalHub](https://github.com/RWTH-E3D/DigitalHub)*

## Reported path cut across a wall corner

On TU Wien custom Floor 0, the polyline for space `#35461` crossed about 0.10 m of wall `#44728` near x = 6.1 m and y = −2.8 m. The original grid path cleared the wall. The one-cell Douglas–Peucker tolerance removed the turn when serializing the path. The report now removes collinear points only. Duplex Level 1 and Smiley West upper-floor routes showed the same mechanism. Commit `e5705bc`.

![Floor 0 path before and after preserving the turn](img/sweep_tuwien_custom_corner.png)

*Checker-generated comparison of a Floor 0 corridor route in the proposed-exit scenario. The model is from TU Wien Research Data, CC BY 4.0. [doi:10.48436/a185k-86v39](https://doi.org/10.48436/a185k-86v39)*

## Grid moves clipped door jambs

On DigitalHub E01_OKRD a path for space `#6391` cut about 0.10 m of wall `#194092` near door `#197864` even in the unsimplified grid path. The cell-centre tests accepted a diagonal move that crossed solid wall between cells near the edge of a re-opened door span. The graph now tests each accepted segment against the solid wall footprint with doorway areas removed. A synthetic jamb case reproduces the original crossing. Commit `879ff76`.

## A marked door served only an excluded area

TU Wien real-world EG door `#141870` has `FireExit=false` and `IsExternal=true`. Its nearest space, `#145630` (`Müll`), is flagged external, roughly 0.03 m away in plan. The nearest eligible interior footprint is about 1.52 m away. The doorway and excluded floor formed an isolated island, which previously received a distance field. The checker now requires an exit's component to contain a walkable cell inside an eligible space. This door produces a travel-distance data issue. Commit `b0b9b33`.

## Failure paths appeared on other storeys

The TU Wien custom marked copy showed Floor 0 dashed failure routes over Floor 1, Floor 2 and Floor 3. The plotting tool iterated the file-wide finding list after selecting a storey. The tool now filters findings, paths, counts and displayed limits by storey. Commit `f19b166`.

## Unmarked exits and author-supplied exterior flags

FZK-Haus and the TU Wien custom file have zero original exit marks. FZK-Haus's ground-floor hints are `Haustuer` and `Terrassentuer`. Its attic has one space and zero doors. Duplex marks only four Level 1 doors and gives Level 2 and Roof zero exit marks. DigitalHub's B01_OKRD and Smiley West's KG contain doors but have zero original marks. DigitalHub proposed both basement stair doors and other doors hosted by walls flagged external. The scratch copy used all candidates for sensitivity. Smiley West has 20 `IsExternal` balcony doors on each upper storey, for example `#89493` on 1.OG. The checker assigns them to the authored storeys and uses its existing `IsExternal` rule. Their exit function needs author confirmation. Model flags and the same-storey scope explain these results.

## TU Wien custom Floor 0 exceeds its single-exit limit

With proposed exits, Floor 0 has one marked doorway and nine travel-distance failures between 20.3 and 38.0 m. The long routes go through the modeled door sequence from the office wing to the marked door. The findings persisted after both route fixes. The 18 m limit follows the one-door scenario and the modeled layout.

## DigitalHub door dimensions disagree in the source

Doors `#29733`, `#45630`, `#50845` and `#50966` have approximately 2.27 m `OverallWidth` and 0.95 m `OverallHeight`, while their mapped door bodies and quantity sets are around 1.01 m wide and 2.25 m high. The width rule reads the published `OverallWidth` under its existing precedence. This appears to be an export error. The intended usable width requires source confirmation.

## TU Wien real-world basement reachability remains unresolved

After restoring wall assemblies, UG1 lost access to 29.9 m² of `Rampe` (`#34951`) and 13.9 m² of `Einstellräume` (`#34434`). Walls `#13872` and `#21761` separate parts of their projected footprints. In a diagnostic rerun, omitting either wall restored access to the storage space and to about half the cut-off ramp. `#13872` has no opening relationship. `#21761` has a filled opening `#22386` at a different point. The ramp space also has virtual boundaries and a body extending from −3.30 m to −0.22 m. The 2D single-storey check cannot verify how those boundaries connect along the slope. The two findings are retained pending confirmation against the sloped geometry.

## Verification

The Python suite passed all 42 tests with the main checkout's venv and worktree imports. The Node suite passed all seven tests. The two additions to `rules.yaml` describe connected exit sources and floor-level unfilled openings.
