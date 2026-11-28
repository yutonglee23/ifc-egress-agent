(() => {
  "use strict";

  const {
    severity, number, formatMeasure, indexResults, locateFinding, hasPlanGeometry, travelLimits, connectedExitCount,
  } = globalThis.Egress;
  const get = (id) => document.getElementById(id);
  const ui = {
    inputs: get("inputs"),
    drop: get("drop-zone"),
    chooseFile: get("choose-file"),
    ifcFile: get("ifc-file"),
    uploadName: get("upload-name"),
    sampleForm: get("sample-form"),
    sample: get("sample"),
    sampleDescription: get("sample-description"),
    checkSample: get("check-sample"),
    demoNotice: get("demo-notice"),
    demoHelp: get("demo-help"),
    demoFile: get("demo-file"),
    chooseDemo: get("choose-demo"),
    progress: get("progress"),
    progressText: get("progress-text"),
    error: get("error"),
    errorMessage: get("error-message"),
    summary: get("summary"),
    workspace: get("workspace"),
    tabs: get("storey-tabs"),
    floorPlan: get("floor-plan"),
    ruleFilter: get("rule-filter"),
    severityFilter: get("severity-filter"),
    findingsCount: get("findings-count"),
    list: get("findings-list"),
    findingsEmpty: get("findings-empty"),
    detail: get("finding-detail"),
  };
  const state = { samples: [], api: false, busy: false, index: null, storey: null, selected: null };
  const plan = new PlanView(selectFinding);

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function storeyName(storey) {
    return storey.name || `Storey ${storey.id}`;
  }

  function findingName(finding) {
    const { element: match } = locateFinding(state.index, finding);
    return finding.element.name || match?.name || finding.element.global_id;
  }

  function ruleTitle(id) {
    return state.rules.get(id)?.title ?? id;
  }

  function badge(status) {
    const { label, symbol } = severity[status];
    const node = element("span", `badge status-${status}`);
    const mark = element("span", "status-symbol", symbol);
    mark.setAttribute("aria-hidden", "true");
    node.append(mark, label);
    return node;
  }

  function setError(message = "") {
    ui.error.hidden = !message;
    ui.errorMessage.textContent = message;
  }

  function setBusy(message = "") {
    state.busy = Boolean(message);
    ui.progressText.textContent = message;
    ui.progress.hidden = !state.busy;
    ui.chooseFile.disabled = !state.api || state.busy;
    ui.sample.disabled = !state.samples.length || state.busy;
    ui.checkSample.disabled = !ui.sample.value || ui.sample.disabled;
    ui.chooseDemo.disabled = state.busy;
  }

  async function requestJson(url, options) {
    const response = await fetch(url, options);
    const payload = await response.json().catch(() => null);
    if (!response.ok) {
      throw new Error(typeof payload?.error === "string" ? payload.error :
        `The server returned HTTP ${response.status}. Try again.`);
    }
    if (!payload) throw new Error("The server did not return JSON results.");
    return payload;
  }

  async function check(url, message, { body, uploadName } = {}) {
    if (state.busy) return;
    setError();
    setBusy(message);
    try {
      showResults(await requestJson(url, { method: "POST", body }));
      if (uploadName) {
        ui.sample.value = "";
        sampleDescription();
      }
      ui.uploadName.textContent = uploadName ?? "";
      ui.uploadName.hidden = !uploadName;
    } catch (error) {
      setError(error instanceof TypeError ? "Could not reach the checker. Check that the back end is running." : error.message);
    } finally {
      setBusy();
    }
  }

  function checkFile(file) {
    if (!file || !state.api || state.busy) return;
    if (!/\.ifc$/i.test(file.name)) {
      setError("Choose an .ifc file.");
      return;
    }
    const form = new FormData();
    form.append("file", file);
    check("./api/check", `Checking ${file.name}…`, { body: form, uploadName: file.name });
  }

  function checkSample() {
    const sample = state.samples.find(({ id }) => id === ui.sample.value);
    if (sample) check(`./api/check/sample/${encodeURIComponent(sample.id)}`, `Checking ${sample.name}…`);
  }

  function sampleDescription() {
    ui.sampleDescription.textContent = state.samples.find(({ id }) => id === ui.sample.value)?.description ?? "";
    ui.sampleDescription.hidden = !ui.sampleDescription.textContent;
    ui.checkSample.disabled = !ui.sample.value || state.busy;
  }

  async function loadDemo() {
    ui.inputs.hidden = true;
    ui.demoNotice.hidden = false;
    setBusy("Loading bundled results…");
    try {
      showResults(await requestJson("./sample_results.json"));
    } catch {
      ui.demoHelp.textContent = location.protocol === "file:"
        ? "Choose sample_results.json from the same folder to open the report."
        : "The bundled report could not be loaded. Open a local results file to continue.";
      ui.chooseDemo.hidden = false;
    } finally {
      setBusy();
    }
  }

  async function init() {
    setBusy("Connecting to the checker…");
    try {
      const samples = await requestJson("./api/samples");
      if (!Array.isArray(samples)) throw new Error("Unexpected sample list.");
      state.samples = samples;
      state.api = true;
    } catch {
      await loadDemo();
      return;
    }
    ui.sample.replaceChildren(new Option(state.samples.length ? "Choose a sample" : "No samples available", ""),
      ...state.samples.map(({ name, id }) => new Option(name, id)));
    ui.sample.value = state.samples[0]?.id ?? "";
    sampleDescription();
    setBusy();
    checkSample();
  }

  function showResults(results) {
    if (results.schema_version !== "1.0" || !results.model || !results.ruleset ||
        !results.summary || !Array.isArray(results.storeys) || !Array.isArray(results.findings)) {
      throw new Error("This file does not contain an egress checker results report.");
    }
    state.index = indexResults(results);
    state.rules = new Map(results.ruleset.rules.map((rule) => [rule.id, rule]));
    state.storey = null;
    state.selected = null;
    renderSummary(results);
    ui.workspace.hidden = false;
    const ruleIds = new Set([...state.rules.keys(), ...results.findings.map(({ rule_id }) => rule_id)]);
    ui.ruleFilter.replaceChildren(new Option("All rules", ""),
      ...[...ruleIds].map((id) => new Option(ruleTitle(id), id)));
    ui.severityFilter.value = "issues";
    const failure = [...state.index.findings.values()].find((finding) => finding.severity === "fail" &&
      locateFinding(state.index, finding).storey);
    const initialStorey = failure ? locateFinding(state.index, failure).storey : results.storeys[0];
    renderTabs();
    showStorey(initialStorey);
    renderFindings();
    renderDetail();
  }

  function renderSummary({ model, storeys, ruleset, summary }) {
    get("model-name").textContent = model.file_name;
    get("model-meta").textContent = [model.ifc_schema,
      `${number.format(storeys.length)} ${storeys.length === 1 ? "storey" : "storeys"}`].join(" · ");
    get("ruleset").textContent = ruleset.name;
    get("severity-counts").replaceChildren(...Object.keys(severity).map((status) => {
      const count = element("div", "severity-count");
      count.append(element("strong", "", number.format(summary.by_severity[status])), badge(status));
      return count;
    }));
    get("unverified").hidden = ruleset.verified;
    ui.summary.hidden = false;
  }

  function renderTabs() {
    ui.tabs.hidden = state.index.storeys.size < 2;
    ui.tabs.replaceChildren(...[...state.index.storeys.values()].map((storey, index) => {
      const button = element("button", "storey-tab", storeyName(storey));
      button.type = "button";
      button.id = `storey-tab-${index}`;
      button.dataset.storey = storey.id;
      button.setAttribute("role", "tab");
      button.setAttribute("aria-controls", ui.floorPlan.id);
      return button;
    }));
  }

  function showStorey(storey) {
    state.storey = storey;
    let activeTab;
    for (const tab of ui.tabs.children) {
      const active = tab.dataset.storey === storey?.id;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      if (active) activeTab = tab;
    }
    if (!ui.tabs.hidden && activeTab) ui.floorPlan.setAttribute("aria-labelledby", activeTab.id);
    else ui.floorPlan.removeAttribute("aria-labelledby");
    const findings = state.index.byStorey.get(storey?.id) ?? [];
    const exits = storey && connectedExitCount(storey, findings);
    get("storey-meta").textContent = storey
      ? `${storeyName(storey)} · ${exits} ${exits === 1 ? "exit" : "exits"}`
      : "No storeys reported";
    plan.setStorey(storey, findings, state.index.byElement, travelLimits(findings));
  }

  function openTab(tab) {
    const storey = state.index.storeys.get(tab.dataset.storey);
    if (storey === state.storey) return;
    state.selected = null;
    showStorey(storey);
    renderFindings();
    renderDetail();
  }

  function matchesFilters(finding) {
    const selectedRule = ui.ruleFilter.value;
    const status = ui.severityFilter.value;
    if (selectedRule && finding.rule_id !== selectedRule) return false;
    if (status === "all") return true;
    if (status === "issues") return finding.severity !== "pass";
    return finding.severity === status;
  }

  function renderFindings(reveal = false) {
    const focusedId = document.activeElement?.dataset.finding;
    const keepFocus = ui.list.contains(document.activeElement);
    let focusedRow;
    let selectedRow;
    let shown = 0;
    ui.list.replaceChildren();
    for (const finding of state.index.findings.values()) {
      const matches = matchesFilters(finding);
      const selected = finding === state.selected;
      if (!matches && !selected) continue;
      if (matches) shown += 1;

      const { storey } = locateFinding(state.index, finding);
      const item = element("li");
      const button = element("button", "finding-row");
      button.type = "button";
      button.dataset.finding = finding.id;
      button.setAttribute("aria-pressed", String(selected));
      const top = element("span", "finding-top");
      top.append(element("strong", "finding-name", findingName(finding)), badge(finding.severity));
      button.append(top, element("span", "finding-rule", [ruleTitle(finding.rule_id), storey && storeyName(storey)]
        .filter(Boolean).join(" · ")));
      const measures = element("span", "finding-measures");
      measures.append(element("span", "", `Measured ${formatMeasure(finding.measured)}`),
        element("span", "", `Required ${formatMeasure(finding.required)}`));
      button.append(measures);
      if (!matches) button.append(element("span", "outside-filters", "Selected outside filters"));
      item.append(button);
      ui.list.append(item);
      if (selected) selectedRow = button;
      if (finding.id === focusedId) focusedRow = button;
    }
    const total = state.index.findings.size;
    ui.findingsCount.textContent = `${number.format(shown)} of ${number.format(total)} across the model`;
    ui.findingsEmpty.hidden = ui.list.children.length > 0;
    ui.findingsEmpty.textContent = total ? "No findings match these filters." : "No findings in this report.";
    if (keepFocus) focusedRow?.focus({ preventScroll: true });
    if (reveal && selectedRow) scrollToRow(selectedRow);
  }

  function scrollToRow(row) {
    const list = ui.list.getBoundingClientRect();
    const item = row.getBoundingClientRect();
    if (item.top < list.top) ui.list.scrollTop += item.top - list.top;
    else if (item.bottom > list.bottom) ui.list.scrollTop += item.bottom - list.bottom;
  }

  function selectFinding(id) {
    const finding = state.index?.findings.get(id);
    if (!finding) return;
    const { storey, element: match } = locateFinding(state.index, finding);
    if (storey && storey !== state.storey) showStorey(storey);
    state.selected = finding;
    plan.select(storey ? finding : null, match, true);
    renderFindings(true);
    const measures = renderDetail();
    const panel = ui.detail.parentElement;
    if (panel.getBoundingClientRect().top < 0 || measures.getBoundingClientRect().bottom > window.innerHeight) {
      panel.scrollIntoView({ block: "start" });
    }
  }

  function section(title, content) {
    const block = element("section", "detail-section");
    block.append(element("h4", "", title), content);
    return block;
  }

  function citationBlock(citation) {
    const block = element("div", "citation");
    block.append(element("p", "", citation.document), element("p", "muted",
      [citation.clause, citation.page == null ? null : `Page ${citation.page}`].filter(Boolean).join(" · ")));
    if (/^https?:\/\//i.test(citation.url ?? "")) {
      const link = element("a", "", "Open source document");
      link.href = citation.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      block.append(link);
    }
    return block;
  }

  async function copyId(id, status, code) {
    try {
      if (navigator.clipboard) await navigator.clipboard.writeText(id);
      else {
        const selection = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(code);
        selection.removeAllRanges();
        selection.addRange(range);
        if (!document.execCommand("copy")) throw new Error("Clipboard unavailable.");
        selection.removeAllRanges();
      }
      status.textContent = "GlobalId copied.";
    } catch {
      status.textContent = "Clipboard unavailable. Select and copy the GlobalId above.";
    }
  }

  function relatedDoors(relatedElements) {
    const list = element("ul", "related-elements");
    let activeButton;
    for (const { global_id, name, note } of relatedElements) {
      const match = state.index.elements.get(global_id);
      const button = element("button", "button", name || match?.element.name || global_id);
      button.type = "button";
      button.disabled = !match?.element.position;
      button.setAttribute("aria-pressed", "false");
      button.addEventListener("click", () => {
        if (match.storey !== state.storey) showStorey(match.storey);
        plan.selectRelatedDoor(match.element);
        activeButton?.setAttribute("aria-pressed", "false");
        button.setAttribute("aria-pressed", "true");
        activeButton = button;
        const { top, bottom } = plan.view.getBoundingClientRect();
        if (bottom <= 0 || top >= window.innerHeight) plan.view.scrollIntoView({ block: "nearest" });
      });
      const item = element("li");
      item.append(button);
      if (note) item.append(element("p", "muted", note));
      list.append(item);
    }
    return section("Likely exits", list);
  }

  function renderDetail() {
    ui.detail.replaceChildren();
    const finding = state.selected;
    if (!finding) {
      ui.detail.append(element("p", "muted", "Select a finding, room or door to review its details."));
      return;
    }
    const rule = state.rules.get(finding.rule_id);
    const { storey, element: match } = locateFinding(state.index, finding);
    const heading = element("div", "detail-title");
    heading.append(element("h3", "", findingName(finding)), badge(finding.severity));
    const subtitle = [ruleTitle(finding.rule_id), storey && storeyName(storey), finding.id].filter(Boolean).join(" · ");
    ui.detail.append(heading, element("p", "muted", subtitle), element("p", "finding-message", finding.message));
    if (!hasPlanGeometry(finding, { storey, element: match })) {
      ui.detail.append(element("p", "muted", "No plan geometry is available for this finding."));
    }
    const measures = element("dl", "detail-measures");
    for (const [label, value] of [["Measured", finding.measured], ["Required", finding.required]]) {
      const part = element("div");
      part.append(element("dt", "", label), element("dd", "", formatMeasure(value)));
      measures.append(part);
    }
    ui.detail.append(measures);
    if (finding.related_elements?.length) ui.detail.append(relatedDoors(finding.related_elements));
    if (finding.fix_hint) ui.detail.append(section("Suggested fix", element("p", "", finding.fix_hint)));
    if (rule?.citation) ui.detail.append(section("Code citation", citationBlock(rule.citation)));
    if (rule?.assumptions?.length) {
      const list = element("ul", "assumptions");
      list.append(...rule.assumptions.map((text) => element("li", "", text)));
      ui.detail.append(section("Rule assumptions", list));
    }
    const tools = element("div", "id-tools");
    const id = finding.element.global_id;
    const code = element("code", "", id);
    const button = element("button", "button", "Copy GlobalId");
    const status = element("span", "copy-status");
    status.setAttribute("role", "status");
    button.type = "button";
    button.addEventListener("click", () => copyId(id, status, code));
    tools.append(code, button, status);
    ui.detail.append(tools);
    return measures;
  }

  ui.chooseFile.addEventListener("click", () => ui.ifcFile.click());
  get("dismiss-error").addEventListener("click", () => setError());
  ui.ifcFile.addEventListener("change", () => {
    checkFile(ui.ifcFile.files[0]);
    ui.ifcFile.value = "";
  });
  ui.drop.addEventListener("dragover", (event) => {
    if (!Array.from(event.dataTransfer.types).includes("Files")) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = state.api && !state.busy ? "copy" : "none";
    ui.drop.classList.toggle("drag-over", state.api && !state.busy);
  });
  ui.drop.addEventListener("dragleave", (event) => {
    if (!ui.drop.contains(event.relatedTarget)) ui.drop.classList.remove("drag-over");
  });
  ui.drop.addEventListener("drop", (event) => {
    event.preventDefault();
    ui.drop.classList.remove("drag-over");
    if (event.dataTransfer.files.length > 1) setError("Choose one IFC file at a time.");
    else checkFile(event.dataTransfer.files[0]);
  });
  ui.sampleForm.addEventListener("submit", (event) => {
    event.preventDefault();
    checkSample();
  });
  ui.sample.addEventListener("change", sampleDescription);
  ui.chooseDemo.addEventListener("click", () => ui.demoFile.click());
  ui.demoFile.addEventListener("change", async () => {
    const file = ui.demoFile.files[0];
    if (!file) return;
    setError();
    setBusy("Reading local results…");
    try {
      showResults(JSON.parse(await file.text()));
      ui.demoHelp.textContent = `Showing local results from ${file.name}.`;
    } catch {
      setError("Could not read this results file. Choose a results JSON file from the egress checker.");
    } finally {
      ui.demoFile.value = "";
      setBusy();
    }
  });
  ui.tabs.addEventListener("click", (event) => {
    const tab = event.target.closest("[role=tab]");
    if (tab) openTab(tab);
  });
  ui.tabs.addEventListener("keydown", (event) => {
    const tabs = [...ui.tabs.children];
    const current = tabs.indexOf(event.target);
    const next = {
      ArrowRight: (current + 1) % tabs.length,
      ArrowLeft: (current + tabs.length - 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    }[event.key];
    if (current < 0 || next == null) return;
    event.preventDefault();
    openTab(tabs[next]);
    tabs[next].focus();
  });
  for (const filter of [ui.ruleFilter, ui.severityFilter]) {
    filter.addEventListener("change", () => renderFindings());
  }
  ui.list.addEventListener("click", (event) => {
    const id = event.target.closest("[data-finding]")?.dataset.finding;
    if (id) selectFinding(id);
  });

  init();
})();
