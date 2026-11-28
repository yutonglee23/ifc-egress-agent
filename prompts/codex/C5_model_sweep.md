# Task C5 (Codex): run the checker on six real IFC models and fix what breaks

You are working in a git worktree of `ifc-egress-agent`: `<worktree>`, on branch `codex/model-sweep`. Make all code changes and commits **here**. Another reviewer will read your diff before it is merged, so keep commits small and focused, with messages starting `[codex]`.

## Environment
- The Python environment lives in the main checkout. Run everything from the worktree with the main venv and the worktree's code first on the path:
  - PowerShell: `$env:PYTHONPATH = "<worktree>"; .venv\Scripts\python.exe -m pytest -q`
  - same interpreter for `-m egress.report`, `tools/plot_results.py`, `tools/mark_exits.py`.
- The open models are **not** in the worktree; read them from `data\raw\<id>\` (ids and licences in `samples/open_samples.json`): fzk_haus, duplex, tuwien_custom, rwth_digitalhub, kit_smiley_west, tuwien_realworld. Do not copy them into the repository.
- Read README.md first, especially "What running it on real models taught me" and the review-regression table: those are the kinds of problems you are looking for, and they are already fixed.

## What to do
1. For each model run the checker (`-m egress.report MODEL -o <scratch>/<id>.json`), time it, and plot every storey (`tools/plot_results.py`, `--storey N`). Where no exits are marked, also run `tools/mark_exits.py MODEL` (dry run) to see the candidates, then write a marked copy to a scratch folder **outside** the repo and check that too.
2. Look hard at the plots and findings for anything that is a checker problem rather than a property of the model: crashes or tracebacks; rooms that look connected in the plot but are reported unreachable; routes through walls; doors drawn in the wrong place or rotated; exits counted on the wrong storey; absurd distances; spaces or walls missing from the plan; runtimes over ~30 s per model; data issues that are really loader bugs (units, placements, representation types).
3. For each problem, find the root cause in the IFC data (inspect entities with IfcOpenShell) and decide:
   - **checker bug** → fix it in `egress/` with a regression test that does **not** depend on `data/raw/` (hand-built dataclasses as in `tests/test_rules_unit.py`, or a synthetic IFC via `tools/make_test_ifc.py`);
   - **genuine model property** (e.g. exits really not marked, a room really without a door) → document it, no code change.
4. Do not change thresholds in `rules.yaml`, the results contract, `web/static/`, or the README's existing text. You may add assumptions to `rules.yaml` only if a fix changes behaviour that an assumption describes, and say so.
5. All tests must pass at the end: `python -m pytest -q` (as above) and `node web/static/lib.test.mjs`.

## Deliverable
- Code fixes and tests, committed on `codex/model-sweep`.
- `docs/qa/model_sweep.md`: one table row per model (storeys, spaces, doors, exits marked in the file, results with and without proposed exits, runtime), then one short section per anomaly: what you saw, root cause, fix or reason for no fix, commit hash. Include at most 6 small PNG figures (under 200 KB each) in `docs/qa/img/sweep_*.png`, with the model's attribution under each figure.

In your final message: the list of commits, the anomalies found, and anything you suspect but could not resolve.
