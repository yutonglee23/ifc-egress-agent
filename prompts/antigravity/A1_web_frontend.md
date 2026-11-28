# Task A1 (Antigravity): web front end for the egress checker

Open the folder `<repo>` and work **only inside `web/static/`**. Do not modify any other file (the Python checker, contracts and tests are built by someone else at the same time).

## What the product is
`ifc-egress-agent` checks two fire-escape rules in an IFC building model:
1. **Exit door width** – each exit door must be at least a minimum clear width.
2. **Travel distance** – from any point in a room, the walking distance to the nearest exit must not exceed a limit.

The Python back end produces one JSON document per check run. Its exact shape is defined in `contracts/results.schema.json` (read it first). `web/static/sample_results.json` is real output for a published five-storey test building (TU Wien escape-route model): 112 findings, walls, doors, a distance field per storey, and some spaces with `"checked": false` (lift shafts, balconies) that must be drawn as **not checked** (e.g. hatched grey with the `note` on hover), never as passing. A smaller one-storey example with every severity is `contracts/examples/sample_results.json`; make sure both render well. Your job is the page a reviewer or architect uses to run a check and understand the result at a glance.

## Back-end API (served by FastAPI from the same origin; static files are served at `/`)
- `GET /api/samples` → `[{"id": "office_l1", "name": "Office L1 (synthetic)", "description": "..."}]`
- `POST /api/check` with multipart form field `file` (an `.ifc` file) → results JSON, or HTTP 400 `{"error": "message"}`
- `POST /api/check/sample/{id}` → results JSON

While you develop, the API does not exist yet. Serve the folder with `python -m http.server 8000` from `web/static/`. When `/api/samples` fails, the page must fall back to loading `sample_results.json` and show a small "Demo data – back end not running" banner.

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

## Done means
Served from `web/static/` with `python -m http.server`, the page loads the sample in demo mode, shows the heatmap with walls and doors in the right places on every storey tab, the failing rooms on "Floor 0" are highlighted, unchecked spaces look different from passing ones, and clicking each finding highlights the right element (switching storey tab if needed) and shows its details. Include a short `web/static/README.md` describing the file structure and how the page talks to the API. In your final summary, list anything in the contract that was unclear.
