# Task C3 (Codex): generate synthetic IFC test models from a JSON floor plan

You are helping build `ifc-egress-agent` (Python, managed with uv; dependencies are already installed in `.venv`). It checks exit-door width and room-to-exit travel distance in IFC models. The tests need small IFC files whose violations are **known in advance**. Write a generator that turns a simple JSON floor-plan description into a valid IFC4 file using **IfcOpenShell's API** (`ifcopenshell.api`, version 0.9 is installed – check `help()` / the installed source if an API name differs from what you remember).

## Files to create (only these)
- `tools/make_test_ifc.py` – CLI: `uv run --no-sync python tools/make_test_ifc.py samples/synthetic/<name>.json` writes `samples/synthetic/<name>.ifc` next to it. Also support `--all` to build every JSON in `samples/synthetic/`.
- `samples/synthetic/office_l1.json` – the layout below.
- `samples/synthetic/dead_end_l1.json` – a second layout of your own design: one storey, a long corridor (about 30 m) with a single exit at one end, 4–6 rooms, so that at least one room is clearly far from the exit; include one exit door narrower than 800 mm.
- `samples/synthetic/README.md` – the JSON format and, for each layout, the violations it is designed to contain.
- `tests/test_make_test_ifc.py` – pytest: builds both models into a temp dir and asserts, by reading the IFC back with ifcopenshell, the counts of IfcBuildingStorey / IfcWall / IfcSpace / IfcDoor / IfcOpeningElement, each door's OverallWidth (or its absence), and Pset_DoorCommon.IsExternal on exit doors.

Do **not** modify anything in `egress/`, `contracts/`, `web/` or `pyproject.toml`.

## JSON format (keep it this simple)
```json
{
  "name": "Office L1",
  "units": "m",
  "storeys": [{
    "name": "Level 1", "elevation": 0.0, "height": 3.0,
    "walls": [{"id": "W-S", "start": [0,0], "end": [24,0], "thickness": 0.2}],
    "spaces": [{"id": "SP-101", "name": "101", "long_name": "Open Office A",
                "polygon": [[0.1,0.1],[7.9,0.1],[7.9,4.9],[0.1,4.9]]}],
    "doors": [{"id": "D-01", "name": "D01", "wall": "W-C1", "center": [7.0,5.0],
               "width": 0.9, "height": 2.1, "is_external": false, "fire_exit": false}]
  }]
}
```
`width` may be `null`, meaning: create the door **without** OverallWidth (a deliberate data-quality problem).

## IFC requirements
- IFC4, SI units (metre), IfcProject → IfcSite → IfcBuilding → IfcBuildingStorey, with elements contained in their storey.
- Walls: IfcWall with a body representation extruded from the centre line (thickness × height). Use the JSON `id` as the element `Name` and also store it in a property set `EgressTest` → `SourceId` on every element, so tests can find elements.
- Spaces: IfcSpace with `Name` and `LongName`, body = the polygon extruded to the storey height, aggregated under the storey.
- Doors: IfcDoor with `OverallWidth` / `OverallHeight` (omit width when null), a simple box body (width × wall thickness × height) so geometry-based readers can find it, placed centred on `center`, local X along the host wall. Create an IfcOpeningElement in the host wall and relate it with IfcRelVoidsElement and IfcRelFillsElement.
- `Pset_DoorCommon` with `IsExternal` and `FireExit` booleans.
- Give every element a GlobalId (the API does this) and write with `model.write(path)`.

## office_l1.json layout (all coordinates in metres, one storey "Level 1", height 3.0, wall thickness 0.2)
Walls (centre lines): W-S (0,0)-(24,0); W-N (0,12)-(24,12); W-W (0,0)-(0,12); W-E (24,0)-(24,12); W-C1 (0,5)-(24,5); W-C2 (0,7)-(24,7); W-P1 (8,0)-(8,5); W-P2 (16,0)-(16,5); W-P3 (12,7)-(12,12).
Spaces (rectangles, min/max corners): SP-101 "101" Open Office A (0.1,0.1)-(7.9,4.9); SP-102 "102" Open Office B (8.1,0.1)-(15.9,4.9); SP-103 "103" Meeting Room (16.1,0.1)-(23.9,4.9); SP-C01 "C01" Corridor (0.1,5.1)-(23.9,6.9); SP-104 "104" Studio (0.1,7.1)-(11.9,11.9); SP-105 "105" Workshop (12.1,7.1)-(23.9,11.9).
Doors: D-01 on W-C1 at (7,5) w 0.9; D-02 on W-C1 at (15,5) w 0.9; D-03 on W-C1 at (23,5) w 0.9; D-04 on W-C2 at (11,7) w 0.9; D-05 on W-C2 at (13,7) **width null**; E-01 "Exit East" on W-E at (24,6) w 1.05, is_external true, fire_exit true; E-02 "Exit North" on W-N at (2.4,12) w 0.75, is_external true, fire_exit true. All heights 2.1.

## Done means
`uv run --no-sync pytest tests/test_make_test_ifc.py -q` passes, and `uv run --no-sync python tools/make_test_ifc.py --all` writes both `.ifc` files. Keep the code clean and commented where the IFC API is non-obvious. In your final message, list what you built, the exact commands you ran and their results, and any IfcOpenShell API differences you had to work around.
