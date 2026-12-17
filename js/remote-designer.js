// Easy BACnet Remote Designer (beta). Builds a Custom Remote in the exact JSON
// the app uses (RemoteLayout.toJson in app/.../remote/RemoteModels.kt), locks it
// with a 12-character code (remote-code.js) and stores it on api.easybacnet.com
// for 30 days. The phone types the code in My Remotes -> menu -> Get remote by code.

import {
  newRemoteCode, formatRemoteCode, normalizeRemoteCode, deriveRemoteKeys,
  sealRemote, openRemote, newEditKey, sha256Hex,
} from "./remote-code.js";

const LOCAL = ["localhost", "127.0.0.1"].includes(location.hostname);
// ?api= is for local testing only; on easybacnet.com the server address is fixed.
const API = LOCAL ? (new URLSearchParams(location.search).get("api") || "http://127.0.0.1:8797") : window.EB_REMOTE_API;

// Page layout: "classic" (/beta/remote-designer), "b" (phone first, settings pop up
// beside the tile) or "f" (toolbox + layers, phone, inspector). Same engine for all.
const LAYOUT = document.body.dataset.layout || "classic";

const MAX_ROWS = 32;            // designer limit (the app allows 60)
const GRID_WIDTHS = [4, 5, 6];  // RemoteLayout.phoneColumns; 5-6 need app 1.6.0+
const MAX_INSTANCE = 4194303;   // BACnet instance numbers are 0..4194302
const DRAFT_KEY = "ebRemoteDesigner.draft";
const CODES_KEY = "ebRemoteDesigner.codes";

// Same list and order as RemoteActivity.MANUAL_TYPES.
const TYPES = [
  [0, "Analog Input"], [1, "Analog Output"], [2, "Analog Value"], [3, "Binary Input"], [4, "Binary Output"],
  [5, "Binary Value"], [13, "Multi-state Input"], [14, "Multi-state Output"], [19, "Multi-state Value"],
  [45, "Integer Value"], [46, "Large Analog Value"], [48, "Positive Integer Value"], [54, "Lighting Output"],
];
const typeName = (t) => (TYPES.find((x) => x[0] === t) || [t, "Object type " + t])[1];
const TYPE_SHORT = { 0: "AI", 1: "AO", 2: "AV", 3: "BI", 4: "BO", 5: "BV", 13: "MSI", 14: "MSO", 19: "MSV", 45: "IV", 46: "LAV", 48: "PIV", 54: "LO" };
const isBinary = (t) => t === 3 || t === 4 || t === 5;
const isMulti = (t) => t === 13 || t === 14 || t === 19;
const isInput = (t) => t === 0 || t === 3 || t === 13;

// Wording matches the app's strings.xml.
const KINDS = {
  READOUT: "Readout — live value, never writes",
  INDICATOR: "Indicator — status light (read-only)",
  SETPOINT: "Setpoint — minus / value / plus",
  TOGGLE: "Toggle — on and off",
  BUTTON: "Button — sends one fixed value",
  MULTISTATE: "Multi-state — pick a named state",
  RELEASE: "Release — hands a point back to auto",
  CONNECTION: "Connection status — green when the device answers",
};
const KIND_SHORT = { READOUT: "Readout", INDICATOR: "Indicator", SETPOINT: "Setpoint", TOGGLE: "Toggle",
  BUTTON: "Button", MULTISTATE: "Multi-state", RELEASE: "Release", CONNECTION: "Connection" };
const ACCENTS = [
  ["DEFAULT", "Theme default"], ["BLUE", "Blue"], ["GREEN", "Green — running / normal"], ["AMBER", "Amber — caution"],
  ["RED", "Red — stops equipment"], ["PURPLE", "Purple"], ["TEAL", "Teal"], ["ORANGE", "Orange"], ["PINK", "Pink"], ["SLATE", "Slate grey"],
];
const LAMP_COLORS = ACCENTS.filter((a) => a[0] !== "DEFAULT");
/** Controls that show their value as text, so its colour can be picked. */
const VALUE_KINDS = ["READOUT", "SETPOINT", "TOGGLE", "MULTISTATE"];
/** Background picture: base64 characters kept at most (the phone takes up to 600 000). */
const BG_MAX = 400_000;
/** How long a code stays alive, the maker's pick (the server takes 7, 14 or 30). */
const KEEP_DAYS = [7, 14, 30];
let keepDays = 30;
const STYLES = [["FILLED", "Filled"], ["OUTLINED", "Outlined"], ["BOLD", "Bold"], ["PLAIN", "Plain"]];
const IND_STYLES = [["LAMP", "Lamp"], ["LED", "LED"], ["PILL", "Pill"], ["BAR", "Bar"], ["RING", "Ring"]];

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : ([1e7] + -1e3 + -4e3 + -8e3 + -1e11).replace(/[018]/g,
  (c) => (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16)));
const num = (v) => (v === "" || v === null || v === undefined || !isFinite(Number(v)) ? null : Number(v));
const plain = (n) => (n === null || n === undefined ? "" : String(Math.round(n * 1000) / 1000));

// ---------------------------------------------------------------- model

function newWidget(kind, type, inst, label) {
  const w = {
    id: uuid(), kind, label: label || "", objectType: type, objectInstance: inst, priority: 8,
    step: 1, onValue: 1, offValue: 0, buttonValue: 1, states: [], accent: "DEFAULT", style: "FILLED",
    bigValue: false, deviceInstance: -1, shape: "ROUNDED", icon: "", onThreshold: 0.5,
    onColor: "GREEN", offColor: "RED", indicatorStyle: "LAMP", stepButtons: true, valueColor: "", gx: 0, gy: 0, gw: 2, gh: 1,
  };
  if (kind === "MULTISTATE") { w.gw = 4; w.states = ["State 1", "State 2", "State 3"]; }
  if (kind === "RELEASE") { w.accent = "AMBER"; }
  if (kind === "CONNECTION") { w.objectType = 8; w.objectInstance = model.deviceInstance ?? 0; if (!w.label) w.label = "Connection"; }
  return w;
}

function blank() {
  return { name: "", deviceInstance: null, deviceName: "", deviceIp: "", devicePort: 47808, widgets: [], id: uuid(), cols: 4, rows: 0, bg: "", bgDim: 40 };
}
/** Grid width on the phone (4 standard, up to 6). */
const gridCols = () => (GRID_WIDTHS.includes(model.cols) ? model.cols : 4);
/** Empty rows to show while editing: the chosen height, or what fits the screen (5 or 6). */
const fitRows = () => model.rows || (innerHeight >= 1000 ? 6 : 5);
/** Rows the edit grid shows: at least the chosen height, plus one free row under the last control. */
function shownRows() {
  const used = model.widgets.reduce((m, w) => Math.max(m, w.gy + w.gh), 0);
  return Math.min(MAX_ROWS, Math.max(used + 1, fitRows()));
}

let model = blank();
let selected = null;        // widget id
let mode = "edit";          // edit | try
let sim = {};               // "Try it" values by widget id
let lastCode = null;        // { code, editKey, expires, savedJson }
let savedJson = null;       // the remote as it was when Save was pressed (a code needs a saved remote)
const isSaved = () => savedJson !== null && savedJson === JSON.stringify(toLayoutJson());
/** Save: the person confirms the remote as it is now. Any edit after this needs a new Save. */
function saveRemote() {
  const p = readyProblem();
  if (p) { setCodeMsg(p, "err"); return false; }
  savedJson = JSON.stringify(toLayoutJson());
  setCodeMsg("Saved. Now get the remote code.", "ok");
  render();
  return true;
}

/** The layout JSON the app reads (RemoteLayout.fromJson). */
function toLayoutJson() {
  const o = {
    id: model.id, deviceInstance: model.deviceInstance ?? -1, name: model.name.trim(), columns: gridCols(), phoneColumns: gridCols(),
    createdMs: 0, deviceName: model.deviceName.trim(), deviceIp: model.deviceIp.trim(),
    devicePort: model.devicePort || 47808, deviceMacHex: "", extraDevices: [],
    widgets: model.widgets.map((w) => {
      const x = { ...w };
      if (x.kind === "CONNECTION") { x.objectType = 8; x.objectInstance = model.deviceInstance ?? 0; }
      // The designer has no Lowest/Highest fields: never send limits nobody can see.
      delete x.minValue; delete x.maxValue;
      if (x.stepButtons !== false) delete x.stepButtons;   // the app's default
      if (!x.valueColor) delete x.valueColor;
      return x;
    }),
  };
  if (model.rows) o.phoneRows = model.rows;
  if (model.bg) { o.background = model.bg; o.backgroundDim = model.bgDim; }   // designer only; the app ignores it
  return o;
}

function fromLayoutJson(o) {
  if (!o || typeof o !== "object" || !Array.isArray(o.widgets)) throw new Error("That isn't an Easy BACnet remote.");
  if ((o.extraDevices && o.extraDevices.length) || o.widgets.some((w) => w.deviceInstance !== undefined && w.deviceInstance !== -1)) {
    throw new Error("That file is a control panel (several devices). The Remote Designer makes single-device remotes.");
  }
  const m = blank();
  m.id = typeof o.id === "string" && o.id ? o.id : uuid();
  m.name = String(o.name || "").slice(0, 60);
  m.deviceInstance = Number.isInteger(o.deviceInstance) && o.deviceInstance >= 0 && o.deviceInstance < MAX_INSTANCE ? o.deviceInstance : null;
  m.deviceName = String(o.deviceName || "").slice(0, 80);
  m.deviceIp = o.deviceNetwork ? "" : String(o.deviceIp || "");   // routed devices need a scan in the app
  m.devicePort = Number(o.devicePort) || 47808;
  // Older files and PC layouts have no phoneColumns: the phone shows them 4 wide.
  m.cols = GRID_WIDTHS.includes(o.phoneColumns) ? o.phoneColumns : 4;
  m.bg = typeof o.background === "string" && /^[A-Za-z0-9+/]+={0,2}$/.test(o.background) && o.background.length <= BG_MAX ? o.background : "";
  m.bgDim = Number.isInteger(o.backgroundDim) ? Math.max(0, Math.min(80, o.backgroundDim)) : 40;
  m.rows = Number.isInteger(o.phoneRows) && o.phoneRows >= 4 && o.phoneRows <= MAX_ROWS ? o.phoneRows : 0;
  for (const src of o.widgets.slice(0, MAX_ROWS * m.cols)) {
    const kind = KINDS[src.kind] ? src.kind : "READOUT";
    const w = { ...newWidget(kind, Number(src.objectType) || 0, Number(src.objectInstance) || 0, ""), ...src, kind };
    w.id = typeof w.id === "string" && w.id ? w.id : uuid();
    w.deviceInstance = -1;
    w.states = Array.isArray(w.states) ? w.states.map(String) : [];
    w.stepButtons = w.stepButtons !== false;
    w.valueColor = LAMP_COLORS.some(([v]) => v === w.valueColor) ? w.valueColor : "";
    m.widgets.push(w);
  }
  fitTo(m, m.cols);
  return m;
}

/** Same as RemoteLayout.fitTo: squeeze a wider (PC) layout into the grid width. */
function fitTo(m, cols) {
  for (const w of m.widgets) {
    w.gw = Math.max(1, Math.min(cols, w.gw | 0 || 2));
    w.gh = Math.max(1, Math.min(3, w.gh | 0 || 1));
    w.gx = Math.max(0, Math.min(cols - w.gw, w.gx | 0));
    w.gy = Math.max(0, Math.min(MAX_ROWS - w.gh, w.gy | 0));
  }
  const placed = [];
  for (const w of m.widgets) {
    if (placed.some((p) => overlaps(p, w.gx, w.gy, w.gw, w.gh))) {
      const s = freeSlot(placed, w.gw, w.gh);
      w.gx = s[0]; w.gy = s[1];
    }
    placed.push(w);
  }
}

const overlaps = (w, x, y, ww, hh) => x < w.gx + w.gw && w.gx < x + ww && y < w.gy + w.gh && w.gy < y + hh;
function fits(x, y, ww, hh, ignoreId) {
  if (x < 0 || y < 0 || x + ww > gridCols() || y + hh > MAX_ROWS) return false;
  return !model.widgets.some((w) => w.id !== ignoreId && overlaps(w, x, y, ww, hh));
}
function freeSlot(list, ww, hh) {
  for (let y = 0; y < MAX_ROWS; y++) {
    for (let x = 0; x <= gridCols() - ww; x++) {
      if (!list.some((w) => overlaps(w, x, y, ww, hh))) return [x, y];
    }
  }
  return [0, MAX_ROWS - hh];
}
const minWidth = (w) => (w.kind === "SETPOINT" || w.kind === "MULTISTATE" ? 2 : 1);

// ---------------------------------------------------------------- undo / draft

let history = [], future = [];
const snapshot = () => JSON.stringify(model);
function commit(skipHistory) {
  if (!skipHistory) {
    history.push(lastSnap);
    if (history.length > 100) history.shift();
    future = [];
  }
  lastSnap = snapshot();
  try { localStorage.setItem(DRAFT_KEY, lastSnap); } catch {}
  render();
}
let lastSnap = snapshot();
function undo() {
  if (!history.length) return;
  future.push(snapshot());
  model = JSON.parse(history.pop());
  if (!model.widgets.some((w) => w.id === selected)) selected = null;
  commit(true); fillDeviceForm();
}
function redo() {
  if (!future.length) return;
  history.push(snapshot());
  model = JSON.parse(future.pop());
  commit(true); fillDeviceForm();
}

// ---------------------------------------------------------------- phone rendering

function sampleValue(w) {
  const s = sim[w.id];
  switch (w.kind) {
    case "SETPOINT": return s ?? 72;
    case "TOGGLE": return s ?? true;
    case "MULTISTATE": return s ?? 1;
    case "INDICATOR": case "CONNECTION": return s ?? true;
    default: return s;
  }
}

function lampHtml(w, lit) {
  const c = `var(--a-${lit ? w.onColor : w.offColor}, var(--a-GREEN))`;
  const text = w.kind === "CONNECTION" ? (lit ? "Connected" : "No connection") : lit ? "Active" : "Inactive";
  switch (w.indicatorStyle) {
    case "PILL": return `<div class="ind"><span class="pill" style="background:${c}">${text}</span></div>`;
    case "BAR": return `<div class="ind" style="width:100%"><span class="indbar" style="background:${c}"></span><span>${text}</span></div>`;
    case "RING": return `<div class="ind"><span class="ring" style="border-color:${c}"></span><span>${text}</span></div>`;
    case "LED": return `<div class="ind"><span class="lamp led" style="--c:${c};background:color-mix(in srgb, ${c} 30%, transparent)"><i style="background:${c}"></i></span><span>${text}</span></div>`;
    default: return `<div class="ind"><span class="lamp" style="background:color-mix(in srgb, ${c} 28%, transparent)"><i style="background:${c}"></i></span><span>${text}</span></div>`;
  }
}

function tileInner(w) {
  const label = esc(w.label || `${typeName(w.objectType)} ${w.objectInstance}`);
  const v = sampleValue(w);
  const vc = w.valueColor ? ` style="color:var(--a-${w.valueColor})"` : "";
  let body = "";
  switch (w.kind) {
    case "SETPOINT":
      body = w.stepButtons === false
        ? `<div class="val"${vc} data-act="type">${esc(plain(v))}</div>`
        : `<div class="sp"><span class="pm" data-act="minus">&minus;</span><span class="v"${vc}>${esc(plain(v))}</span><span class="pm" data-act="plus">+</span></div>`;
      break;
    case "TOGGLE": body = `<div class="val"${vc}>${v ? "On" : "Off"}</div>`; break;
    case "BUTTON": body = `<div class="val small">Tap to send</div>`; break;
    case "RELEASE": body = `<div class="val small">Tap to release</div>`; break;
    case "MULTISTATE": body = `<div class="val"${vc}>${esc(w.states[(v || 1) - 1] || `State ${v || 1}`)}</div>`; break;
    case "INDICATOR": case "CONNECTION": body = lampHtml(w, !!v); break;
    default:
      body = `<div class="val"${vc}>${isBinary(w.objectType) ? "Active" : isMulti(w.objectType) ? "1" : "72.4"}</div>`;
  }
  return `<div class="lbl">${label}</div>${body}`;
}

function render() {
  const app = $("app");
  app.classList.toggle("editing", mode === "edit");
  $("appTitle").textContent = model.name.trim() || "Custom Remote";
  $("appAct").textContent = mode === "edit" ? "DONE" : "EDIT";
  $("appLast").textContent = model.deviceInstance != null
    ? (model.deviceName.trim() || "Device " + model.deviceInstance) : "No device ID yet";
  $("appDot").textContent = mode === "edit" ? "Online" : "Online";
  $("appHint").textContent = mode === "edit"
    ? "Drag controls to rearrange them. Tap one to change it."
    : "Live. Tap a control to change it on the unit.";
  $("addBtn").hidden = mode !== "edit";
  $("refreshBtn").hidden = mode === "edit";
  $("appEmpty").hidden = model.widgets.length > 0;
  $("appEmpty").textContent = mode !== "edit" ? "No controls yet. Tap Edit to add some."
    : LAYOUT === "b3" ? "Drag a part up from the dock below, or tap one."
    : LAYOUT === "classic" ? "Tap Add Control to place your first control."
    : "Drag a part onto the phone.";
  $("previewNote").textContent = mode === "edit"
    ? "Values here are examples. Nothing is sent to any device from this page."
    : "Try it: tap the controls to see how they behave. This is a simulation; nothing is sent.";

  const grid = $("grid");
  const used = model.widgets.reduce((m, w) => Math.max(m, w.gy + w.gh), 0);
  const rows = mode === "edit" ? shownRows() : used;
  grid.style.setProperty("--cols", gridCols());
  const app2 = $("app");
  app2.classList.toggle("hasbg", !!model.bg);
  const d = (model.bgDim || 0) / 100;
  app2.style.backgroundImage = model.bg ? `linear-gradient(rgba(0,0,0,${d}),rgba(0,0,0,${d})), url(data:image/jpeg;base64,${model.bg})` : "";
  grid.dataset.cols = gridCols();
  let html = "";
  if (mode === "edit") {
    for (let y = 0; y < rows; y++) for (let x = 0; x < gridCols(); x++) {
      html += `<div class="cell" data-x="${x}" data-y="${y}" style="grid-column:${x + 1};grid-row:${y + 1}"></div>`;
    }
  }
  for (const w of model.widgets) {
    const cls = ["tile", w.style, w.bigValue ? "big" : "", w.id === selected && mode === "edit" ? "sel" : ""].join(" ");
    const acc = w.accent && w.accent !== "DEFAULT" ? `--acc:var(--a-${w.accent});` : "";
    html += `<div class="${cls}" data-id="${w.id}" data-w="${w.gw}" tabindex="0" role="button" aria-label="${esc(w.label || KIND_SHORT[w.kind])}"
      style="${acc}grid-column:${w.gx + 1} / span ${w.gw};grid-row:${w.gy + 1} / span ${w.gh}">${tileInner(w)}</div>`;
  }
  grid.innerHTML = html;
  document.body.classList.toggle("has-sel", mode === "edit" && model.widgets.some((w) => w.id === selected));
  renderControlPanel();
  renderCodeArea();
  renderLayers();
  renderStripCode();
  renderQuickBar();
  $("undo").disabled = !history.length;
  $("redo").disabled = !future.length;
  placePopover();
}

// Layout F: the Layers list (every control, top to bottom). Click one to select it.
function renderLayers() {
  const box = $("layers");
  if (!box) return;
  const list = model.widgets.slice().sort((a, b) => a.gy - b.gy || a.gx - b.gx);
  box.innerHTML = list.length ? list.map((w) => `<li><button type="button" data-lay="${w.id}" class="${w.id === selected && mode === "edit" ? "on" : ""}">
      <svg viewBox="0 0 40 40" aria-hidden="true">${ICONS[w.kind]}</svg>
      <span class="ln">${esc(w.label || KIND_SHORT[w.kind])}</span><span class="lp">${esc(TYPE_SHORT[w.objectType] || w.objectType)} ${w.objectInstance}</span></button></li>`).join("")
    : `<li class="none">Nothing yet. Drag a part onto the phone.</li>`;
  box.querySelectorAll("[data-lay]").forEach((b) => b.onclick = () => {
    if (mode !== "edit") setMode("edit");
    selected = b.dataset.lay; render();
  });
}

// Layout B: the settings card sits level with the selected tile, like a pop-up.
function placePopover() {
  if (LAYOUT !== "b") return;
  const pop = $("ctlPanel");
  const t = mode === "edit" && selected && $("grid").querySelector(`.tile[data-id="${selected}"]`);
  const wide = window.matchMedia("(min-width: 1100px)").matches;
  pop.classList.toggle("pointing", !!t && wide);
  if (!t || !wide) { pop.style.marginTop = ""; return; }
  const col = pop.parentElement.getBoundingClientRect();
  pop.style.marginTop = Math.max(0, t.getBoundingClientRect().top - col.top - 6) + "px";
}
window.addEventListener("resize", () => placePopover());

// Layout B3: a small toolbar pops up right above the selected tile (name, point,
// colour, width, duplicate, delete). "More" opens every setting in a side drawer.
let drawerOpen = false;     // B3: the "All settings" drawer
let qColors = false;        // B3: colour swatches unfolded under the toolbar
function renderQuickBar() {
  const bar = $("qbar");
  if (!bar) return;
  const w = mode === "edit" && model.widgets.find((x) => x.id === selected);
  document.body.classList.toggle("drawer-open", !!w && drawerOpen);
  if (!w) { bar.hidden = true; bar.dataset.for = ""; qColors = false; return; }
  bar.hidden = false;
  // Don't rebuild while typing in it (the cursor would jump); just follow the tile.
  if (!(bar.dataset.for === w.id && bar.contains(document.activeElement))) {
    bar.dataset.for = w.id;
    const opt = (list, cur) => list.map(([v, n]) => `<option value="${v}"${String(v) === String(cur) ? " selected" : ""}>${esc(n)}</option>`).join("");
    const widths = (gridCols() === 4 ? [[1, "¼"], [2, "½"], [3, "¾"], [4, "Full"]]
      : Array.from({ length: gridCols() }, (_, i) => [i + 1, i + 1 === gridCols() ? "Full" : `${i + 1}/${gridCols()}`])).filter(([v]) => v >= minWidth(w));
    const acc = w.accent === "DEFAULT" ? "linear-gradient(135deg,#5AA9F0 50%,#0B5CAD 50%)" : `var(--a-${w.accent})`;
    bar.innerHTML = `<div class="qrow">
      <input type="text" data-q="label" maxlength="40" value="${esc(w.label)}" placeholder="${esc(`${typeName(w.objectType)} ${w.objectInstance}`)}" title="Name of control" aria-label="Name of control">
      <select data-q="objectType" title="Object type" aria-label="Object type">${opt(TYPES.map(([t, n]) => [t, TYPE_SHORT[t]]), w.objectType)}</select>
      <input type="number" data-q="objectInstance" min="0" max="4194302" value="${w.objectInstance}" title="Object instance" aria-label="Object instance">
      <span class="vs"></span>
      <button type="button" class="qdot${qColors ? " on" : ""}" data-qa="colors" title="Colour" aria-label="Colour" style="background:${acc}"></button>
      <select data-q="gw" title="Width" aria-label="Width">${opt(widths, w.gw)}</select>
      <span class="vs"></span>
      <button type="button" data-qa="dup" title="Duplicate" aria-label="Duplicate">&#10697;</button>
      <button type="button" data-qa="del" class="x" title="Delete" aria-label="Delete">&#10005;</button>
      <button type="button" data-qa="more" class="more${drawerOpen ? " on" : ""}" title="Every setting">More &rsaquo;</button>
    </div>
    ${qColors ? `<div class="qrow qsws">${ACCENTS.map(([v, n]) => `<button type="button" class="qsw${w.accent === v ? " on" : ""}" data-acc="${v}" title="${esc(n)}"
      style="background:${v === "DEFAULT" ? "linear-gradient(135deg,#5AA9F0 50%,#0B5CAD 50%)" : `var(--a-${v})`}"></button>`).join("")}</div>` : ""}
    <div class="qmsg" id="qMsg"></div>`;
    let typing;
    bar.querySelectorAll("[data-q]").forEach((el) => {
      const k = el.dataset.q;
      el.addEventListener(el.tagName === "SELECT" ? "change" : "input", () => {
        if (k === "label") { w.label = el.value; clearTimeout(typing); typing = setTimeout(() => commit(), 500); render(); return; }
        const v = Number(el.value);
        if (k === "objectInstance") {
          const ok = el.value !== "" && Number.isInteger(v) && v >= 0 && v < MAX_INSTANCE;
          el.classList.toggle("bad", !ok);
          if (!ok) return;
          w.objectInstance = v; clearTimeout(typing); typing = setTimeout(() => commit(), 400); render(); return;
        }
        if (k === "objectType") { w.objectType = v; bar.dataset.for = ""; commit(); return; }
        if (k === "gw") {
          const x = Math.min(w.gx, gridCols() - v);
          if (!fits(x, w.gy, v, w.gh, w.id)) { el.value = w.gw; $("qMsg").textContent = "No room for that width here. Move it first."; return; }
          w.gx = x; w.gw = v; bar.dataset.for = ""; commit();
        }
      });
      el.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); el.blur(); } if (e.key === "Escape") { el.blur(); selected = null; render(); } });
    });
    bar.querySelectorAll("[data-qa]").forEach((b) => b.onclick = () => {
      const a = b.dataset.qa;
      if (a === "colors") { qColors = !qColors; bar.dataset.for = ""; render(); }
      if (a === "del") removeWidget(w);
      if (a === "dup") {
        const c = JSON.parse(JSON.stringify(w)); c.id = uuid();
        const s = freeSlot(model.widgets, c.gw, c.gh); c.gx = s[0]; c.gy = s[1];
        model.widgets.push(c); selected = c.id; bar.dataset.for = ""; commit();
      }
      if (a === "more") {
        drawerOpen = !drawerOpen; bar.dataset.for = ""; render();
        // Narrow screens put the drawer under the phone: take the user to it.
        if (drawerOpen && !window.matchMedia("(min-width: 861px)").matches) $("ctlPanel").scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
    bar.querySelectorAll("[data-acc]").forEach((b) => b.onclick = () => { w.accent = b.dataset.acc; bar.dataset.for = ""; commit(); });
  }
  if (focusInst) { focusInst = false; const el = bar.querySelector('[data-q="objectInstance"]'); if (el) { el.focus(); el.select(); } }
  // Sit just above the tile (or below it when it's the top row and there's no room).
  const t = $("grid").querySelector(`.tile[data-id="${w.id}"]`);
  const host = bar.offsetParent;
  if (!t || !host) return;
  const hr = host.getBoundingClientRect(), tr = t.getBoundingClientRect();
  const left = Math.max(-70, 8 - hr.left, Math.min(hr.width - bar.offsetWidth + 10, tr.left - hr.left + tr.width / 2 - bar.offsetWidth / 2));
  let top = tr.top - hr.top - bar.offsetHeight - 6;
  if (top < 40) top = tr.bottom - hr.top + 6;
  bar.style.left = left + "px"; bar.style.top = top + "px";
}

// Layout B: the strip's code button shows the code once there is one.
function renderStripCode() {
  // F also has a copy of the button at the bottom of the left column.
  for (const b of [$("stripGet"), $("leftGet")]) {
    if (!b) continue;
    if (!lastCode) { b.textContent = isSaved() ? "Get remote code" : "Save remote"; b.classList.add("primary"); continue; }
    const changed = JSON.stringify(toLayoutJson()) !== lastCode.savedJson;
    b.textContent = changed ? "Save changes to code" : "Code " + formatRemoteCode(lastCode.code);
    b.classList.toggle("primary", changed);
  }
}

// ---------------------------------------------------------------- drag / select / try

let drag = null;
$("grid").addEventListener("pointerdown", (e) => {
  const tile = e.target.closest(".tile");
  if (!tile) {
    // Layouts B and F: tapping an empty spot closes the control's settings.
    if (LAYOUT !== "classic" && mode === "edit" && selected) { selected = null; render(); }
    return;
  }
  const w = model.widgets.find((x) => x.id === tile.dataset.id);
  if (!w) return;
  if (mode === "try") { tryTap(w, e.target.closest("[data-act]")?.dataset.act); return; }
  e.preventDefault();
  const r = tile.getBoundingClientRect();
  drag = { w, tile, startX: e.clientX, startY: e.clientY, offX: e.clientX - r.left, offY: e.clientY - r.top, moved: false, target: null };
  try { tile.setPointerCapture(e.pointerId); } catch {}
});
$("grid").addEventListener("pointermove", (e) => {
  if (!drag) return;
  if (!drag.moved && Math.hypot(e.clientX - drag.startX, e.clientY - drag.startY) < 6) return;
  drag.moved = true;
  drag.tile.classList.add("dragging");
  const g = $("grid").getBoundingClientRect();
  const colW = g.width / gridCols(), rowH = parseFloat(getComputedStyle($("grid")).gridAutoRows) || 98;
  const x = Math.round((e.clientX - drag.offX - 4 - g.left) / colW);
  const y = Math.round((e.clientY - drag.offY - 4 - g.top) / rowH);
  const tx = Math.max(0, Math.min(gridCols() - drag.w.gw, x)), ty = Math.max(0, y);
  drag.target = [tx, ty, fits(tx, ty, drag.w.gw, drag.w.gh, drag.w.id)];
  for (const c of $("grid").querySelectorAll(".cell")) {
    const cx = +c.dataset.x, cy = +c.dataset.y;
    const inside = cx >= tx && cx < tx + drag.w.gw && cy >= ty && cy < ty + drag.w.gh;
    c.classList.toggle("drop", inside && drag.target[2]);
    c.classList.toggle("nodrop", inside && !drag.target[2]);
  }
});
function endDrag() {
  if (!drag) return;
  const d = drag; drag = null;
  if (!d.moved) { selected = d.w.id; render(); return; }
  if (d.target && d.target[2]) { d.w.gx = d.target[0]; d.w.gy = d.target[1]; selected = d.w.id; commit(); }
  else render();
}
$("grid").addEventListener("pointerup", endDrag);
$("grid").addEventListener("pointercancel", () => { drag = null; render(); });

function tryTap(w, act) {
  const v = sampleValue(w);
  if (w.kind === "SETPOINT") {
    const step = w.step > 0 ? w.step : 1;
    if (w.stepButtons === false) {
      // Like the phone: no − / +, so a tap asks for the new value.
      const t = prompt(`New value for ${w.label || "this setpoint"}`, plain(v));
      if (t === null || num(t.replace(",", ".")) === null) return;
      sim[w.id] = num(t.replace(",", "."));
      render();
      return;
    }
    let n = v + (act === "minus" ? -step : act === "plus" ? step : 0);
    sim[w.id] = Math.round(n * 1000) / 1000;
  } else if (w.kind === "TOGGLE" || w.kind === "INDICATOR" || w.kind === "CONNECTION") sim[w.id] = !v;
  else if (w.kind === "MULTISTATE") sim[w.id] = (v % Math.max(1, w.states.length)) + 1;
  else if (w.kind === "BUTTON") flash(`Would send ${plain(w.buttonValue)} at priority ${w.priority}.`);
  else if (w.kind === "RELEASE") flash(`Would release ${w.label || typeName(w.objectType)} at priority ${w.priority} (hands it back to auto).`);
  render();
}
let flashTimer;
function flash(text) {
  $("previewNote").textContent = text;
  clearTimeout(flashTimer);
  flashTimer = setTimeout(render, 2500);
}

document.addEventListener("keydown", (e) => {
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "");
  if ((e.ctrlKey || e.metaKey) && !typing && e.key.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? redo() : undo(); return; }
  if ((e.ctrlKey || e.metaKey) && !typing && e.key.toLowerCase() === "y") { e.preventDefault(); redo(); return; }
  if (typing || mode !== "edit" || !selected || document.querySelector("dialog[open]")) return;
  const w = model.widgets.find((x) => x.id === selected);
  if (!w) return;
  const dirs = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
  if (dirs[e.key]) { e.preventDefault(); move(w, ...dirs[e.key]); }
  if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); removeWidget(w); }
});

function move(w, dx, dy) {
  const x = w.gx + dx, y = w.gy + dy;
  if (fits(x, y, w.gw, w.gh, w.id)) { w.gx = x; w.gy = y; commit(); }
}
function removeWidget(w) {
  model.widgets = model.widgets.filter((x) => x.id !== w.id);
  selected = null; delete sim[w.id];
  commit();
}

// ---------------------------------------------------------------- toolbar

function setMode(m) {
  mode = m; sim = {};
  $("modeEdit").classList.toggle("on", m === "edit");
  $("modeTry").classList.toggle("on", m === "try");
  render();
}
$("modeEdit").onclick = () => setMode("edit");
$("modeTry").onclick = () => setMode("try");
$("appAct").onclick = () => setMode(mode === "edit" ? "try" : "edit");
function setTheme(t) {
  $("app").classList.toggle("light", t === "light");
  $("thDark").classList.toggle("on", t !== "light");
  $("thLight").classList.toggle("on", t === "light");
}
$("thDark").onclick = () => setTheme("dark");
$("thLight").onclick = () => setTheme("light");
$("undo").onclick = undo;
$("redo").onclick = redo;

// ---------------------------------------------------------------- device form

function fillDeviceForm() {
  $("rName").value = model.name;
  $("rDev").value = model.deviceInstance ?? "";
  $("rDevName").value = model.deviceName;
  $("rIp").value = model.deviceIp;
  $("rPort").value = model.devicePort || 47808;
  // Advanced (IP/port) stays folded unless this remote uses it.
  $("advBox").open = !!model.deviceIp || (model.devicePort || 47808) !== 47808;
  fillGridForm();
  checkDevice();
}
const ipOk = (s) => s === "" || /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.test(s) && s.split(".").every((o) => +o <= 255);
function checkDevice() {
  const d = num($("rDev").value);
  $("rDev").classList.toggle("bad", $("rDev").value !== "" && !(Number.isInteger(d) && d >= 0 && d < MAX_INSTANCE));
  $("rIp").classList.toggle("bad", !ipOk($("rIp").value.trim()));
  if (!ipOk($("rIp").value.trim())) $("advBox").open = true;
}
// ---------------------------------------------------------------- grid size

$("gridRows").innerHTML = `<option value="0">Fit the screen</option>` +
  Array.from({ length: MAX_ROWS - 3 }, (_, i) => `<option value="${i + 4}">${i + 4} rows</option>`).join("");
function fillGridForm() {
  $("gridCols").value = String(gridCols());
  $("gridRows").value = String(model.rows || 0);
  $("gridNote").hidden = gridCols() === 4;
  fillBgForm();
}

// ---------------------------------------------------------------- background picture

function fillBgForm() {
  if (!$("bgFile")) return;
  const has = !!model.bg;
  $("bgThumb").hidden = !has;
  $("bgThumb").style.backgroundImage = has ? `url(data:image/jpeg;base64,${model.bg})` : "";
  $("bgRemove").hidden = !has;
  $("bgDimBox").hidden = !has;
  $("bgNote").hidden = !has;
  $("bgDim").value = String(model.bgDim ?? 40);
}
/** Shrink a picture to a phone-sized JPEG small enough to travel in a remote code. */
async function pictureToBase64(file) {
  const img = await createImageBitmap(file);
  let scale = Math.min(1, 1080 / Math.min(img.width, img.height), 1920 / Math.max(img.width, img.height));
  for (let tries = 0; tries < 8; tries++) {
    const c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(img.width * scale));
    c.height = Math.max(1, Math.round(img.height * scale));
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    for (const q of [0.82, 0.7, 0.58]) {
      const b64 = c.toDataURL("image/jpeg", q).split(",")[1] || "";
      if (b64 && b64.length <= BG_MAX) return b64;
    }
    scale *= 0.75;
  }
  throw Object.assign(new Error("That picture is too big. Try a smaller one."), { ownMessage: true });
}
if ($("bgFile")) {
  $("bgFile").onchange = async (e) => {
    const f = e.target.files && e.target.files[0];
    e.target.value = "";
    if (!f) return;
    if (!/^image\//.test(f.type)) { flash("Choose a picture file (JPG or PNG)."); return; }
    try {
      model.bg = await pictureToBase64(f);
      if (model.bgDim == null) model.bgDim = 40;
      fillBgForm(); commit();
    } catch (err) { flash(err && err.ownMessage ? err.message : "Couldn't read that picture. Try a JPG or PNG."); }
  };
  $("bgRemove").onclick = () => { model.bg = ""; fillBgForm(); commit(); };
  $("bgDim").oninput = () => { model.bgDim = Math.max(0, Math.min(80, +$("bgDim").value || 0)); render(); };
  $("bgDim").onchange = () => commit();
}
$("gridCols").onchange = () => {
  const n = +$("gridCols").value;
  if (!GRID_WIDTHS.includes(n) || n === gridCols()) return;
  const narrower = n < gridCols();
  model.cols = n;
  if (narrower) fitTo(model, n);   // tiles past the new edge move to the first free spot
  fillGridForm(); commit();
  if (narrower) flash("Grid made narrower: controls that no longer fit moved to the first free spot.");
};
$("gridRows").onchange = () => {
  const n = +$("gridRows").value;
  model.rows = n >= 4 && n <= MAX_ROWS ? n : 0;
  commit();
};

let devTimer;
for (const id of ["rName", "rDev", "rDevName", "rIp", "rPort"]) {
  $(id).addEventListener("input", () => {
    checkDevice();
    const d = num($("rDev").value);
    model.name = $("rName").value;
    model.deviceInstance = Number.isInteger(d) && d >= 0 && d < MAX_INSTANCE ? d : null;
    model.deviceName = $("rDevName").value;
    model.deviceIp = $("rIp").value.trim();
    const p = num($("rPort").value);
    model.devicePort = Number.isInteger(p) && p > 0 && p < 65536 ? p : 47808;
    // Typing is one undo step, not one per key.
    clearTimeout(devTimer);
    devTimer = setTimeout(() => commit(), 400);
    render();
  });
}

// ---------------------------------------------------------------- add control

$("dpType").innerHTML = TYPES.map(([t, n]) => `<option value="${t}">${t} — ${esc(n)}</option>`).join("");
$("addBtn").onclick = () => {
  if (model.widgets.length >= MAX_ROWS * gridCols()) return;
  $("dpType").value = "2"; $("dpInst").value = ""; $("dpName").value = ""; $("dpErr").textContent = "";
  $("dlgPoint").showModal();
  $("dpInst").focus();
};
$("dpNext").addEventListener("click", (e) => {
  const inst = num($("dpInst").value);
  if (!(Number.isInteger(inst) && inst >= 0 && inst < MAX_INSTANCE)) {
    e.preventDefault();
    $("dpErr").textContent = "Enter the object instance (0 to 4194302).";
    return;
  }
  const type = Number($("dpType").value);
  const label = $("dpName").value.trim() || `${typeName(type)} ${inst}`;
  setTimeout(() => chooseKind(type, inst, label), 0);
});

const ICONS = {
  READOUT: '<rect x="4" y="8" width="32" height="24" rx="5" fill="none" stroke="currentColor" stroke-width="2"/><text x="20" y="25" font-size="11" text-anchor="middle" fill="currentColor" font-weight="700">72.4</text>',
  INDICATOR: '<circle cx="20" cy="20" r="11" fill="#66BB6A" opacity=".3"/><circle cx="20" cy="20" r="7" fill="#66BB6A"/>',
  SETPOINT: '<rect x="3" y="13" width="10" height="14" rx="2" fill="none" stroke="currentColor" stroke-width="1.6"/><rect x="27" y="13" width="10" height="14" rx="2" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M5.5 20h5M29.5 20h5M32 17.5v5" stroke="currentColor" stroke-width="1.6"/><text x="20" y="24.5" font-size="11" text-anchor="middle" fill="currentColor" font-weight="700">72</text>',
  TOGGLE: '<rect x="6" y="13" width="28" height="14" rx="7" fill="#5AA9F0"/><circle cx="27" cy="20" r="5" fill="#fff"/>',
  BUTTON: '<rect x="5" y="11" width="30" height="18" rx="6" fill="#5AA9F0"/><circle cx="20" cy="20" r="3" fill="#04263F"/>',
  MULTISTATE: '<rect x="4" y="9" width="32" height="6" rx="2" fill="#5AA9F0"/><rect x="4" y="17" width="32" height="6" rx="2" fill="none" stroke="currentColor"/><rect x="4" y="25" width="32" height="6" rx="2" fill="none" stroke="currentColor"/>',
  RELEASE: '<path d="M12 22a9 9 0 1 0 3-8" fill="none" stroke="#FFB74D" stroke-width="2.4"/><path d="M10 9v6h6" fill="none" stroke="#FFB74D" stroke-width="2.4"/>',
  CONNECTION: '<path d="M8 17a17 17 0 0 1 24 0M12 21.5a11 11 0 0 1 16 0" fill="none" stroke="#66BB6A" stroke-width="2.4" stroke-linecap="round"/><circle cx="20" cy="27" r="3.4" fill="#66BB6A"/>',
};
function suggested(type) {
  if (isInput(type)) return isBinary(type) ? "INDICATOR" : "READOUT";
  if (isBinary(type)) return "TOGGLE";
  if (isMulti(type)) return "MULTISTATE";
  return "SETPOINT";
}
function chooseKind(type, inst, label) {
  const sug = suggested(type);
  $("kindList").innerHTML = Object.keys(KINDS).filter((k) => k !== "CONNECTION").map((k) =>
    `<li><button value="${k}"><svg viewBox="0 0 40 40">${ICONS[k]}</svg><span>${esc(KINDS[k])}</span>${k === sug ? '<span class="sug">Suggested</span>' : ""}</button></li>`).join("");
  $("dlgKind").onclose = () => {
    const k = $("dlgKind").returnValue;
    if (!KINDS[k]) return;
    const w = newWidget(k, type, inst, label);
    if (isInput(type) && (k === "SETPOINT" || k === "TOGGLE" || k === "BUTTON" || k === "MULTISTATE")) {
      setTimeout(() => setCtlMsg("Heads-up: inputs are read-only on most devices, so this control may not be able to write."), 0);
    }
    const s = freeSlot(model.widgets, w.gw, w.gh);
    w.gx = s[0]; w.gy = s[1];
    model.widgets.push(w);
    selected = w.id;
    commit();
  };
  $("dlgKind").returnValue = "";
  $("dlgKind").showModal();
}

// ---------------------------------------------------------------- parts palette (layouts B and F)
// Drag a part onto the phone (or click it) to place a control. It starts on a common
// object type; the settings open with the cursor in Object instance.

const PARTS = [["READOUT", "Readout"], ["SETPOINT", "Setpoint"], ["TOGGLE", "On / off"], ["MULTISTATE", "Multi-state"],
  ["INDICATOR", "Status light"], ["BUTTON", "Button"], ["RELEASE", "Release"], ["CONNECTION", "Connection"]];
const PART_TYPE = { READOUT: 0, INDICATOR: 3, SETPOINT: 2, TOGGLE: 5, BUTTON: 5, MULTISTATE: 19, RELEASE: 2, CONNECTION: 8 };

function addPart(kind, at) {
  if (model.widgets.length >= MAX_ROWS * gridCols()) return;
  const sel = model.widgets.find((x) => x.id === selected);
  let type = PART_TYPE[kind], inst, label = "", copied = false;
  // Release goes with the control you had selected (it hands that point back to auto).
  if (kind === "CONNECTION") {
    inst = model.deviceInstance ?? 0;
  } else if (kind === "RELEASE" && sel && !["READOUT", "INDICATOR", "RELEASE", "CONNECTION"].includes(sel.kind)) {
    type = sel.objectType; inst = sel.objectInstance; label = sel.label; copied = true;
  } else {
    const used = new Set(model.widgets.filter((x) => x.objectType === type).map((x) => x.objectInstance));
    inst = 1; while (used.has(inst)) inst++;
  }
  const w = newWidget(kind, type, inst, label);
  let spot = null;
  if (at) {
    for (const gw of [w.gw, minWidth(w)]) {
      const x = Math.max(0, Math.min(gridCols() - gw, at[0]));
      if (fits(x, at[1], gw, 1, null)) { spot = [x, at[1]]; w.gw = gw; break; }
    }
    if (!spot) { flash("No room there. Drop it on an empty spot."); return; }
  } else spot = freeSlot(model.widgets, w.gw, w.gh);
  [w.gx, w.gy] = spot;
  model.widgets.push(w);
  selected = w.id;
  inspTab = "point";
  focusInst = !copied;
  setCtlMsg(copied ? `Releases ${label || `${typeName(type)} ${inst}`}, the control you had selected.`
 : "");
  commit();
  $("grid").querySelector(`.tile[data-id="${w.id}"]`)?.scrollIntoView({ block: "nearest" });
}

(function wireParts() {
  const box = $("parts");
  if (!box) return;
  const DOCK = { "Multi-state": "Multi", "Status light": "Light", "On / off": "On/off" };
  box.innerHTML = PARTS.map(([k, n]) => `<button type="button" class="part" data-part="${k}" title="${esc(KINDS[k])}">
    <svg viewBox="0 0 40 40" aria-hidden="true">${ICONS[k]}</svg><span>${LAYOUT === "b3" ? DOCK[n] || n : n}</span></button>`).join("");
  let pd = null;
  const clearCells = () => $("grid").querySelectorAll(".cell").forEach((c) => c.classList.remove("drop", "nodrop"));
  box.addEventListener("pointerdown", (e) => {
    const b = e.target.closest("[data-part]");
    if (!b || e.button > 0) return;
    e.preventDefault();
    if (mode !== "edit") setMode("edit");
    pd = { kind: b.dataset.part, name: b.textContent.trim(), sx: e.clientX, sy: e.clientY, moved: false, ghost: null, target: null };
    try { b.setPointerCapture(e.pointerId); } catch {}
  });
  box.addEventListener("pointermove", (e) => {
    if (!pd) return;
    if (!pd.moved && Math.hypot(e.clientX - pd.sx, e.clientY - pd.sy) < 6) return;
    if (!pd.moved) {
      pd.moved = true;
      pd.ghost = document.createElement("div");
      pd.ghost.className = "ghost";
      pd.ghost.textContent = pd.name;
      document.body.appendChild(pd.ghost);
    }
    pd.ghost.style.left = e.clientX + 8 + "px"; pd.ghost.style.top = e.clientY + 8 + "px";
    const g = $("grid").getBoundingClientRect();
    const cells = $("grid").querySelectorAll(".cell");
    const rows = cells.length / gridCols();
    const rowH = g.height / Math.max(1, rows), colW = g.width / gridCols();
    clearCells();
    pd.target = null;
    if (e.clientX < g.left - 20 || e.clientX > g.right + 20 || e.clientY < g.top - 20 || e.clientY > g.bottom + rowH) return;
    const gw = pd.kind === "MULTISTATE" ? 4 : 2;
    const tx = Math.max(0, Math.min(gridCols() - gw, Math.floor((e.clientX - g.left) / colW)));
    const ty = Math.max(0, Math.min(rows - 1, Math.floor((e.clientY - g.top) / rowH)));
    const okW = fits(tx, ty, gw, 1, null) ? gw : fits(Math.min(tx, gridCols() - 2), ty, 2, 1, null) ? 2 : 0;
    const x0 = okW === 2 && gw === 4 ? Math.min(tx, gridCols() - 2) : tx;
    pd.target = [x0, ty, !!okW];
    for (const c of cells) {
      const cx = +c.dataset.x, cy = +c.dataset.y;
      const inside = cy === ty && cx >= x0 && cx < x0 + (okW || gw);
      c.classList.toggle("drop", inside && !!okW);
      c.classList.toggle("nodrop", inside && !okW);
    }
  });
  const end = (cancel) => {
    if (!pd) return;
    const d = pd; pd = null;
    d.ghost?.remove(); clearCells();
    if (cancel) return;
    if (!d.moved) addPart(d.kind, null);
    else if (d.target && d.target[2]) addPart(d.kind, d.target);
    else if (d.target) flash("No room there. Drop it on an empty spot.");
  };
  box.addEventListener("pointerup", () => end(false));
  box.addEventListener("pointercancel", () => end(true));
})();

// Layout B: the code lives in a dialog opened from the top strip.
if ($("stripGet")) {
  if ($("leftGet")) $("leftGet").onclick = () => $("stripGet").click();
  // F: the left column fills exactly the visible space below its top, so the code button sits at the bottom left.
  const lc = document.querySelector(".work-f .leftcol");
  if (lc) {
    const fit = () => {
      if (getComputedStyle(lc).position !== "sticky") { lc.style.height = ""; return; }
      lc.style.height = Math.max(420, innerHeight - Math.max(lc.getBoundingClientRect().top, 64) - 12) + "px";
    };
    addEventListener("scroll", fit, { passive: true }); addEventListener("resize", fit); fit();
  }
  $("stripGet").onclick = async () => {
    // B/B3 show the code in a dialog; F shows it in the inspector (nothing selected).
    if ($("dlgCode")) $("dlgCode").showModal();
    else { selected = null; render(); $("remotePanel")?.scrollIntoView({ block: "nearest" }); }
    if (!lastCode) { if (isSaved()) await getCode(); else saveRemote(); }
    else if (JSON.stringify(toLayoutJson()) !== lastCode.savedJson) await saveChanges();
  };
  if ($("dlgCodeClose")) $("dlgCodeClose").onclick = () => $("dlgCode").close();
  if ($("openCodes")) $("openCodes").onclick = () => $("dlgCode").showModal();
}

// ---------------------------------------------------------------- control settings

let ctlMsg = "";
let inspTab = "point";      // layout F: which inspector tab is open
let moreOpen = false;       // layout B: "Size and position" unfolded
let focusInst = false;      // put the cursor in Object instance after a part is dropped
function setCtlMsg(t) { ctlMsg = t; const el = $("ctlMsg"); if (el) el.textContent = t; }

function renderControlPanel() {
  const w = model.widgets.find((x) => x.id === selected);
  const body = $("ctlBody");
  if (!w || mode !== "edit") {
    $("ctlTitle").textContent = LAYOUT === "f" ? "Inspector" : `Controls (${model.widgets.length})`;
    if (body.dataset.for !== "none") {
      body.dataset.for = "none";
      body.innerHTML = LAYOUT === "classic"
        ? `<p class="empty-sel">Tap <b>Add Control</b> on the phone to place a control, or tap a control to change it. Drag controls to move them. Keys: arrows move the selected control, <span class="kbd">Del</span> removes it, <span class="kbd">Ctrl+Z</span> undoes.</p>`
        : `<p class="empty-sel">Drag a part from the left onto the phone, or tap a control on the phone to change it. Its settings open ${LAYOUT === "b" ? "right beside it" : LAYOUT === "b3" ? "in a toolbar right above it" : "here"}.</p>
           <p class="empty-sel">Keys: arrows move the selected control, <span class="kbd">Del</span> removes it, <span class="kbd">Ctrl+Z</span> undoes.</p>`;
    }
    return;
  }
  $("ctlTitle").innerHTML = `${LAYOUT === "f" ? `<svg class="tic" viewBox="0 0 40 40" aria-hidden="true">${ICONS[w.kind]}</svg>` : ""}<span class="tname">${esc(w.label || `${typeName(w.objectType)} ${w.objectInstance}`)}</span> <small class="kindtag">${esc(KIND_SHORT[w.kind])}</small>${LAYOUT === "f" ? ` <small class="kindtag mono">${esc(TYPE_SHORT[w.objectType] || w.objectType)} ${w.objectInstance}</small>` : ""}`;
  // Rebuilding the form while someone types in it would steal the cursor.
  if (body.dataset.for === w.id && body.contains(document.activeElement)) { refreshSwatches(w); return; }
  body.dataset.for = w.id;
  const opt = (list, cur) => list.map(([v, n]) => `<option value="${v}"${String(v) === String(cur) ? " selected" : ""}>${esc(n)}</option>`).join("");
  const writes = !(w.kind === "READOUT" || w.kind === "INDICATOR" || w.kind === "CONNECTION");
  const conn = w.kind === "CONNECTION";
  const widths = []; for (let i = minWidth(w); i <= gridCols(); i++) widths.push([i, String(i)]);
  const rowsOpt = []; for (let i = 1; i <= shownRows(); i++) rowsOpt.push([i - 1, String(i)]);
  const cols = []; for (let i = 0; i <= gridCols() - w.gw; i++) cols.push([i, String(i + 1)]);
  const sizeHtml = sizeEditor(w);
  const tabs = LAYOUT === "f" ? `<div class="seg tabs" role="tablist">${[["point", "Point"], ["look", "Look"], ["size", "Size"]].map(([v, n]) =>
    `<button type="button" role="tab" data-tab="${v}" class="${inspTab === v ? "on" : ""}">${n}</button>`).join("")}</div>` : "";
  body.dataset.tab = LAYOUT === "f" ? inspTab : "";
  body.innerHTML = `${tabs}
    <div class="sec" data-sec="point">${LAYOUT === "f" ? `<h3 class="sech">Point</h3>` : ""}
    <div class="row">
      <label class="f">Control type<select data-k="kind">${opt(Object.keys(KINDS).map((k) => [k, KIND_SHORT[k]]), w.kind)}</select></label>
      <label class="f">${LAYOUT === "classic" ? "Rename control" : "Name of control"}<input type="text" data-k="label" maxlength="40" value="${esc(w.label)}"></label>
    </div>
    ${conn ? `<p class="help">Green while the phone gets answers from Device ID <b>${model.deviceInstance ?? "(not set)"}</b>, red when it stops answering. Needs Easy BACnet 1.6.0 or newer on the phone.</p>` : `<div class="row">
      <label class="f">Object type<select data-k="objectType" data-num>${opt(TYPES.map(([t, n]) => [t, `${TYPE_SHORT[t]} — ${n}`]), w.objectType)}</select></label>
      <label class="f">Object instance<input type="number" data-k="objectInstance" data-num min="0" max="4194302" value="${w.objectInstance}"></label>
      ${LAYOUT === "f" && writes ? `<label class="f" title="The app writes at priority 8 unless you change it. Use the priority your site's control sequence expects.">Write priority<select data-k="priority" data-num>${opt(Array.from({ length: 16 }, (_, i) => [i + 1, String(i + 1)]), w.priority)}</select></label>` : ""}
    </div>`}
    ${LAYOUT === "f" ? "" : LAYOUT === "classic" ? `<div class="row">
      <label class="f">Width<select data-k="gw" data-num>${opt(widths, w.gw)}</select></label>
      <label class="f">Height<select data-k="gh" data-num>${opt([[1, "1"], [2, "2"], [3, "3"]], w.gh)}</select></label>
      ${writes ? `<label class="f">Write priority<select data-k="priority" data-num>${opt(Array.from({ length: 16 }, (_, i) => [i + 1, String(i + 1)]), w.priority)}</select></label>` : ""}
    </div>` : writes ? `<div class="row"><label class="f">Write priority<select data-k="priority" data-num>${opt(Array.from({ length: 16 }, (_, i) => [i + 1, String(i + 1)]), w.priority)}</select></label></div>` : ""}
    ${w.kind === "SETPOINT" ? `<div class="row">
      <label class="chk"><input type="checkbox" data-k="stepButtons"${w.stepButtons !== false ? " checked" : ""}> Show &minus; and + buttons</label>
      ${w.stepButtons !== false ? `<label class="f">Step size<input type="number" data-k="step" data-num step="any" min="0" value="${plain(w.step)}"></label>` : ""}
    </div>
    ${w.stepButtons === false ? `<p class="help">Without buttons, tapping the value on the phone opens a box to type the new value.</p>` : ""}` : ""}
    ${w.kind === "TOGGLE" ? `<div class="row">
      <label class="f">Value sent for ON<input type="number" data-k="onValue" data-num step="1" value="${w.onValue}"></label>
      <label class="f">Value sent for OFF<input type="number" data-k="offValue" data-num step="1" value="${w.offValue}"></label>
    </div>
    <p class="help">Most devices use 1 for On and 0 for Off. Only change these if the device's points list says so.</p>` : ""}
    ${w.kind === "BUTTON" ? `<div class="row"><label class="f">Value to send<input type="number" data-k="buttonValue" data-num step="any" value="${plain(w.buttonValue)}"></label></div>` : ""}
    ${w.kind === "MULTISTATE" ? statesEditor(w) : ""}
    </div>
    <div class="sec" data-sec="look">${LAYOUT === "f" ? `<h3 class="sech">Look</h3>` : ""}
    ${w.kind === "INDICATOR" || conn ? `<div class="row">
      <label class="f">Indicator style<select data-k="indicatorStyle">${opt(IND_STYLES, w.indicatorStyle)}</select></label>
      ${conn ? "" : `<label class="f">On at / above<input type="number" data-k="onThreshold" data-num step="any" value="${plain(w.onThreshold)}"></label>`}
    </div>
    <div class="row"><div class="f"><span class="help" style="margin:0">${conn ? "Connected colour" : "On colour"}</span><div class="swatches" data-sw="onColor"></div></div>
      <div class="f"><span class="help" style="margin:0">${conn ? "No connection colour" : "Off colour"}</span><div class="swatches" data-sw="offColor"></div></div></div>` : ""}
    <div class="row" style="grid-template-columns:1fr"><div class="f"><span class="help" style="margin:0">Colour</span><div class="swatches" data-sw="accent"></div></div></div>
    ${VALUE_KINDS.includes(w.kind) ? `<div class="row" style="grid-template-columns:1fr"><div class="f"><span class="help" style="margin:0">Value colour</span><div class="swatches" data-sw="valueColor"></div></div></div>` : ""}
    <div class="row">
      <div class="f"><span class="help" style="margin:0">Card style</span><div class="seg" data-seg="style">${STYLES.map(([v, n]) => `<button type="button" data-v="${v}" class="${w.style === v ? "on" : ""}">${n}</button>`).join("")}</div></div>
      <label class="chk"><input type="checkbox" data-k="bigValue"${w.bigValue ? " checked" : ""}> Large value text</label>
    </div>
    </div>
    ${LAYOUT === "classic" ? "" : LAYOUT === "f" ? `<div class="sec" data-sec="size"><h3 class="sech">Size and position</h3>${sizeHtml}</div>`
      : `<details class="adv more" id="moreBox"${moreOpen ? " open" : ""}><summary>Size and position</summary>${sizeHtml}</details>`}
    <div class="btns" style="margin-top:.4rem">
      ${LAYOUT === "classic" ? `<button class="btn" data-mv="-1,0" title="Move left">&larr;</button><button class="btn" data-mv="0,-1" title="Move up">&uarr;</button>
      <button class="btn" data-mv="0,1" title="Move down">&darr;</button><button class="btn" data-mv="1,0" title="Move right">&rarr;</button>` : ""}
      <button class="btn" id="dupBtn">Duplicate</button>
      <button class="btn danger" id="delBtn">Delete control</button>
      ${LAYOUT === "classic" ? "" : `<button class="btn" id="doneBtn" style="margin-left:auto">${LAYOUT === "b3" ? "Close" : "Done"}</button>`}
    </div>
    <p class="msg" id="ctlMsg">${esc(ctlMsg)}</p>`;
  ctlMsg = "";
  refreshSwatches(w);
  body.querySelectorAll("[data-tab]").forEach((b) => b.onclick = () => { inspTab = b.dataset.tab; body.dataset.for = ""; render(); });
  if ($("moreBox")) $("moreBox").ontoggle = () => { moreOpen = $("moreBox").open; placePopover(); };
  if ($("doneBtn")) $("doneBtn").onclick = () => { if (LAYOUT === "b3") drawerOpen = false; else selected = null; render(); };
  if (focusInst && LAYOUT !== "b3") { focusInst = false; const el = body.querySelector('[data-k="objectInstance"]'); if (el) { el.focus(); el.select(); } }

  let typing;
  body.querySelectorAll("[data-k]").forEach((el) => {
    const ev = el.tagName === "SELECT" || el.type === "checkbox" ? "change" : "input";
    el.addEventListener(ev, () => {
      const k = el.dataset.k;
      let v = el.type === "checkbox" ? el.checked : el.value;
      if (el.dataset.num !== undefined) {
        v = num(el.value);
        if (v === null && el.dataset.opt === undefined) { el.classList.add("bad"); return; }
        if (k === "objectInstance" && !(Number.isInteger(v) && v >= 0 && v < MAX_INSTANCE)) { el.classList.add("bad"); return; }
        if (k === "step" && !(v > 0)) { el.classList.add("bad"); return; }
      }
      el.classList.remove("bad");
      if (k === "gw" || k === "gh" || k === "gx" || k === "gy") {
        const nw = k === "gw" ? v : w.gw, nh = k === "gh" ? v : w.gh;
        const x = k === "gx" ? v : Math.min(w.gx, gridCols() - nw), y = k === "gy" ? v : w.gy;
        if (!fits(x, y, nw, nh, w.id)) {
          setCtlMsg(k === "gx" || k === "gy" ? "Another control is in that spot." : "No room at that size. Move the control first.");
          el.value = w[k]; return;
        }
        w.gx = x; w.gy = y; w.gw = nw; w.gh = nh; setCtlMsg("");
        body.dataset.for = ""; commit(); return;
      }
      if (k === "kind") {
        w.kind = v;
        if (v === "CONNECTION") { w.objectType = 8; w.objectInstance = model.deviceInstance ?? 0; }
        if (v === "MULTISTATE" && !w.states.length) w.states = ["State 1", "State 2", "State 3"];
        if (w.gw < minWidth(w)) {
          const x = Math.min(w.gx, gridCols() - 2);
          if (fits(x, w.gy, 2, w.gh, w.id)) { w.gx = x; w.gw = 2; }
        }
        body.dataset.for = ""; commit(); return;
      }
      w[k] = v;
      // Text edits are one undo step after a pause.
      if (ev === "input") { clearTimeout(typing); typing = setTimeout(() => commit(), 500); render(); }
      else commit();
    });
  });
  wireStates(w, body);
  body.querySelectorAll("[data-seg] button").forEach((b) => b.onclick = () => { w.style = b.dataset.v; body.dataset.for = ""; commit(); });
  body.querySelectorAll("[data-mv]").forEach((b) => b.onclick = () => { const [dx, dy] = b.dataset.mv.split(",").map(Number); move(w, dx, dy); });
  body.querySelectorAll("[data-sz]").forEach((b) => b.onclick = () => {
    const k = b.dataset.sz, n = +b.dataset.v;
    const nw = k === "gw" ? n : w.gw, nh = k === "gh" ? n : w.gh, x = Math.min(w.gx, gridCols() - nw);
    if (!fits(x, w.gy, nw, nh, w.id)) { setCtlMsg("No room at that size. Move the control first."); render(); return; }
    w.gx = x; w.gw = nw; w.gh = nh; setCtlMsg(""); body.dataset.for = ""; commit();
  });
  body.querySelectorAll("[data-mx]").forEach((b) => b.onclick = () => {
    const x = Math.min(+b.dataset.mx, gridCols() - w.gw), y = +b.dataset.my;
    if (!fits(x, y, w.gw, w.gh, w.id)) { setCtlMsg("Another control is in that spot."); render(); return; }
    w.gx = x; w.gy = y; setCtlMsg(""); body.dataset.for = ""; commit();
  });
  $("delBtn").onclick = () => removeWidget(w);
  $("dupBtn").onclick = () => {
    const c = JSON.parse(JSON.stringify(w)); c.id = uuid();
    const s = freeSlot(model.widgets, c.gw, c.gh); c.gx = s[0]; c.gy = s[1];
    model.widgets.push(c); selected = c.id; commit();
  };
}

// ---------------------------------------------------------------- multi-state names
// The device reports 1, 2, 3...; each row names one of those numbers. Rows, not a text box.
const MAX_STATES = 32;
const STATE_PRESETS = [
  ["Occupied", "Unoccupied", "Standby"],
  ["Off", "On"],
  ["Off", "On", "Auto"],
  ["Auto", "Low", "Medium", "High"],
  ["Off", "Low", "Medium", "High"],
  ["Heat", "Cool", "Auto"],
  ["Auto", "Heat", "Cool", "Fan only", "Off"],
];
/** Size and position: width/height as buttons, and a map of the remote to click a new spot. */
function sizeEditor(w) {
  const C = gridCols(), R = shownRows();
  const seg = (k, max, label) => `<div class="szrow"><span class="szl">${label}</span><div class="seg szseg" role="group" aria-label="${label}">${
    Array.from({ length: max }, (_, i) => i + 1).map((n) => {
      const nw = k === "gw" ? n : w.gw, nh = k === "gh" ? n : w.gh;
      const ok = (k !== "gw" || n >= minWidth(w)) && fits(Math.min(w.gx, C - nw), w.gy, nw, nh, w.id);
      return `<button type="button" data-sz="${k}" data-v="${n}" class="${w[k] === n ? "on" : ""}"${ok || w[k] === n ? "" : " disabled"}>${n}</button>`;
    }).join("")}</div><span class="szu">${k === "gw" ? `of ${C} across` : n1(w.gh, "row")}</span></div>`;
  let cells = "";
  for (let y = 0; y < R; y++) for (let x = 0; x < C; x++) {
    const me = x >= w.gx && x < w.gx + w.gw && y >= w.gy && y < w.gy + w.gh;
    const other = !me && model.widgets.some((o) => o.id !== w.id && x >= o.gx && x < o.gx + o.gw && y >= o.gy && y < o.gy + o.gh);
    const can = !me && !other && fits(Math.min(x, C - w.gw), y, w.gw, w.gh, w.id);
    cells += `<button type="button" class="mc${me ? " me" : other ? " oc" : can ? " free" : ""}" data-mx="${x}" data-my="${y}"${can ? "" : " tabindex=\"-1\""} title="${me ? "This control" : other ? "Another control" : `Column ${x + 1}, row ${y + 1}`}"></button>`;
  }
  return `${seg("gw", C, "Width")}${seg("gh", 3, "Height")}
    <div class="szrow top"><span class="szl">Position</span>
      <div class="mmwrap"><div class="minimap" style="--mc:${C}">${cells}</div>
        <span class="szu">Column ${w.gx + 1}, row ${w.gy + 1}. Click a free spot to move it.</span></div>
      <div class="dpad"><span></span><button type="button" data-mv="0,-1" title="Move up">&uarr;</button><span></span>
        <button type="button" data-mv="-1,0" title="Move left">&larr;</button><span></span><button type="button" data-mv="1,0" title="Move right">&rarr;</button>
        <span></span><button type="button" data-mv="0,1" title="Move down">&darr;</button><span></span></div>
    </div>`;
}
const n1 = (n, word) => `${n} ${word}${n === 1 ? "" : "s"} tall`;

function statesEditor(w) {
  const n = w.states.length;
  const rows = w.states.map((name, i) => `<div class="st">
      <span class="stn" title="The device reports ${i + 1}">${i + 1}</span>
      <input type="text" data-st="${i}" maxlength="40" value="${esc(name)}" placeholder="Name for ${i + 1}" aria-label="Name shown when the device reports ${i + 1}">
      <span class="stb">
        <button type="button" data-stmv="${i},-1" title="Move this name up" aria-label="Move up"${i === 0 ? " disabled" : ""}>&uarr;</button>
        <button type="button" data-stmv="${i},1" title="Move this name down" aria-label="Move down"${i === n - 1 ? " disabled" : ""}>&darr;</button>
        <button type="button" class="x" data-stdel="${i}" title="Remove this state" aria-label="Remove"${n <= 1 ? " disabled" : ""}>&times;</button>
      </span></div>`).join("");
  return `<div class="f states" style="margin-bottom:.7rem">
    <span class="lbl">States</span>
    <p class="help" style="margin:.1rem 0 .2rem">The device reports a number. Give each number the name people should see on the phone, like <b>Occupied</b> instead of <b>1</b>. Check the numbers against the device's points list.</p>
    <div class="sthead"><span>Number</span><span>Name on the phone</span><span></span></div>
    ${rows}
    ${LAYOUT === "f" ? `<div class="stfoot">` : ""}<button type="button" class="btn" id="stAdd"${n >= MAX_STATES ? " disabled" : ""}>+ Add state ${n + 1}</button>
    ${LAYOUT === "f" ? `<select class="presel" data-stpresel aria-label="Quick fill the state names"><option value="">Quick fill the names&hellip;</option>${STATE_PRESETS.map((p, i) => `<option value="${i}">${esc(p.join(" / "))}</option>`).join("")}</select>`
      : `<div class="presets"><span class="help">Quick fill:</span>${STATE_PRESETS.map((p, i) => `<button type="button" data-stpre="${i}">${esc(p.join(" / "))}</button>`).join("")}</div>`}${LAYOUT === "f" ? "</div>" : ""}
  </div>`;
}
function wireStates(w, body) {
  if (w.kind !== "MULTISTATE") return;
  const rebuild = () => { body.dataset.for = ""; commit(); };
  let typing;
  body.querySelectorAll("[data-st]").forEach((el) => {
    const i = +el.dataset.st;
    el.addEventListener("input", () => { w.states[i] = el.value; clearTimeout(typing); typing = setTimeout(() => commit(), 500); render(); });
    el.addEventListener("change", () => { if (!el.value.trim()) { w.states[i] = `State ${i + 1}`; el.value = w.states[i]; } else w.states[i] = el.value.trim(); commit(); });
    el.addEventListener("keydown", (e) => {
      if (e.key !== "Enter") return;
      e.preventDefault();
      const next = body.querySelector(`[data-st="${i + 1}"]`);
      if (next) next.focus(); else body.querySelector("#stAdd")?.click();
    });
  });
  body.querySelectorAll("[data-stmv]").forEach((b) => b.onclick = () => {
    const [i, d] = b.dataset.stmv.split(",").map(Number), j = i + d;
    if (j < 0 || j >= w.states.length) return;
    [w.states[i], w.states[j]] = [w.states[j], w.states[i]];
    rebuild();
  });
  body.querySelectorAll("[data-stdel]").forEach((b) => b.onclick = () => {
    if (w.states.length <= 1) return;
    w.states.splice(+b.dataset.stdel, 1);
    rebuild();
  });
  const add = body.querySelector("#stAdd");
  if (add) add.onclick = () => {
    if (w.states.length >= MAX_STATES) return;
    w.states.push(`State ${w.states.length + 1}`);
    const at = w.states.length - 1;
    rebuild();
    const el = $("ctlBody").querySelector(`[data-st="${at}"]`);
    if (el) { el.focus(); el.select(); }
  };
  body.querySelectorAll("[data-stpre]").forEach((b) => b.onclick = () => { w.states = STATE_PRESETS[+b.dataset.stpre].slice(); rebuild(); });
  const pre = body.querySelector("[data-stpresel]");
  if (pre) pre.onchange = () => { if (pre.value !== "") { w.states = STATE_PRESETS[+pre.value].slice(); rebuild(); } };
}

function refreshSwatches(w) {
  $("ctlBody").querySelectorAll("[data-sw]").forEach((box) => {
    const key = box.dataset.sw;
    const isVal = key === "valueColor";
    const list = isVal ? [["DEFAULT", "Normal"], ...LAMP_COLORS] : key === "accent" ? ACCENTS : LAMP_COLORS;
    const cur = isVal ? (w.valueColor || "DEFAULT") : w[key];
    box.innerHTML = list.map(([v, n]) =>
      `<button type="button" class="sw${cur === v ? " on" : ""}" data-v="${v}" title="${esc(n)}" aria-label="${esc(n)}"
        style="background:${v === "DEFAULT" ? (isVal ? "#ECEFF1" : "linear-gradient(135deg,#5AA9F0 50%,#0B5CAD 50%)") : `var(--a-${v})`}"></button>`).join("");
    box.querySelectorAll("button").forEach((b) => b.onclick = () => {
      w[key] = isVal && b.dataset.v === "DEFAULT" ? "" : b.dataset.v; commit(); });
  });
}
// Swatch colours come from the phone's palette variables.
for (const [k, v] of Object.entries({ BLUE: "#5AA9F0", GREEN: "#66BB6A", AMBER: "#FFB74D", RED: "#EF5350", PURPLE: "#AB47BC",
  TEAL: "#26A69A", ORANGE: "#FF7043", PINK: "#EC407A", SLATE: "#90A4AE" })) document.documentElement.style.setProperty("--a-" + k, v);

// ---------------------------------------------------------------- remote code

function readyProblem() {
  if (!model.name.trim()) { $("rName").focus(); return "Enter a Remote Name first."; }
  if (model.deviceInstance == null) return LAYOUT === "classic" ? "Enter the Device ID first (step 1)." : (LAYOUT === "b" || LAYOUT === "b3" ? "Enter the Device ID first (top of the page)." : "Enter the Device ID first (top bar).");
  if (!ipOk(model.deviceIp)) return "The IP address isn't valid. Fix it or leave it blank.";
  if (!model.widgets.length) return "Add at least one control first.";
  return null;
}

async function api(method, path, body, headers = {}) {
  let r;
  try {
    r = await fetch(API + path, { method, headers: { "Content-Type": "application/json", ...headers },
      body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new Error("Couldn't reach the Easy BACnet server. Check your internet connection and try again.");
  }
  let j = {}; try { j = await r.json(); } catch {}
  if (!r.ok) { const e = new Error(j.error || "The server said no (" + r.status + "). Try again."); e.status = r.status; throw e; }
  return j;
}

const fmtDate = (ms) => new Date(ms).toLocaleDateString([], { year: "numeric", month: "long", day: "numeric" });
function savedCodes() { try { return JSON.parse(localStorage.getItem(CODES_KEY) || "[]"); } catch { return []; } }
function storeCode(rec) {
  const list = savedCodes().filter((c) => c.code !== rec.code && c.expires > Date.now());
  list.unshift(rec);
  // Pictures are big: keep them only in the newest few, so the list still fits in the browser's storage.
  list.forEach((c, i) => { if (i >= 3 && c.layout && c.layout.background) { delete c.layout.background; c.bgDropped = true; } });
  try { localStorage.setItem(CODES_KEY, JSON.stringify(list.slice(0, 30))); } catch {}
  renderRecent();
}
function dropCode(code) {
  try { localStorage.setItem(CODES_KEY, JSON.stringify(savedCodes().filter((c) => c.code !== code))); } catch {}
  renderRecent();
}

let busy = false;
function setCodeMsg(text, kind = "") { $("codeMsg").textContent = text; $("codeMsg").className = "msg " + kind; }

async function getCode() {
  const p = readyProblem();
  if (p) { setCodeMsg(p, "err"); return; }
  if (!isSaved()) { setCodeMsg("Save the remote first, then get the code.", "err"); render(); return; }
  busy = true; renderCodeArea(); setCodeMsg("Making your code…");
  try {
    const layout = toLayoutJson();
    const editKey = newEditKey();
    const writeHash = await sha256Hex(editKey);
    for (let i = 0; i < 4; i++) {
      const code = newRemoteCode();
      const keys = await deriveRemoteKeys(code);
      const blob = await sealRemote(layout, keys);
      try {
        const j = await api("POST", "/api/remotes", { id: keys.id, writeHash, blob, days: keepDays });
        lastCode = { code, editKey, expires: j.expires, days: keepDays, savedJson: JSON.stringify(layout), name: layout.name || "Custom Remote" };
        storeCode({ code, editKey, expires: j.expires, days: keepDays, name: lastCode.name, device: layout.deviceInstance, layout });
        setCodeMsg("");
        return;
      } catch (e) { if (e.status !== 409) throw e; }
    }
    throw new Error("Couldn't get a free code. Try again.");
  } catch (e) {
    setCodeMsg(e.message, "err");
  } finally { busy = false; renderCodeArea(); }
}

async function saveChanges() {
  const p = readyProblem();
  if (p) { setCodeMsg(p, "err"); return; }
  busy = true; renderCodeArea(); setCodeMsg("Saving…");
  try {
    const layout = toLayoutJson();
    const keys = await deriveRemoteKeys(lastCode.code);
    const days = lastCode.days || 30;
    const j = await api("PUT", "/api/remotes/" + keys.id, { blob: await sealRemote(layout, keys), days }, { "X-Share-Key": lastCode.editKey });
    lastCode = { ...lastCode, expires: j.expires, savedJson: JSON.stringify(layout), name: layout.name || "Custom Remote" };
    storeCode({ code: lastCode.code, editKey: lastCode.editKey, expires: j.expires, days, name: lastCode.name, device: layout.deviceInstance, layout });
    setCodeMsg("Saved. The same code now downloads the new version.", "ok");
  } catch (e) {
    if (e.status === 404) { dropCode(lastCode.code); lastCode = null; setCodeMsg("That code has expired or was deleted. Get a new code.", "err"); }
    else setCodeMsg(e.message, "err");
  } finally { busy = false; renderCodeArea(); }
}

async function deleteCode(rec) {
  if (!confirm(`Delete remote code ${formatRemoteCode(rec.code)} from the server? Phones that already downloaded it keep their copy.`)) return;
  try {
    const keys = await deriveRemoteKeys(rec.code);
    await api("DELETE", "/api/remotes/" + keys.id, undefined, { "X-Share-Key": rec.editKey });
    dropCode(rec.code);
    if (lastCode && lastCode.code === rec.code) lastCode = null;
    setCodeMsg("Deleted from the server.", "ok");
    render();
  } catch (e) { setCodeMsg(e.message, "err"); }
}

function renderCodeArea() {
  renderStripCode();
  const area = $("codeArea");
  if (!lastCode) {
    area.innerHTML = `<p class="help">Your remote is locked with the code before it leaves this page, so our server can't read it. Keep the code: anyone with it can download this remote until it expires.</p>
      <label class="f keepf">Keep the code alive for<select id="keepDays">${KEEP_DAYS.map((d) => `<option value="${d}"${d === keepDays ? " selected" : ""}>${d} days</option>`).join("")}</select></label>
      <div class="warnbox"><b>A code is a copy, not a live link.</b> The phone saves its own copy of the remote when the code is typed in. Changes you make here later do not show up on that phone by themselves.</div>
      <ol class="steps2">
        <li><button class="btn${isSaved() ? "" : " primary"}" id="saveRemote"${isSaved() || busy ? " disabled" : ""}>${isSaved() ? "&#10003; Saved" : "Save remote"}</button>
          <span>${isSaved() ? "This is the version the code will give out." : "Saves the remote exactly as it looks now."}</span></li>
        <li><button class="btn${isSaved() ? " primary" : ""}" id="getCode"${isSaved() && !busy ? "" : " disabled"}>Get remote code</button>
          <span>${isSaved() ? "Makes the code for the saved remote." : "Save first."}</span></li>
      </ol>`;
    $("saveRemote").onclick = saveRemote;
    $("keepDays").onchange = (e) => { keepDays = Number(e.target.value) || 30; };
    $("getCode").onclick = getCode;
    return;
  }
  const changed = JSON.stringify(toLayoutJson()) !== lastCode.savedJson;
  const pretty = formatRemoteCode(lastCode.code);
  area.innerHTML = `
    <div class="codeout">
      <p class="help" style="margin:0 0 .4rem">Your remote code is</p>
      <div class="code" id="codeText">${pretty}</div>
      <p class="exp">Kept on our server until <b>${fmtDate(lastCode.expires)}</b> (${lastCode.days || 30} days after the last save), then deleted.</p>
      <div class="btns" style="justify-content:center">
        <button class="btn" id="copyCode">Copy code</button>
        <button class="btn" id="copyMsg">Copy a message to send</button>
      </div>
    </div>
    <ol class="howto">
      <li>Open <b>Easy BACnet</b> on the phone and tap <b>Custom Remotes</b>.</li>
      <li>Tap the <b>&#8942;</b> menu, then <b>Get remote by code</b>.</li>
      <li>Type <b>${pretty}</b> and tap <b>Download</b>. The remote appears in My Remotes.</li>
    </ol>
    ${changed
      ? `<div class="warnbox strong"><b>Your changes are not in ${pretty} yet.</b> Nobody gets them until you tap <b>Save changes</b>. Phones that already downloaded this remote keep their old copy: download it again on each phone (Get remote by code, same code) to get the new version.</div>`
      : `<div class="warnbox"><b>Not a live remote.</b> Phones keep the version they downloaded. If you change the remote later, save the changes to this code and download it again on each phone.</div>`}
    <div class="btns" style="margin-top:.6rem">
      ${changed ? `<button class="btn primary" id="saveCode"${busy ? " disabled" : ""}>Save changes to ${pretty}</button>` : ""}
      <button class="btn" id="newCode"${busy ? " disabled" : ""}>Get a new code</button>
      <button class="btn danger" id="delCode"${busy ? " disabled" : ""}>Delete from server</button>
    </div>`;
  const copy = (t, what) => navigator.clipboard?.writeText(t).then(() => setCodeMsg(what + " copied.", "ok"), () => setCodeMsg("Couldn't copy. Select the code and copy it by hand.", "err"));
  $("copyCode").onclick = () => copy(pretty, "Code");
  $("copyMsg").onclick = () => copy(
    `Here's an Easy BACnet remote for ${model.deviceName.trim() || "device " + model.deviceInstance}. ` +
    `In the Easy BACnet app: Custom Remotes > menu > Get remote by code, then type ${pretty}. ` +
    `The code works until ${fmtDate(lastCode.expires)}. ` +
    `It downloads a copy: if the remote is changed later, download it again with the same code.`, "Message");
  if ($("saveCode")) $("saveCode").onclick = saveChanges;
  $("newCode").onclick = () => { lastCode = null; if (isSaved()) getCode(); else render(); };
  $("delCode").onclick = () => deleteCode(lastCode);
}

function renderRecent() {
  const list = savedCodes().filter((c) => c.expires > Date.now());
  $("recentWrap").hidden = !list.length;
  $("recent").innerHTML = list.map((c, i) => `<li><span><code>${formatRemoteCode(c.code)}</code> &middot; ${esc(c.name)}
      <span class="muted">(device ${esc(c.device)}, until ${fmtDate(c.expires)})</span></span>
      <span class="btns"><button class="btn" data-open="${i}">Open</button><button class="btn danger" data-del="${i}">Delete</button></span></li>`).join("");
  $("recent").querySelectorAll("[data-open]").forEach((b) => b.onclick = () => {
    const c = list[+b.dataset.open];
    try {
      load(fromLayoutJson(c.layout));
      lastCode = { code: c.code, editKey: c.editKey, expires: c.expires, days: c.days || 30, savedJson: JSON.stringify(toLayoutJson()), name: c.name };
      render();
      setCodeMsg(c.bgDropped
        ? "Opened. This browser no longer has this remote's background picture: choose it again before Save changes, or the code loses it."
        : "Opened. Change it and use Save changes to update the same code.", c.bgDropped ? "err" : "ok");
    } catch (e) { setCodeMsg(e.message, "err"); }
  });
  $("recent").querySelectorAll("[data-del]").forEach((b) => b.onclick = () => deleteCode(list[+b.dataset.del]));
}

// ---------------------------------------------------------------- files / templates

function load(m) {
  history.push(snapshot()); future = [];
  model = m; selected = null; sim = {}; lastCode = null;
  lastSnap = snapshot();
  try { localStorage.setItem(DRAFT_KEY, lastSnap); } catch {}
  fillDeviceForm();
  setMode("edit");
}

$("dlFile").onclick = () => {
  if (!model.widgets.length) { $("fileMsg").textContent = "Add a control first."; return; }
  const layout = toLayoutJson();
  if (layout.deviceInstance < 0) { $("fileMsg").textContent = "Enter the Device ID first: the app needs it to import the file."; return; }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(layout, null, 2)], { type: "application/json" }));
  a.download = (layout.name || "Custom Remote").replace(/[\\/:*?"<>|]+/g, "_") + ".ebremote";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  $("fileMsg").textContent = "";
};
$("openFile").onclick = () => $("fileIn").click();
$("fileIn").onchange = async () => {
  const f = $("fileIn").files[0];
  $("fileIn").value = "";
  if (!f) return;
  if (f.size > 1024 * 1024) { $("fileMsg").textContent = "That file is too big to be a remote."; return; }
  try {
    load(fromLayoutJson(JSON.parse(await f.text())));
    $("fileMsg").textContent = `Opened ${f.name}.`;
  } catch (e) { $("fileMsg").textContent = e instanceof SyntaxError ? "That file isn't an Easy BACnet remote." : e.message; }
};
$("newRemote").onclick = () => {
  if (model.widgets.length && !confirm("Start a new, empty remote? (Undo brings this one back.)")) return;
  load(blank());
};

// Starting points only: point numbers differ by manufacturer.
const T = (kind, type, inst, label, gx, gy, gw, extra = {}) => ({ ...newWidget(kind, type, inst, label), gx, gy, gw, ...extra });
const TEMPLATES = [
  { name: "Rooftop unit", desc: "Setpoints, occupancy, fan, temps", build: () => [
    T("SETPOINT", 2, 1, "Cooling setpoint", 0, 0, 2),
    T("SETPOINT", 2, 2, "Heating setpoint", 2, 0, 2),
    T("READOUT", 0, 1, "Space temp", 0, 1, 2, { style: "OUTLINED" }),
    T("READOUT", 0, 2, "Supply air temp", 2, 1, 2, { style: "OUTLINED" }),
    T("MULTISTATE", 19, 1, "Occupancy", 0, 2, 4, { states: ["Occupied", "Unoccupied", "Standby"] }),
    T("TOGGLE", 5, 1, "Unit on/off", 0, 3, 2, { style: "BOLD", accent: "GREEN" }),
    T("INDICATOR", 3, 1, "Supply fan", 2, 3, 2),
    T("RELEASE", 2, 1, "Cooling setpoint", 0, 4, 2),
    T("RELEASE", 5, 1, "Unit on/off", 2, 4, 2)] },
  { name: "VAV box", desc: "Zone temp, setpoint, damper, flow", build: () => [
    T("READOUT", 0, 1, "Zone temp", 0, 0, 2, { bigValue: true }),
    T("SETPOINT", 2, 1, "Zone setpoint", 2, 0, 2, { step: 0.5 }),
    T("READOUT", 0, 2, "Airflow", 0, 1, 2, { style: "OUTLINED" }),
    T("READOUT", 1, 1, "Damper position", 2, 1, 2, { style: "OUTLINED" }),
    T("MULTISTATE", 19, 1, "Occupancy", 0, 2, 4, { states: ["Occupied", "Unoccupied", "Standby"] }),
    T("RELEASE", 2, 1, "Zone setpoint", 0, 3, 4)] },
  { name: "Fan coil", desc: "Fan speed, setpoint, on/off", build: () => [
    T("READOUT", 0, 1, "Room temp", 0, 0, 2, { bigValue: true }),
    T("SETPOINT", 2, 1, "Setpoint", 2, 0, 2),
    T("MULTISTATE", 14, 1, "Fan speed", 0, 1, 4, { states: ["Auto", "Low", "Medium", "High"] }),
    T("TOGGLE", 4, 1, "Fan coil on/off", 0, 2, 2, { style: "BOLD" }),
    T("RELEASE", 4, 1, "Fan coil on/off", 2, 2, 2)] },
  { name: "Lighting zone", desc: "On/off, level, override", build: () => [
    T("TOGGLE", 4, 1, "Lights", 0, 0, 2, { style: "BOLD", accent: "AMBER", bigValue: true }),
    T("SETPOINT", 54, 1, "Level %", 2, 0, 2, { step: 10 }),
    T("BUTTON", 2, 1, "After-hours override", 0, 1, 2, { buttonValue: 1, accent: "TEAL" }),
    T("INDICATOR", 3, 1, "Occupancy sensor", 2, 1, 2),
    T("RELEASE", 4, 1, "Lights", 0, 2, 4)] },
  { name: "Pump / fan start-stop", desc: "Command, status, speed", build: () => [
    T("TOGGLE", 4, 1, "Start / stop", 0, 0, 2, { style: "BOLD", accent: "GREEN", bigValue: true }),
    T("INDICATOR", 3, 1, "Run status", 2, 0, 2, { indicatorStyle: "PILL" }),
    T("SETPOINT", 1, 1, "Speed %", 0, 1, 2, { step: 5 }),
    T("INDICATOR", 3, 2, "Fault", 2, 1, 2, { onColor: "RED", offColor: "SLATE" }),
    T("RELEASE", 4, 1, "Start / stop", 0, 2, 2),
    T("RELEASE", 1, 1, "Speed %", 2, 2, 2)] },
  { name: "Blank", desc: "Start from nothing", build: () => [] },
];
$("templates").innerHTML = TEMPLATES.map((t, i) => `<button type="button" data-t="${i}"><b>${esc(t.name)}</b><span>${esc(t.desc)}</span></button>`).join("");
$("templates").querySelectorAll("button").forEach((b) => b.onclick = () => {
  const t = TEMPLATES[+b.dataset.t];
  if (model.widgets.length && !confirm(`Replace the controls with the "${t.name}" template? (Undo brings them back.)`)) return;
  const m = JSON.parse(JSON.stringify(model));
  m.widgets = t.build();
  if (!m.name && t.name !== "Blank") m.name = t.name;
  load(m);
  if (LAYOUT !== "classic") $("tplBox").open = false;
  setCtlMsg("Template loaded. Check each control's object type and instance against your device's points list.");
  render();
});

// ---------------------------------------------------------------- start

(function start() {
  try {
    const d = localStorage.getItem(DRAFT_KEY);
    if (d) { const m = JSON.parse(d); if (m && Array.isArray(m.widgets)) model = { ...blank(), ...m }; }
  } catch {}
  // ?code=XXXX-XXXX-XXXX opens a code this browser made (a bookmarked link).
  const want = normalizeRemoteCode(new URLSearchParams(location.search).get("code") || "");
  if (want) {
    const c = savedCodes().find((x) => x.code === want);
    if (c) try { model = fromLayoutJson(c.layout); lastCode = { code: c.code, editKey: c.editKey, expires: c.expires, days: c.days || 30, savedJson: JSON.stringify(toLayoutJson()), name: c.name }; } catch {}
  }
  lastSnap = snapshot();
  // First visit (nothing placed yet): show the templates, the quickest start.
  if (!model.widgets.length) $("tplBox").open = true;
  fillDeviceForm();
  renderRecent();
  render();
  window.__designer = { get model() { return model; }, toLayoutJson, fromLayoutJson, openRemote, deriveRemoteKeys };
})();
