# Synthetic IFC4 egress fixtures

From the repository root, generate both fixtures or build a single floor plan.

```powershell
uv run --no-sync python tools/make_test_ifc.py --all
uv run --no-sync python tools/make_test_ifc.py samples/synthetic/office_l1.json
```

Each command writes an `.ifc` beside its source JSON. Run the commands independently with a fresh output filename. The CLI reports a filename conflict if the corresponding IFC already exists.

## Floor-plan format

The top-level object has a project `name`, `units` set to `"m"`, and a `storeys` array. Each storey has a `name`, floor `elevation`, extrusion `height`, and three arrays.

| Array | Fields |
| --- | --- |
| `walls` | `id`, `start`, `end`, `thickness`. The two points describe the wall centre line. |
| `spaces` | `id`, `name`, `long_name`, `polygon`. List the footprint vertices in perimeter order as `[x, y]` pairs. The generator closes the polygon. |
| `doors` | `id`, `name`, `wall` (host wall ID), `center` (an `[x, y]` point on the host centre line), `width`, `height`, `is_external`, `fire_exit`. The last two fields are JSON booleans. |

Use metres for coordinates and dimensions and distinct IDs within each storey. Use `null` for a door width to leave `IfcDoor.OverallWidth` unset. Its body and opening still have a nominal width of 0.80 m. Walls, spaces, and doors expose their JSON IDs in `EgressTest.SourceId`. An opening uses its door's ID prefixed with `OPEN-`.

## Expected findings

The fixture expectations use an 800 mm width threshold and the repository's illustrative 20 m travel limit. The distances below are approximate maxima from a 0.25 m grid. [Reference calculation](../../contracts/examples/make_sample.py)

| Layout | Exit width and data quality | Travel distance |
| --- | --- | --- |
| `office_l1.json` | Exit North (`E-02`) is 750 mm. Exit East (`E-01`) is 1,050 mm and supplies a passing width case. Interior door `D-05` has missing `OverallWidth`. | Open Office A (`SP-101`) at 22.2 m, Corridor (`SP-C01`) at 20.5 m, and Workshop (`SP-105`) at 22.6 m exceed 20 m. |
| `dead_end_l1.json` | Exit West (`E-01`), the only exit, is 750 mm. | Five rooms open onto a 32 m corridor. The Meeting Room (`SP-203`) at 20.5 m, Studio (`SP-204`) at 26.5 m, Corridor (`SP-C01`) at 31.6 m, and East Workshop (`SP-205`) at 37.2 m exceed 20 m. From a point near the workshop's east wall, the horizontal separation alone is 31.8 m to the west exit. |
