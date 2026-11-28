const PlanView = (() => {
  "use strict";

  const {
    severity, metres, number, boundsOf, centeredCamera, fitBounds, modelToScreen,
    screenToModel, zoomAt, panToBounds, geometryPoints, formatDistanceReading, rasterRowToCanvas, fieldScale,
    distanceColor, polygonAnchor,
  } = globalThis.Egress;
  const svgNS = "http://www.w3.org/2000/svg";
  const pointsText = (points) => points.map((point) => point.join(",")).join(" ");
  const spaceName = (space) => space.long_name || space.name || space.id;
  const ramp = Array.from({ length: 256 }, (_, step) => distanceColor(step, 255));

  function svg(tag, attributes = {}, parent = null) {
    const node = document.createElementNS(svgNS, tag);
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
    parent?.append(node);
    return node;
  }

  function makeTarget(node, label, id) {
    const title = svg("title", {}, node);
    title.textContent = label;
    if (id) {
      node.dataset.finding = id;
      node.setAttribute("role", "button");
      node.setAttribute("tabindex", "0");
      node.setAttribute("aria-label", label);
    }
  }

  function makeRaster(field, max) {
    const raster = document.createElement("canvas");
    raster.width = field.cols;
    raster.height = field.rows;
    const ctx = raster.getContext("2d");
    const image = ctx.createImageData(field.cols, field.rows);
    for (let row = 0; row < field.rows; row += 1) {
      const rasterRow = rasterRowToCanvas(row, field.rows);
      for (let col = 0; col < field.cols; col += 1) {
        const value = field.values[row]?.[col];
        if (value == null) continue;
        const color = ramp[Math.round(Math.min(1, Math.max(0, value / max)) * 255)];
        const offset = (rasterRow * field.cols + col) * 4;
        image.data.set(color, offset);
        image.data[offset + 3] = 255;
      }
    }
    ctx.putImageData(image, 0, 0);
    return raster;
  }

  function overlaps(a, b) {
    return a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
  }

  return class PlanView {
    constructor(onSelect) {
      const get = (id) => document.getElementById(id);
      this.view = get("plan-view");
      this.canvas = get("heatmap");
      this.ctx = this.canvas.getContext("2d");
      this.overlay = get("overlay");
      this.rooms = get("rooms");
      this.walls = get("walls");
      this.routes = get("routes");
      this.selection = get("plan-selection");
      this.labels = get("room-labels");
      this.doors = get("doors");
      this.hatch = get("unchecked-hatch");
      this.cursor = get("cursor-reading");
      this.hover = get("hover-info");
      this.empty = get("plan-empty");
      this.scale = get("distance-scale");
      this.ramp = get("scale-ramp");
      this.scaleMax = get("scale-max");
      this.legendNote = get("legend-note");
      this.heatToggle = get("show-heatmap");
      this.showHeatmap = this.heatToggle.checked;
      this.pathToggle = get("show-paths");
      this.labelToggle = get("show-labels");
      this.fitButton = get("fit-plan");

      this.ramp.style.backgroundImage = `linear-gradient(90deg, ${ramp
        .filter((_, i) => i % 17 === 0).map((color) => `rgb(${color.join(" ")})`).join(", ")})`;
      this.fitButton.addEventListener("click", () => this.fit());
      this.heatToggle.addEventListener("change", () => {
        this.showHeatmap = this.heatToggle.checked;
        this.queueDraw();
      });
      this.pathToggle.addEventListener("change", () => {
        this.updateSelection();
        this.queueDraw();
      });
      this.labelToggle.addEventListener("change", () => this.queueDraw());
      this.view.addEventListener("wheel", (event) => this.wheel(event), { passive: false });
      this.view.addEventListener("pointerdown", (event) => this.startDrag(event));
      this.view.addEventListener("pointermove", (event) => this.pointerMove(event));
      for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
        this.view.addEventListener(type, (event) => this.endDrag(event));
      }
      this.view.addEventListener("pointerleave", () => this.showCursor(null));
      this.overlay.addEventListener("click", (event) => {
        const id = event.target.closest("[data-finding]")?.dataset.finding;
        if (id && !this.suppressClick) onSelect(id);
      });
      this.overlay.addEventListener("keydown", (event) => {
        const id = event.target.dataset.finding;
        if (!id || (event.key !== "Enter" && event.key !== " ")) return;
        event.preventDefault();
        onSelect(id);
      });
      this.overlay.addEventListener("focusin", (event) => {
        this.showCursor(null, event.target.dataset.info);
      });
      this.overlay.addEventListener("focusout", () => this.showCursor(null));
      new ResizeObserver(() => this.resize()).observe(this.view);
    }

    setStorey(storey, findings, byElement, limits) {
      this.storey = storey;
      this.field = storey?.distance_field;
      this.finding = null;
      this.selectedElement = null;
      this.doorNodes = [];
      this.labelNodes = [];
      this.camera = null;
      this.showCursor(null);
      for (const layer of [this.rooms, this.walls, this.routes, this.selection, this.labels, this.doors]) {
        layer.replaceChildren();
      }

      this.empty.hidden = Boolean(storey?.spaces.length || storey?.walls.length || storey?.doors.length);
      this.empty.textContent = storey ? "No room, wall or door geometry on this storey." : "No storeys in this report.";
      this.fitButton.disabled = !storey;
      this.heatToggle.disabled = !this.field;
      this.heatToggle.checked = Boolean(this.field && this.showHeatmap);

      const max = fieldScale(this.field, limits);
      this.raster = this.field ? makeRaster(this.field, max) : null;
      this.updateLegend(limits, max);
      if (storey) {
        for (const room of storey.spaces) this.addRoom(room, byElement.get(room.id)?.[0]);
        for (const wall of storey.walls) {
          svg("polygon", { points: pointsText(wall.polygon), class: "wall" }, this.walls);
        }
        for (const finding of findings) this.addRoute(finding);
        for (const door of storey.doors) this.addDoor(door, byElement.get(door.id)?.[0]);
        this.labelNodes.sort((a, b) => a.order - b.order || b.area - a.area);
      }
      this.fit();
    }

    updateLegend(limits, max) {
      this.scale.hidden = !this.field;
      const notes = [];
      if (!this.field) notes.push("No distance field on this storey.");
      if (limits.length) {
        const values = limits.map((limit) => `${number.format(limit)} m`);
        notes.push(`Travel ${limits.length === 1 ? "limit" : "limits"} · ${values.join(", ")}`);
      } else if (this.storey) notes.push("No travel limit reported for this storey.");
      this.legendNote.textContent = notes.join(" ");
      this.legendNote.hidden = !notes.length;
      this.scaleMax.textContent = `${number.format(max)} m`;
      this.ramp.replaceChildren(...limits.map((limit) => {
        const marker = document.createElement("span");
        marker.className = "limit-marker";
        marker.style.left = `${limit / max * 100}%`;
        marker.title = `${number.format(limit)} m limit`;
        return marker;
      }));
    }

    addRoom(room, finding) {
      const unchecked = room.checked === false;
      const status = unchecked ? "unchecked" : room.status;
      const name = spaceName(room);
      const distance = room.max_travel_m == null ? "Distance unavailable" : `${metres.format(room.max_travel_m)} m max`;
      const note = unchecked ? room.note || "Not checked" : distance;
      const polygon = svg("polygon", {
        points: pointsText(room.polygon), class: `room status-${status}`,
      }, this.rooms);
      polygon.dataset.info = `${name} · ${note}`;
      if (unchecked) polygon.dataset.unchecked = "true";
      makeTarget(polygon, `${polygon.dataset.info}${finding && !unchecked ? ` · ${severity[finding.severity].label}` : ""}`,
        unchecked ? null : finding?.id);

      const bounds = boundsOf(room.polygon);
      const label = svg("text", { class: "room-label" }, this.labels);
      const labelName = svg("tspan", { x: 0, y: -3 }, label);
      const labelValue = svg("tspan", { x: 0, y: 10, class: `label-value status-${status}` }, label);
      const value = unchecked ? "Not checked" : room.max_travel_m == null ? "—" : `${metres.format(room.max_travel_m)} m`;
      labelValue.textContent = value;
      this.labelNodes.push({
        label, labelName, labelValue, name, value, anchor: polygonAnchor(room.polygon, bounds),
        width: bounds[2] - bounds[0], height: bounds[3] - bounds[1],
        order: severity[status]?.order ?? 4, area: room.area_m2 ?? 0,
      });
    }

    addDoor(door, finding) {
      const status = !door.is_exit && !finding && door.status === "pass" ? "neutral" : door.status;
      const group = svg("g", { class: `door status-${status}${door.is_exit ? " is-exit" : ""}` }, this.doors);
      const info = [door.name || door.id, door.is_exit ? "Exit door" : "Door"];
      if (door.width_mm != null) info.push(`${number.format(door.width_mm)} mm`);
      if (door.exit_reason) info.push(door.exit_reason);
      group.dataset.info = info.join(" · ");
      makeTarget(group, `${group.dataset.info}${finding ? ` · ${severity[finding.severity].label}` : ""}`, finding?.id);
      const line = door.line ? svg("polyline", { class: "door-line" }, group) : null;
      svg("circle", { r: 10, class: "door-hit" }, group);
      if (door.is_exit) {
        svg("path", { d: "M 0 -7 L 7 0 L 0 7 L -7 0 Z", class: "exit-marker" }, group);
        svg("circle", { r: 1.8, class: "exit-centre" }, group);
      } else {
        svg("circle", { r: 3.4, class: "door-marker" }, group);
      }
      this.doorNodes.push({ door, group, line });
    }

    addRoute(finding) {
      if (finding.severity === "pass" || finding.geometry?.type !== "path") return;
      const points = geometryPoints(finding.geometry);
      if (points.length < 2) return;
      const group = svg("g", { class: `route status-${finding.severity}` }, this.routes);
      const coords = pointsText(points);
      group.dataset.info = `Route · ${finding.element.name || finding.element.global_id}`;
      makeTarget(group, group.dataset.info, finding.id);
      svg("polyline", { points: coords, class: "route-hit" }, group);
      svg("polyline", { points: coords, class: "route-line" }, group);
    }

    select(finding, element, focus = false) {
      this.finding = finding;
      this.selectedElement = element;
      this.updateSelection();
      if (!focus) return;

      const points = this.elementPoints();
      const bounds = boundsOf(points.length ? points : geometryPoints(finding?.geometry));
      if (!bounds || !this.camera) return;
      this.camera = panToBounds(this.camera, bounds, this.width, this.height);
    }

    elementPoints() {
      const element = this.selectedElement;
      if (element?.polygon) return element.polygon;
      if (element?.position) return [element.position, ...(element.line ?? [])];
      if (element?.bounds) {
        const [minX, minY, maxX, maxY] = element.bounds;
        return [[minX, minY], [maxX, minY], [maxX, maxY], [minX, maxY]];
      }
      return [];
    }

    updateSelection() {
      this.selection.replaceChildren();
      this.selectionDots = [];
      for (const route of this.routes.children) {
        route.classList.toggle("dimmed", Boolean(this.finding && route.dataset.finding !== this.finding.id));
      }
      if (!this.finding) return this.queueDraw();

      const { geometry, severity: status } = this.finding;
      const points = geometryPoints(geometry);
      const element = this.selectedElement;
      if (geometry?.type === "polygon" && points.length >= 3) this.outline(points);
      else if (element?.polygon || element?.bounds) this.outline(this.elementPoints());

      if (geometry?.type === "path" && points.length >= 2 && this.pathToggle.checked) {
        const attrs = { points: pointsText(points) };
        svg("polyline", { ...attrs, class: "selected-route-halo" }, this.selection);
        svg("polyline", { ...attrs, class: `selected-route status-${status}` }, this.selection);
        this.selectionDot(points[0], 5, `route-start status-${status}`);
        this.selectionDot(points.at(-1), 8, `route-end status-${status}`);
      }
      const point = geometry?.type === "point" ? points[0] ?? element?.position : element?.position;
      if (point) this.selectionDot(point, 12, "selected-marker");
      if (!element && geometry?.type === "path" && points.length && !this.pathToggle.checked) {
        this.selectionDot(points[0], 8, "selected-marker");
      }
      this.queueDraw();
    }

    outline(points) {
      const attrs = { points: pointsText(points) };
      svg("polygon", { ...attrs, class: "selected-outline-halo" }, this.selection);
      svg("polygon", { ...attrs, class: "selected-outline" }, this.selection);
    }

    selectionDot([x, y], radius, className) {
      const dot = svg("circle", { cx: x, cy: y, class: className }, this.selection);
      this.selectionDots.push({ dot, radius });
    }

    fit() {
      this.width = this.view.clientWidth;
      this.height = this.view.clientHeight;
      if (this.storey && this.width && this.height) {
        this.home = fitBounds(this.storey.bounds, this.width, this.height);
        this.camera = this.home;
      }
      this.queueDraw();
    }

    resize() {
      const { clientWidth: width, clientHeight: height } = this.view;
      if (!width || !height) return;
      if (!this.camera || this.camera === this.home) return this.fit();
      const centre = screenToModel(this.camera, [this.width / 2, this.height / 2]);
      this.width = width;
      this.height = height;
      this.home = fitBounds(this.storey.bounds, width, height);
      this.camera = centeredCamera(centre, width, height, this.camera.scale);
      this.queueDraw();
    }

    queueDraw() {
      if (this.drawPending) return;
      this.drawPending = true;
      requestAnimationFrame(() => {
        this.drawPending = false;
        this.draw();
      });
    }

    draw() {
      const { canvas, ctx, width, height, camera, field } = this;
      if (!width || !height) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const pixelWidth = Math.round(width * dpr);
      const pixelHeight = Math.round(height * dpr);
      if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
        canvas.width = pixelWidth;
        canvas.height = pixelHeight;
      }
      ctx.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0);
      ctx.clearRect(0, 0, width, height);
      if (!camera) return;
      if (field && this.heatToggle.checked) {
        const size = field.cell_size;
        const [x, y] = modelToScreen(camera, [field.origin[0], field.origin[1] + field.rows * size]);
        ctx.imageSmoothingEnabled = false;
        ctx.drawImage(this.raster, x, y, field.cols * size * camera.scale, field.rows * size * camera.scale);
      }

      this.overlay.setAttribute("viewBox", `0 0 ${width} ${height}`);
      const transform = `translate(${camera.x} ${camera.y}) scale(${camera.scale} ${-camera.scale})`;
      for (const layer of [this.rooms, this.walls, this.routes, this.selection]) {
        layer.setAttribute("transform", transform);
      }
      this.hatch.setAttribute("patternTransform", `rotate(45) scale(${1 / camera.scale})`);
      this.routes.style.display = this.pathToggle.checked ? "" : "none";
      this.labels.style.display = this.labelToggle.checked ? "" : "none";
      for (const { dot, radius } of this.selectionDots ?? []) dot.setAttribute("r", radius / camera.scale);
      this.drawDoors();
      if (this.labelToggle.checked) this.drawLabels();
    }

    drawDoors() {
      for (const { door, group, line } of this.doorNodes) {
        const [x, y] = modelToScreen(this.camera, door.position);
        group.setAttribute("transform", `translate(${x} ${y})`);
        if (line) {
          line.setAttribute("points", pointsText(door.line.map((point) => {
            const [px, py] = modelToScreen(this.camera, point);
            return [px - x, py - y];
          })));
        }
      }
    }

    drawLabels() {
      const occupied = [];
      for (const entry of this.labelNodes) {
        const { label, labelName, labelValue, anchor, name, value, width, height } = entry;
        const [x, y] = modelToScreen(this.camera, anchor);
        const roomWidth = width * this.camera.scale;
        const roomHeight = height * this.camera.scale;
        const maxChars = Math.floor((roomWidth - 8) / 6);
        const twoLines = roomHeight >= 29 && maxChars >= 6;
        const title = name.length > maxChars ? `${name.slice(0, maxChars - 1)}…` : name;
        const halfWidth = Math.max(twoLines ? title.length : 0, value.length) * 3 + 4;
        const halfHeight = twoLines ? 14 : 8;
        const box = { left: x - halfWidth, right: x + halfWidth, top: y - halfHeight, bottom: y + halfHeight };
        const visible = roomWidth >= value.length * 6 + 6 && roomHeight >= 16 &&
          box.left >= 0 && box.right <= this.width && box.top >= 0 && box.bottom <= this.height &&
          !occupied.some((other) => overlaps(box, other));
        label.style.display = visible ? "" : "none";
        if (!visible) continue;
        occupied.push(box);
        label.setAttribute("transform", `translate(${x} ${y})`);
        labelName.textContent = twoLines ? title : "";
        labelValue.setAttribute("y", twoLines ? 10 : 4);
      }
    }

    localPoint(event) {
      const rect = this.view.getBoundingClientRect();
      return [event.clientX - rect.left, event.clientY - rect.top];
    }

    wheel(event) {
      if (!this.camera) return;
      event.preventDefault();
      const point = this.localPoint(event);
      const delta = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? this.height : 1);
      const factor = Math.exp(Math.max(-1, Math.min(1, -delta * 0.0015)));
      const scale = Math.min(this.home.scale * 20, Math.max(this.home.scale * 0.35, this.camera.scale * factor));
      this.camera = zoomAt(this.camera, point, scale);
      const target = event.target.closest("[data-info]");
      this.showCursor(point, target?.dataset.info, target?.dataset.unchecked === "true");
      this.queueDraw();
    }

    startDrag(event) {
      this.suppressClick = false;
      if (!this.camera || !event.isPrimary || event.button !== 0) return;
      this.drag = { id: event.pointerId, point: this.localPoint(event), camera: this.camera, moved: false };
    }

    pointerMove(event) {
      if (!this.camera || !event.isPrimary) return;
      const point = this.localPoint(event);
      const drag = this.drag;
      if (drag && drag.id === event.pointerId) {
        const dx = point[0] - drag.point[0];
        const dy = point[1] - drag.point[1];
        if (!drag.moved && Math.hypot(dx, dy) > 4) {
          drag.moved = true;
          this.view.setPointerCapture(event.pointerId);
          this.view.classList.add("dragging");
        }
        if (drag.moved) {
          this.camera = { scale: drag.camera.scale, x: drag.camera.x + dx, y: drag.camera.y + dy };
          this.queueDraw();
        }
      }
      const target = drag?.moved ? null : event.target.closest("[data-info]");
      this.showCursor(point, target?.dataset.info, target?.dataset.unchecked === "true");
    }

    endDrag(event) {
      if (!this.drag || this.drag.id !== event.pointerId) return;
      this.suppressClick = this.drag.moved;
      this.drag = null;
      this.view.classList.remove("dragging");
    }

    showCursor(point, info = "", unchecked = false) {
      const location = point && this.camera && !unchecked ? screenToModel(this.camera, point) : null;
      this.cursor.textContent = `Walking distance · ${formatDistanceReading(this.field, location)}`;
      this.hover.textContent = info;
    }
  };
})();
