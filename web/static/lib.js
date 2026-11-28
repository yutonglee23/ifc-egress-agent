(() => {
  "use strict";

  const severity = {
    fail: { label: "Fail", symbol: "×", order: 0 },
    warning: { label: "Warning", symbol: "!", order: 1 },
    data_issue: { label: "Data issue", symbol: "?", order: 2 },
    pass: { label: "Pass", symbol: "✓", order: 3 },
  };
  const number = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });
  const metres = new Intl.NumberFormat("en", {
    minimumFractionDigits: 1, maximumFractionDigits: 1,
  });

  function formatMeasure(measure) {
    if (measure?.value == null) return "Unavailable";
    const sign = { ">=": "≥ ", "<=": "≤ " }[measure.comparator] || "";
    const formatter = measure.unit === "m" && !measure.comparator ? metres : number;
    return `${sign}${formatter.format(measure.value)} ${measure.unit}`.trim();
  }

  function bySeverity(a, b) {
    return severity[a.severity].order - severity[b.severity].order;
  }

  function indexResults(results) {
    const storeys = new Map(results.storeys.map((storey) => [storey.id, storey]));
    const elements = new Map();
    for (const storey of results.storeys) {
      elements.set(storey.id, { storey, element: storey });
      for (const element of [...storey.spaces, ...storey.doors, ...storey.walls]) {
        elements.set(element.id, { storey, element });
      }
    }
    const findings = new Map();
    const byElement = new Map();
    const byStorey = new Map();
    for (const finding of [...results.findings].sort(bySeverity)) {
      findings.set(finding.id, finding);
      const id = finding.element.global_id;
      if (!byElement.has(id)) byElement.set(id, []);
      byElement.get(id).push(finding);
      const storey = storeys.get(finding.element.storey_id) ?? elements.get(id)?.storey;
      if (!storey) continue;
      if (!byStorey.has(storey.id)) byStorey.set(storey.id, []);
      byStorey.get(storey.id).push(finding);
    }
    return { storeys, elements, findings, byElement, byStorey };
  }

  function locateFinding(index, finding) {
    const match = index.elements.get(finding.element.global_id);
    const storey = index.storeys.get(finding.element.storey_id) ?? match?.storey;
    return { storey, element: match?.storey === storey ? match?.element : undefined };
  }

  function travelLimits(findings) {
    const limits = new Set(findings
      .filter((f) => f.rule_id === "travel_distance" && f.required?.unit === "m")
      .map((f) => f.required.value));
    return [...limits].sort((a, b) => a - b);
  }

  function connectedExitCount(storey, findings) {
    if (storey.exits_connected != null) return storey.exits_connected;
    const disconnected = new Set(findings
      .filter((f) => f.rule_id === "travel_distance" && f.severity === "data_issue")
      .map((f) => f.element.global_id));
    return storey.doors.filter((door) => door.is_exit && !disconnected.has(door.id)).length;
  }

  function boundsOf(points) {
    if (!points.length) return null;
    const [x, y] = points[0];
    const bounds = [x, y, x, y];
    for (const [px, py] of points) {
      bounds[0] = Math.min(bounds[0], px);
      bounds[1] = Math.min(bounds[1], py);
      bounds[2] = Math.max(bounds[2], px);
      bounds[3] = Math.max(bounds[3], py);
    }
    return bounds;
  }

  function centeredCamera([x, y], width, height, scale) {
    return { scale, x: width / 2 - x * scale, y: height / 2 + y * scale };
  }

  function fitBounds([minX, minY, maxX, maxY], width, height, padding = 32) {
    const availableWidth = Math.max(1, width - 2 * padding);
    const availableHeight = Math.max(1, height - 2 * padding);
    const scale = Math.min(
      availableWidth / Math.max(0.001, maxX - minX),
      availableHeight / Math.max(0.001, maxY - minY),
    );
    return centeredCamera([(minX + maxX) / 2, (minY + maxY) / 2], width, height, scale);
  }

  function modelToScreen({ scale, x, y }, [mx, my]) {
    return [x + mx * scale, y - my * scale];
  }

  function screenToModel({ scale, x, y }, [sx, sy]) {
    return [(sx - x) / scale, (y - sy) / scale];
  }

  function zoomAt(camera, [sx, sy], scale) {
    const [mx, my] = screenToModel(camera, [sx, sy]);
    return { scale, x: sx - mx * scale, y: sy + my * scale };
  }

  function panToBounds(camera, [minX, minY, maxX, maxY], width, height, padding = 0) {
    const [left, top] = modelToScreen(camera, [minX, maxY]);
    const [right, bottom] = modelToScreen(camera, [maxX, minY]);
    // If the target is larger than the viewport, leave it alone while it spans that axis.
    const shift = (a, b) => Math.max(Math.min(a, b), Math.min(0, Math.max(a, b)));
    const dx = shift(padding - left, width - right - padding);
    const dy = shift(padding - top, height - bottom - padding);
    return dx || dy ? { scale: camera.scale, x: camera.x + dx, y: camera.y + dy } : camera;
  }

  function geometryPoints(geometry) {
    if (!geometry) return [];
    const minimum = { point: 1, path: 2, polygon: 3 }[geometry.type];
    const points = geometry.type === "point" ? [geometry.coords] : geometry.coords;
    if (!minimum || !Array.isArray(points) || points.length < minimum) return [];
    return points.every((point) => Array.isArray(point) && point.length === 2 &&
      point.every(Number.isFinite)) ? points : [];
  }

  function hasPlanGeometry(finding, { storey, element }) {
    return Boolean(storey && (element || geometryPoints(finding.geometry).length));
  }

  function spacePolygons(space) {
    if (space.parts?.length) return space.parts;
    return space.polygon ? [space.polygon] : [];
  }

  function distanceAt(field, [x, y]) {
    if (!field) return null;
    const col = Math.floor((x - field.origin[0]) / field.cell_size);
    const row = Math.floor((y - field.origin[1]) / field.cell_size);
    if (row < 0 || row >= field.rows || col < 0 || col >= field.cols) return null;
    return field.values[row]?.[col] ?? null;
  }

  function formatDistanceReading(field, point) {
    const value = point ? distanceAt(field, point) : null;
    if (value == null) return "—";
    const approximate = field.cell_size > 0.25 ? "≈ " : "";
    return `${approximate}${metres.format(value)} m`;
  }

  function rasterRowToCanvas(row, rows) {
    // Grid row zero is at the bottom of the plan.
    return rows - 1 - row;
  }

  function fieldScale(field, limits) {
    let max = Math.max(1, ...limits, field?.max_value ?? 0);
    for (const row of field?.values ?? []) {
      for (const value of row) max = Math.max(max, value ?? 0);
    }
    const step = 10 ** (Math.floor(Math.log10(max)) - 1);
    return Math.ceil(max / step) * step;
  }

  const viridis = [
    [68, 1, 84], [71, 44, 122], [59, 82, 139], [44, 113, 142],
    [33, 145, 140], [40, 174, 128], [94, 201, 98], [173, 220, 48], [253, 231, 37],
  ];

  function distanceColor(value, max) {
    const position = Math.min(1, Math.max(0, value / max)) * (viridis.length - 1);
    const index = Math.min(Math.floor(position), viridis.length - 2);
    const mix = position - index;
    return viridis[index].map((channel, i) =>
      Math.round(channel + (viridis[index + 1][i] - channel) * mix));
  }

  function horizontalCrossings(polygon, y) {
    const crossings = [];
    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      const [ax, ay] = polygon[j];
      const [bx, by] = polygon[i];
      if ((ay > y) !== (by > y)) crossings.push(ax + (bx - ax) * (y - ay) / (by - ay));
    }
    return crossings.sort((a, b) => a - b);
  }

  function polygonAnchor(polygon, bounds = boundsOf(polygon)) {
    const [minX, minY, maxX, maxY] = bounds;
    let best = [(minX + maxX) / 2, (minY + maxY) / 2];
    let score = -1;
    // Find an interior label position even for concave rooms.
    for (const fraction of [0.5, 0.3, 0.7, 0.15, 0.85]) {
      const y = minY + fraction * (maxY - minY);
      const crossings = horizontalCrossings(polygon, y);
      for (let i = 0; i + 1 < crossings.length; i += 2) {
        const width = crossings[i + 1] - crossings[i];
        const weightedWidth = width * (1 - Math.abs(fraction - 0.5));
        if (weightedWidth <= score) continue;
        score = weightedWidth;
        best = [crossings[i] + width / 2, y];
      }
    }
    return best;
  }

  function polygonContainsBox(polygon, [left, bottom, right, top]) {
    // Reject any edge that enters the label box, including concave notches between its corners.
    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      const [ax, ay] = polygon[j];
      const [bx, by] = polygon[i];
      const low = Math.max(bottom, Math.min(ay, by));
      const high = Math.min(top, Math.max(ay, by));
      if (low > high) continue;
      const x1 = ay === by ? ax : ax + (bx - ax) * (low - ay) / (by - ay);
      const x2 = ay === by ? bx : ax + (bx - ax) * (high - ay) / (by - ay);
      if (Math.max(x1, x2) >= left && Math.min(x1, x2) <= right) return false;
    }
    const x = (left + right) / 2;
    return horizontalCrossings(polygon, (bottom + top) / 2).filter((crossing) => crossing < x).length % 2 === 1;
  }

  const api = {
    severity, number, metres, formatMeasure, indexResults, locateFinding, travelLimits, connectedExitCount,
    boundsOf, centeredCamera, fitBounds, modelToScreen, screenToModel, zoomAt, panToBounds,
    geometryPoints, hasPlanGeometry, spacePolygons, distanceAt, formatDistanceReading,
    rasterRowToCanvas, fieldScale, distanceColor, polygonAnchor, polygonContainsBox,
  };
  if (typeof module === "object") module.exports = api;
  else globalThis.Egress = api;
})();
