# Task AG1 (Antigravity): test the web page in a browser like a first-time user

Open the folder `<repo>`. **Do not modify any existing file.** You only create files under `docs/qa/`.

## Context
`ifc-egress-agent` checks two fire-escape rules in IFC building models (exit door width; walking distance from each room's most remote point to the nearest exit: 18 m with one exit on the storey, 36 m with two or more). The web page in `web/static/` shows the results as a plan with a distance heatmap, a findings list and a detail panel. It was written by another agent that could not see it in a browser. You can, so you are the first real user.

## Start the app
If http://localhost:8000 already answers, the app is running: just use it. Otherwise, from the repo root in a terminal: `uv run uvicorn web.app:app --port 8000`, open http://localhost:8000, and stop that server when you are done.

## Try these, in order
1. First impression: without reading anything else, can you tell what the page does and what to click first?
2. Pick each sample in the sample picker (Office L1, Dead-end corridor, TU Wien exits marked, TU Wien as published, FZK-Haus). For each: does the plan appear in the right place, do walls/doors/rooms line up with the heatmap, are the summary counts consistent with the list?
3. "Dead-end corridor": click each failing finding. Does the plan highlight the right room or door and show the route to the exit? Is the detail panel clear (measured vs required, clause, fix hint)?
4. "TU Wien exits marked": switch storey tabs; on "Floor 0" check the failing office rooms; check that lift shafts and balconies look *not checked* rather than passing.
5. "TU Wien as published": there are no exits marked, so there is no heatmap. Does the page explain that clearly, and is the list of likely exits readable?
6. Upload a file: `samples/synthetic/office_l1.ifc`. Then upload a non-IFC file (e.g. `README.md`) and check the error message.
7. Hover (distance at cursor), zoom with the wheel, pan by dragging, "fit", and the layer toggles.
8. Resize the window to about 1024 px wide.
9. Open the browser console and note any errors or warnings.

## Deliverables (under `docs/qa/` only)
- `docs/qa/ui_review.md`: a table of issues ranked by severity (blocker / major / minor / polish), each with steps to reproduce, expected, actual, and a screenshot file name. Then 3–5 concrete suggestions that would make the page clearer for an architect. Keep it factual; do not propose rewriting the page.
- Screenshots in `docs/qa/img/` for each issue.
- Three clean screenshots for the project README, at 1440×900, saved as:
  - `docs/qa/img/readme_overview.png`: "TU Wien exits marked", storey "Floor 0", one failing room selected so its route is visible;
  - `docs/qa/img/readme_dead_end.png`: "Dead-end corridor" with the narrow exit door finding selected;
  - `docs/qa/img/readme_no_exits.png`: "TU Wien as published", showing the "no exits marked" data issue with its likely exits.

In your final message, list the issues you found (one line each) and the files you created.
