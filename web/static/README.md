# IFC Egress Checker frontend

- `index.html` and `style.css` provide the review workspace and responsive layout.
- `app.js` handles the API, sample and file inputs, filters, summary, and finding details.
- `plan.js` draws the distance field on a canvas and the plan geometry in an SVG overlay.
- `lib.js` provides DOM-free plan and report logic. `lib.test.mjs` uses both checked-in results files and inline fixtures for optional fields.

From the repository root, run `uv run --no-sync uvicorn web.app:app --port 8765` and open `http://127.0.0.1:8765/`. The page lists models and their descriptions with `GET /api/samples` and opens the first available sample via `POST /api/check/sample/{id}`. Selecting an IFC file sends it as the multipart `file` field to `POST /api/check`. A successful upload clears the sample selection and displays the uploaded filename. The error banner can be dismissed while the current report stays open.

For offline demo mode, run `python -m http.server 8765 --directory web/static` and open the same address. If the API is unavailable, the page automatically loads `sample_results.json`. When opening `index.html` directly and the browser blocks reading nearby files, use **Open sample_results.json** in the demo banner and select the bundled file. The chooser also accepts the smaller report at `contracts/examples/sample_results.json`.

The legend labels and marks each distinct travel limit reported for the current storey. Storeys without a distance field disable Heatmap and restore the previous preference when a field is available again. Hover readings show one decimal place and use `≈` for grid cells larger than 0.25 m. The storey heading uses `exits_connected` when provided and otherwise counts marked exits without a travel-distance data issue.

Selecting a finding keeps the current zoom, pans only as needed to reveal the element, dims other routes, and brings the details into view. Findings without drawable geometry still open their details. A finding’s `related_elements`, when supplied, appear as door buttons with their notes. Each button highlights its door on the plan, switching storeys if needed. Finding messages and suggested fixes appear as supplied by the checker.

Rooms use `space.parts` when populated and fall back to `space.polygon`. Spaces with `checked: false` use grey hatching and show the supplied note on hover. Labels show only the lines that fit inside a room polygon.

Run `node web/static/lib.test.mjs` to check the pure logic. Use `node --check` on each JavaScript file for syntax checks.
