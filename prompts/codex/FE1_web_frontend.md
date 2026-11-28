# Task FE1 (Codex): web front end for the egress checker

(First written for Antigravity; reassigned to Codex CLI so it could start without waiting. Antigravity later tests the result in a browser, see `prompts/antigravity/AG1_ui_test.md`.)

You are working in the repository `<repo>`. Work **only inside `web/static/`**: create `index.html`, `style.css`, `app.js` (split into a few ES modules if it grows) and a short `README.md`. Do not modify any other file: the Python checker, the FastAPI app (`web/app.py`), contracts and tests are owned by someone else. Do not edit either `sample_results.json`.

## What the product is
`ifc-egress-agent` checks two fire-escape rules in an IFC building model (Hong Kong FS Code 2011, 2024 edition):
1. **Exit door width** – each exit door must be at least the width Table B2 requires for the storey's occupant capacity.
2. **Travel distance** – from the most remote point of each room, the walking distance to the nearest exit door's centre must not exceed 18 m (storey with one exit) or 36 m (two or more exits).

The Python back end produces one JSON document per check run. Its exact shape is defined in `contracts/results.schema.json` (read it first). `web/static/sample_results.json` is real output for a published five-storey test building (TU Wien escape-route model): 112 findings, walls, doors, a distance field per storey, and some spaces with `"checked": false` (lift shafts, balconies) that must be drawn as **not checked** (e.g. hatched grey with the `note` on hover), never as passing. A smaller one-storey example with every severity is `contracts/examples/sample_results.json`; make sure both render well. Your job is the page a reviewer or architect uses to run a check and understand the result at a glance.

## Back-end API (served by FastAPI from the same origin; static files are served at `/`)
- `GET /api/samples` → `[{"id": "office_l1", "name": "Office L1 (synthetic)", "description": "..."}]`
- `POST /api/check` with multipart form field `file` (an `.ifc` file) → results JSON, or HTTP 400 `{"error": "message"}`
- `POST /api/check/sample/{id}` → results JSON

The API already exists: `uv run --no-sync uvicorn web.app:app --port 8765` from the repo root serves it together with `web/static/`. When the page is opened as plain static files (no API, `/api/samples` fails), it must fall back to loading `sample_results.json` and show a small "Demo data – back end not running" banner.

Note the travel limit differs per storey (18 or 36 m): read it from each storey's travel-distance findings (`required.value`), not from one global number.

## Must have
1. **Input**: drag-and-drop or file picker for `.ifc`, plus a sample picker. Show progress while checking, and show API errors in plain language.
2. **Summary bar**: counts by severity (fail / data issue / pass; `warning` may be 0), ruleset name, and a clear notice when `ruleset.verified` is false ("thresholds not yet verified against the code").
3. **Plan view** for the selected storey (tabs if several storeys):
   - distance field as a heatmap on a `<canvas>` (sequential, colour-blind-safe palette such as viridis; `null` cells transparent) with a colour scale legend in metres and the limit marked on it;
   - walls, room outlines, doors and paths as an **SVG overlay** on top (crisp, clickable). Doors coloured by status, exits marked distinctly;
   - room labels with `max_travel_m`; failing rooms get an outline in the fail colour;
   - hover anywhere shows the walking distance at the cursor; zoom (wheel) and pan (drag), and a "fit" button;
   - toggle layers: heatmap, paths, labels.
   - Model coordinates are metres with **y pointing up**; flip for screen space. Use `storey.bounds` for the initial fit.
4. **Findings list** beside the plan: grouped or filterable by rule and severity (default: hide `pass`), sorted with fails first. Each row shows element name, measured vs required, and severity as both colour **and** text/icon (not colour alone).
5. **Linking both ways**: clicking a finding highlights its element on the plan (door point, room polygon, or the route `path` from the farthest point to the exit) and pans to it; clicking a room or door on the plan selects its finding.
6. **Detail panel** for the selected finding: the plain-language `message`, measured vs required, `fix_hint`, the rule's `citation` (document, clause, page, link) and `assumptions` from the ruleset, and a "copy GlobalId" button.

## Constraints and taste
- Plain HTML + CSS + vanilla JavaScript (ES modules are fine). **No build step and no npm**; no external CDN either, so it runs offline after `git clone`. Files: `index.html`, `app.js` (split into a few modules if it grows), `style.css`.
- Calm, professional look suitable for an engineering tool: neutral greys, one accent colour, status colours (fail red, data issue amber, pass green) used sparingly; readable at 1280 px wide and still usable at 1024 px.
- Keep the code readable: small functions, no frameworks, comments only where the logic is non-obvious (e.g. coordinate transforms).
- Do not invent data or fields that are not in the schema. Do not edit `sample_results.json`.

## How to verify without seeing the page
You cannot look at the page, so make the logic checkable:
- Keep the pure logic (coordinate transform, colour scale, finding/element lookups, per-storey limit) in a module with no DOM access, e.g. `web/static/lib.js`, and test it with a small Node script `web/static/lib.test.mjs` run by `node web/static/lib.test.mjs` (no npm packages). Load both sample JSON files in that test and assert, for example, that every finding's element can be found on a storey, every storey has a limit, and transforms map `storey.bounds` corners inside the viewport.
- Run `node --check` on every `.js` file.
- Start the API (command above) and fetch `/`, `/app.js`, `/api/samples` and `POST /api/check/sample/office_l1` with Python's `urllib` to confirm the page and API are served together. Stop the server afterwards.

## Done means
The page loads the sample in demo mode and through the API; it shows the heatmap with walls and doors in the right places on every storey tab; the failing rooms on "Floor 0" are highlighted; unchecked spaces look different from passing ones; clicking each finding highlights the right element (switching storey tab if needed) and shows its details. `node web/static/lib.test.mjs` passes and every `.js` file passes `node --check`. Include a short `web/static/README.md` describing the file structure and how the page talks to the API. In your final message, list the files, the commands you ran with their results, and anything in the contract that was unclear.
