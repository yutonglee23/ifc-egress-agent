# Task C6 (Codex): fix what the second review (R2) found still open

Work in the git worktree you are started in (a branch off `main`); commit there with messages starting `[codex]`. A reviewer reads the diff before merging, so keep commits small: one item per commit, each with its regression test.

Environment: the Python environment is in the main checkout. Run, from the worktree root:
`$env:PYTHONPATH = (Get-Location).Path; .venv\Scripts\python.exe -m pytest -q` and `node web/static/lib.test.mjs`.

Read first: `docs/reviews/R2_codex.md` (the review, with counter-examples), `README.md` ("What running it on real models taught me" and the two review sections), `contracts/results.schema.json`. Do not edit `web/static/` (another agent owns the front end) or the README text; you may extend the contract only where an item below says so, with optional fields only.

## Items (each: fix + a test that fails before and passes after)
1. **Isolated fragments of a space pass.** A polygon part of a space that has walkable cells but none reachable must fail the space, whatever its size. Keep a tolerance only for unreachable cells that touch a blocked cell (rasterisation slivers along walls). Do not drop space parts smaller than 0.05 m² silently: keep them, or report them.
2. **A space spanning disconnected areas takes the most generous limit.** Evaluate each connected area of a space separately (its own exit count, limit, farthest point and route) and report the worst.
3. **A door outside a continuous wall opens the wall.** Only reopen a wall where the door actually sits in it: the door fills an opening in that wall (`FillsVoids`) or its body overlaps the wall's footprint. Otherwise do not open anything, and report a data issue for that door if it is an exit.
4. **Door openings meet inside a narrow lift shaft.** Shaft footprints must be subtracted from the walkable area after the door openings are added, and also where another space's outline overlaps the shaft.
5. **Storey without `ObjectPlacement`.** The fallback compares a relative `Elevation` with world-coordinate walls. Derive the storey's world floor height from the geometry instead (e.g. the lowest point of its spaces' bodies), and say in a comment why.
6. **Door width passes before the missing-area check** (2 people known, another space without area). Apply the lower-bound rule to every pass path, including "no minimum applies".
7. **Shared property set through separate relationships.** Count every element using the Pset (all `IfcRelDefinesByProperties` that reference it), not just one relationship's `RelatedObjects`; unshare when more than one element uses it. Apply in `egress/ifc_edit.py` (used by the MCP server and `tools/mark_exits.py`).
8. **Output path race.** Create the output file exclusively (fail or pick the next free name if it appears between the check and the write).
9. **Unassigned elements.** Do not run the rules on the `__unassigned__` group as if it were a storey: report each unassigned door and space as a data issue instead. Add the loader's warnings to the results as an optional `model.warnings` (array of strings) in the contract.
10. **Unit prefixes and area units.** Support all SI prefixes (DECA, HECTO, KILO, DECI, CENTI, MILLI, MICRO, ...) and square the prefix for area units (cm² → 1e-4 m²). Test `0.09 dam` = 900 mm and `20000 cm²` = 2 m².
11. **MCP version check.** Use a content hash (not only `st_mtime`) as the model version; `get_finding` must re-run the check when the model changed instead of mixing an old finding with new properties.
12. **Upload size.** Reject requests whose `Content-Length` exceeds the limit before the multipart body is parsed (HTTP 413 with the same `{"error": ...}` shape), and turn file-write errors into readable 400s.
13. **Contract additions for the front end** (optional fields): `space.parts` (list of polygons, all parts of a multi-part space; keep `polygon` as the largest part for compatibility) and `storey.exits_connected` (number of marked exits that connect to the walkable area).

## Done means
All Python and Node tests pass; every item has a commit and a test; the results of `-m egress.report` on `samples/synthetic/*.ifc` are unchanged except where an item intends a change (say which). In your final message: the commits (hash + one line), anything you could not fix, and any behaviour change the README must now describe.
