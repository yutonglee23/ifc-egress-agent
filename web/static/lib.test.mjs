import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import lib from "./lib.js";

const {
  boundsOf, connectedExitCount, distanceAt, distanceColor, fieldScale, fitBounds, formatDistanceReading,
  formatMeasure, geometryPoints, hasPlanGeometry, indexResults, locateFinding, modelToScreen, panToBounds,
  polygonAnchor, polygonContainsBox, rasterRowToCanvas, screenToModel, spacePolygons, travelLimits, zoomAt,
} = lib;
const read = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"));
const bundled = read("./sample_results.json");
const example = read("../../contracts/examples/sample_results.json");

function near(actual, expected, tolerance = 1e-8) {
  assert.equal(actual.length, expected.length);
  actual.forEach((value, i) => assert.ok(Math.abs(value - expected[i]) < tolerance));
}

for (const [results, limits] of [[bundled, [[36], [18], [36], [36], [36]]], [example, [[20]]]]) {
  test(`${results.model.file_name} has linkable findings and per-storey limits`, () => {
    const index = indexResults(results);
    assert.equal(index.findings.size, results.findings.length);
    assert.deepEqual(results.storeys.map((s) => travelLimits(index.byStorey.get(s.id))), limits);

    const ordered = [...index.findings.values()];
    assert.ok(ordered.slice(0, results.summary.by_severity.fail).every((f) => f.severity === "fail"));
    for (const finding of ordered) {
      const { storey, element } = locateFinding(index, finding);
      assert.equal(storey.id, finding.element.storey_id, finding.id);
      assert.equal(element.id, finding.element.global_id, finding.id);
      assert.ok(index.byElement.get(element.id).includes(finding));
      assert.ok(index.byStorey.get(storey.id).includes(finding));
      const points = geometryPoints(finding.geometry);
      if (finding.geometry.type === "point") near(points[0], element.position, 0.00051);
      else assert.ok(points.length >= 2, finding.id);
    }
  });

  test(`${results.model.file_name} fits and samples the grid on every storey`, () => {
    const index = indexResults(results);
    for (const storey of results.storeys) {
      const [minX, minY, maxX, maxY] = storey.bounds;
      const viewport = [660, 410];
      const camera = fitBounds(storey.bounds, ...viewport);
      const corners = [[minX, minY], [maxX, maxY], [minX, maxY], [maxX, minY]];
      for (const corner of corners) {
        const screen = modelToScreen(camera, corner);
        assert.ok(screen.every((value, i) => value > 0 && value < viewport[i]));
        near(screenToModel(camera, screen), corner);
      }
      assert.ok(modelToScreen(camera, [minX, minY])[1] > modelToScreen(camera, [minX, maxY])[1]);
      const anchor = [230, 160];
      near(screenToModel(zoomAt(camera, anchor, camera.scale * 2), anchor), screenToModel(camera, anchor));

      const field = storey.distance_field;
      const limits = travelLimits(index.byStorey.get(storey.id));
      const max = fieldScale(field, limits);
      assert.ok(limits.every((limit) => max >= limit) && max >= field.max_value);
      const values = new Set();
      for (let row = 0; row < field.rows; row += 1) {
        assert.equal(rasterRowToCanvas(row, field.rows), field.rows - 1 - row);
        for (let col = 0; col < field.cols; col += 1) {
          const x = field.origin[0] + (col + 0.5) * field.cell_size;
          const y = field.origin[1] + (row + 0.5) * field.cell_size;
          const value = distanceAt(field, screenToModel(camera, modelToScreen(camera, [x, y])));
          assert.equal(value, field.values[row][col]);
          values.add(value);
        }
      }
      assert.ok(values.has(null));
      assert.ok(values.size > 1);
      assert.equal(distanceAt(field, [field.origin[0] - 1, field.origin[1]]), null);
    }
  });
}

test("Floor 0 failures and excluded spaces are distinct", () => {
  const floor = bundled.storeys.find((s) => s.name === "Floor 0");
  const failingRooms = floor.spaces.filter((s) => s.checked !== false && s.status === "fail");
  const excluded = bundled.storeys.flatMap((s) => s.spaces).filter((s) => s.checked === false);
  assert.equal(failingRooms.length, 9);
  assert.ok(excluded.length > 0);
  assert.ok(excluded.every((s) => s.note?.length));
  const index = indexResults(bundled);
  assert.ok(excluded.every((s) => !index.byElement.has(s.id)));
});

test("optional thresholds and geometry can be absent", () => {
  const index = indexResults(example);
  const finding = example.findings[0];
  const unspecifiedFloor = { ...finding, element: { ...finding.element, storey_id: null } };
  const floor = example.storeys[0];
  assert.equal(locateFinding(index, unspecifiedFloor).storey, floor);
  const noFootprint = { ...finding, element: { ...finding.element, global_id: "missing" }, geometry: null };
  assert.deepEqual(locateFinding(index, noFootprint), { storey: floor, element: undefined });
  assert.deepEqual(geometryPoints(noFootprint.geometry), []);
  assert.deepEqual(geometryPoints({ type: "point", coords: [[1, 2]] }), []);
  assert.deepEqual(travelLimits([]), []);
  assert.equal(distanceAt(null, [1, 2]), null);
  assert.equal(formatMeasure({ value: null, unit: "mm" }), "Unavailable");
  assert.equal(formatMeasure({ value: 0, unit: "m", comparator: "<=" }), "≤ 0 m");
  assert.equal(formatMeasure({ value: 38, unit: "m" }), "38.0 m");
  assert.equal(formatMeasure({ value: 700, unit: "mm" }), "700 mm");
});

test("distance colours clamp to the ramp and labels can sit inside concave rooms", () => {
  assert.deepEqual(distanceColor(-1, 36), [68, 1, 84]);
  assert.deepEqual(distanceColor(40, 36), [253, 231, 37]);
  assert.deepEqual(distanceColor(18, 36), [33, 145, 140]);
  const room = [[0, 0], [6, 0], [6, 2], [2, 2], [2, 6], [0, 6]];
  assert.deepEqual(boundsOf(room), [0, 0, 6, 6]);
  const [x, y] = polygonAnchor(room);
  assert.ok(x > 0 && y > 0 && x < 6 && y < 6 && (x < 2 || y < 2));
});

test("selecting an element changes only the pan needed to reveal its bounds", () => {
  const fitted = fitBounds([0, 0, 20, 10], 200, 120);
  const exit = { position: [0, 2], line: [[0, 1], [0, 3]] };
  assert.equal(panToBounds(fitted, boundsOf([exit.position, ...exit.line]), 200, 120), fitted);

  const zoomed = { scale: 10, x: 10, y: 90 };
  assert.deepEqual(panToBounds(zoomed, [-3, 3, 0, 5], 200, 120), { ...zoomed, x: 30 });
  assert.deepEqual(panToBounds(zoomed, [3, -8, 5, -6], 200, 120), { ...zoomed, y: 40 });
  assert.deepEqual(panToBounds(zoomed, [3, 8, 5, 12], 200, 120), { ...zoomed, y: 120 });
  assert.equal(panToBounds(zoomed, [-5, -5, 25, 15], 200, 120), zoomed);
  const offscreen = panToBounds(zoomed, [25, 3, 28, 5], 200, 120);
  assert.deepEqual(offscreen, { ...zoomed, x: -80 });
  assert.equal(panToBounds(offscreen, [25, 3, 28, 5], 200, 120), offscreen);
  assert.equal(panToBounds(fitted, boundsOf([exit.position]), 200, 120, 14), fitted);
  const doorPan = panToBounds(zoomed, [20, 4, 20, 4], 200, 120, 14);
  assert.deepEqual(modelToScreen(doorPan, [20, 4]), [186, 50]);
});

test("mixed travel limits are unique, sorted and included in the distance scale", () => {
  const required = (value, unit = "m", rule_id = "travel_distance") => ({ rule_id, required: { value, unit } });
  const findings = [required(36), required(18), required(18), required(850, "mm"), required(10, "m", "door_width")];
  const limits = travelLimits(findings);
  assert.deepEqual(limits, [18, 36]);
  assert.equal(fieldScale({ values: [[24]] }, limits), 36);
  assert.equal(fieldScale({ values: [[42.3]] }, limits), 43);
});

test("connected exit counts prefer the reported value and otherwise exclude travel data issues", () => {
  const storey = { doors: [
    { id: "connected", is_exit: true }, { id: "disconnected", is_exit: true }, { id: "internal", is_exit: false },
  ] };
  const findings = [
    { rule_id: "travel_distance", severity: "data_issue", element: { global_id: "disconnected" } },
    { rule_id: "door_width", severity: "data_issue", element: { global_id: "connected" } },
  ];
  assert.equal(connectedExitCount(storey, findings), 1);
  assert.equal(connectedExitCount(storey, []), 2);
  assert.equal(connectedExitCount({ ...storey, exits_connected: 0 }, findings), 0);
  assert.equal(connectedExitCount({ ...storey, exits_connected: 2 }, findings), 2);
});

test("hover readings mark downsampled distances as approximate", () => {
  const field = { origin: [0, 0], cell_size: 0.5, rows: 1, cols: 2, values: [[3.26, null]] };
  assert.equal(formatDistanceReading(field, [0.1, 0.1]), "≈ 3.3 m");
  assert.equal(formatDistanceReading({ ...field, cell_size: 0.25 }, [0.1, 0.1]), "3.3 m");
  assert.equal(formatDistanceReading(field, [0.6, 0.1]), "—");
  assert.equal(formatDistanceReading(field, null), "—");
});

test("multi-part room geometry includes separate polygons and retains the legacy fallback", () => {
  const polygon = [[0, 0], [4, 0], [4, 4], [0, 4]];
  const separatePart = [[10, 0], [12, 0], [12, 2], [10, 2]];
  const parts = [polygon, separatePart];
  assert.deepEqual(spacePolygons({ polygon, parts }), parts);
  assert.deepEqual(spacePolygons({ polygon }), [polygon]);
  assert.deepEqual(spacePolygons({ polygon, parts: [] }), [polygon]);
  assert.deepEqual(boundsOf(spacePolygons({ polygon, parts }).flat()), [0, 0, 12, 4]);
});

test("empty geometry is equivalent to null when locating a finding on the plan", () => {
  const location = { storey: { id: "L1" } };
  for (const geometry of [null, { type: "point", coords: [] }, { type: "path", coords: [] },
    { type: "polygon", coords: [] }]) {
    assert.deepEqual(geometryPoints(geometry), []);
    assert.equal(hasPlanGeometry({ geometry }, location), false);
    assert.equal(hasPlanGeometry({ geometry }, { ...location, element: { position: [1, 2] } }), true);
  }
  const geometry = { type: "path", coords: [[1, 2], [3, 4]] };
  assert.equal(hasPlanGeometry({ geometry }, location), true);
  assert.equal(hasPlanGeometry({ geometry }, {}), false);
});

test("labels fit inside the polygon even near a concave notch or a narrow strip", () => {
  const room = [[0, 0], [8, 0], [8, 6], [5, 6], [5, 2], [4, 2], [4, 6], [0, 6]];
  assert.equal(polygonContainsBox(room, [1, 1, 3, 4]), true);
  assert.equal(polygonContainsBox(room, [3, 1, 6, 3]), false);
  assert.equal(polygonContainsBox(room, [4.1, 3, 4.9, 5]), false);
  const balcony = [[0, 0], [8, 0], [8, 1], [0, 1]];
  assert.equal(polygonContainsBox(balcony, [2, 0.1, 5, 0.9]), true);
  assert.equal(polygonContainsBox(balcony, [2, -0.1, 5, 1.1]), false);
});
