# IFC Egress Checker frontend

- `index.html` and `style.css` provide the review workspace and responsive layout.
- `app.js` handles the API, sample and file inputs, filters, summary, and finding details.
- `plan.js` draws the distance field on a canvas and the plan geometry in an SVG overlay. The paths layer shows issue routes and the selected finding’s route.
- `lib.js` provides DOM-free coordinate transforms, colour mapping, and finding lookups. `lib.test.mjs` tests those functions with both checked-in results files.

From the repository root, run `uv run --no-sync uvicorn web.app:app --port 8765` and open `http://127.0.0.1:8765/`. The page lists models with `GET /api/samples` and opens the first available sample via `POST /api/check/sample/{id}`. Selecting an IFC file sends it as the multipart `file` field to `POST /api/check`.

For offline demo mode, run `python -m http.server 8765 --directory web/static` and open the same address. If the API is unavailable, the page automatically loads `sample_results.json`. When opening `index.html` directly and the browser blocks reading nearby files, use **Open sample_results.json** in the demo banner and select the bundled file. The chooser also accepts the smaller report at `contracts/examples/sample_results.json`.

The legend reads the travel limit from each storey’s findings. It reports an unavailable limit if the findings omit it or disagree. Findings without a drawable element still open their details. Spaces with `checked: false` use grey hatching and show the supplied note on hover.

Run `node web/static/lib.test.mjs` to check the pure logic. Use `node --check` on each JavaScript file for syntax checks.
