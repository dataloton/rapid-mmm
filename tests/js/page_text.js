// What a reader of the dashboard sees, without a browser: runs a built
// page's own scripts (mmm.js, app.js and its embedded data) against a small
// fake DOM, opens every tab, and prints JSON with each tab's visible text
// and, separately, the text only a hover shows (title attributes).
//
//   node page_text.js <index.html> [query string, e.g. "?data=b&geo=x"]
//
// The fake DOM has what app.js uses (elements, text, attributes, ids,
// events) and nothing else. Chart.js is replaced by a stand-in that draws
// nothing and records every live chart: its tab, title (the canvas's
// aria-label), axis titles, labels, dataset labels and data, the text each
// tooltip would show, and the text its plugins would draw (annotations).
// With --no-charts the page runs without Chart.js, as when its CDN request
// fails. With --narrow every max-width media query matches, as on a phone;
// a label Chart.js draws on several lines is recorded as a list of lines.
"use strict";
const fs = require("fs");
const vm = require("vm");

const args = process.argv.slice(2);
const noCharts = args.includes("--no-charts");
const narrow = args.includes("--narrow");
// --slide=<channel>=<spend>: move that channel's slider in the scenario planner first.
const slides = args.filter((a) => a.startsWith("--slide=")).map((a) => a.slice("--slide=".length));
const [pagePath, query = ""] = args.filter((a) => !/^--(no-charts$|narrow$|slide=)/.test(a));
const page = fs.readFileSync(pagePath, "utf8");

// ------------------------------------------------------------ fake DOM

class Text {
  constructor(s) { this.nodeType = 3; this.data = String(s); this.parentNode = null; }
  get textContent() { return this.data; }
}

class Element {
  constructor(tag) {
    this.nodeType = 1;
    this.tagName = tag.toUpperCase();
    this.attributes = {};
    this.childNodes = [];
    this.parentNode = null;
    this.listeners = {};
    this.dataset = {};
    this.style = {};
    this.value = "";
  }
  get id() { return this.attributes.id || ""; }
  set id(v) { this.attributes.id = String(v); }
  get className() { return this.attributes.class || ""; }
  set className(v) { this.attributes.class = String(v); }
  get hidden() { return "hidden" in this.attributes; }
  set hidden(v) { if (v) this.attributes.hidden = ""; else delete this.attributes.hidden; }
  get firstChild() { return this.childNodes[0] || null; }
  get children() { return this.childNodes.filter((n) => n.nodeType === 1); }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  getAttribute(k) { return k in this.attributes ? this.attributes[k] : null; }
  removeAttribute(k) { delete this.attributes[k]; }
  appendChild(n) {
    if (n.parentNode) n.parentNode.childNodes.splice(n.parentNode.childNodes.indexOf(n), 1);
    n.parentNode = this;
    this.childNodes.push(n);
    return n;
  }
  get textContent() { return this.childNodes.map((n) => n.textContent).join(""); }
  set textContent(v) { this.childNodes = []; if (v !== "" && v != null) this.appendChild(new Text(v)); }
  // app.js sets innerHTML only for small SVG icons, which carry no text.
  set innerHTML(v) {
    this.childNodes = [];
    // Strip tags until nothing changes, so no text hides inside a tag.
    let rest = v, prev;
    do { prev = rest; rest = rest.replace(/<[^>]*>/g, ""); } while (rest !== prev);
    if (rest.trim()) throw new Error("innerHTML with text: " + v);
    this.appendChild(new Element("svg"));
  }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  dispatch(type) {
    (this.listeners[type] || []).forEach((fn) => fn({ target: this, key: "", preventDefault() {} }));
  }
  focus() {}
  walk(fn) {
    fn(this);
    this.childNodes.forEach((n) => { if (n.nodeType === 1) n.walk(fn); });
  }
  querySelectorAll(sel) {
    const m = /^\[([\w-]+)\]$/.exec(sel);
    if (!m) throw new Error("querySelectorAll supports [attr] only, got " + sel);
    const out = [];
    this.walk((e) => { if (e !== this && m[1] in e.attributes) out.push(e); });
    return out;
  }
}

const html = new Element("html");
const body = html.appendChild(new Element("body"));
// The template's elements with an id, as app.js finds them.
for (const m of page.matchAll(/<(\w+)[^>]*\bid="([^"]+)"[^>]*>/g)) {
  if (m[2] === "mmm-data" || m[2] === "mmm-texts") continue;
  const el = body.appendChild(new Element(m[1]));
  el.id = m[2];
  if (/\bhidden\b/.test(m[0])) el.hidden = true;
}
// The page's data, and its texts in each language it carries.
for (const id of ["mmm-data", "mmm-texts"]) {
  if (!page.includes('id="' + id + '">')) continue;      // a test's toy page has no texts
  const block = new Element("script");
  block.id = id;
  block.textContent = page.split('<script type="application/json" id="' + id + '">')[1].split("</script>")[0];
  body.appendChild(block);
}

const document = {
  documentElement: html,
  body,
  createElement: (t) => new Element(t),
  createTextNode: (s) => new Text(s),
  getElementById(id) {
    let hit = null;
    html.walk((e) => { if (!hit && e.id === id) hit = e; });
    return hit;
  },
  querySelectorAll: (sel) => html.querySelectorAll(sel),
};
const location = { search: query, hash: "", pathname: "/index.html", href: "" };
const errors = [];
const window = {
  matchMedia: (q) => ({ matches: narrow && /max-width/.test(q), addEventListener() {} }),
  addEventListener() {},
};
const ctx = {
  window, document, location, console,
  history: { replaceState(_, __, url) { location.hash = url; } },
  localStorage: { getItem: () => null, setItem() {} },
  getComputedStyle: () => ({ getPropertyValue: () => "", fontFamily: "" }),
  URLSearchParams,
};
window.document = document;

// ------------------------------------------------------------ Chart.js stand-in

const live = new Map();      // canvas -> chart; destroyed charts leave it
const chartErrors = [];

function plain(v) {          // data values as JSON keeps them
  return JSON.parse(JSON.stringify(v === undefined ? null : v));
}
function parsed(raw, i, labels) {
  if (raw && typeof raw === "object" && !Array.isArray(raw)) return { x: raw.x, y: raw.y };
  return { x: typeof raw === "number" ? raw : i, y: typeof raw === "number" ? raw : i, label: labels[i] };
}
function texts(v) { return v === undefined || v === null || v === "" ? [] : [].concat(v).map(String); }

class FakeChart {
  constructor(canvas, config) {
    const old = live.get(canvas);
    if (old) old.destroy();
    this.canvas = canvas;
    this.config = config;
    this.data = config.data;
    this.options = config.options || {};
    live.set(canvas, this);
  }
  static getChart(canvas) { return live.get(canvas); }
  destroy() { if (live.get(this.canvas) === this) live.delete(this.canvas); }
  update() {}
  getDatasetMeta(di) {
    return { hidden: false, data: (this.data.datasets[di].data || []).map(() => ({ x: 1000, base: 0, y: 0 })) };
  }
  record() {
    const labels = (this.data.labels || []).map((l) => (Array.isArray(l) ? l.map(String) : String(l)));
    const datasets = this.data.datasets || [];
    const tip = (this.options.plugins || {}).tooltip || {};
    const cb = tip.callbacks || {};
    const tooltips = [];
    datasets.forEach((ds, di) => (ds.data || []).forEach((raw, i) => {
      if (raw === null || raw === undefined) return;
      const it = { datasetIndex: di, dataIndex: i, dataset: ds, raw, parsed: parsed(raw, i, labels),
                   label: labels[i] };
      try {
        if (tip.filter && !tip.filter(it)) return;
        const line = [...texts(cb.title && cb.title([it])), ...texts(cb.label ? cb.label(it) : ds.label)];
        if (line.length) tooltips.push(line.join(" | "));
      } catch (e) { chartErrors.push("tooltip: " + e.message); }
    }));
    const annotations = [];
    const ctx2d = new Proxy({ fillText: (t) => annotations.push(String(t)), measureText: () => ({ width: 0 }) },
      { get: (o, k) => (k in o ? o[k] : () => {}), set: () => true });
    const fake = {
      ctx: ctx2d, data: this.data, chartArea: { top: 0, bottom: 100, left: 0, right: 100 },
      scales: { x: { min: -Infinity, max: Infinity, getPixelForValue: (v) => v },
                y: { min: -Infinity, max: Infinity, getPixelForValue: (v) => v } },
      getDatasetMeta: (di) => this.getDatasetMeta(di),
    };
    for (const p of this.config.plugins || []) {
      for (const hook of ["beforeDraw", "afterDatasetsDraw", "afterDraw"]) {
        try { if (p[hook]) p[hook](fake); } catch (e) { chartErrors.push(p.id + ": " + e.message); }
      }
    }
    const scales = this.options.scales || {};
    let tab = null;
    for (let n = this.canvas; n; n = n.parentNode) if (/^panel-/.test(n.id || "")) { tab = n.id.slice(6); break; }
    return {
      id: this.canvas.id, tab, title: this.canvas.getAttribute("aria-label"), type: this.config.type,
      axes: Object.keys(scales).map((k) => (scales[k].title || {}).text).filter(Boolean),
      labels, datasets: datasets.map((ds) => ({ label: ds.label === undefined ? null : String(ds.label),
                                                type: ds.type || this.config.type, data: plain(ds.data) })),
      tooltips, annotations,
    };
  }
}
const deep = () => new Proxy({}, { get: (o, k) => (k in o ? o[k] : (o[k] = deep())), set: (o, k, v) => { o[k] = v; return true; } });
FakeChart.defaults = deep();
if (!noCharts) window.Chart = FakeChart;
ctx.Chart = noCharts ? undefined : FakeChart;
vm.createContext(ctx);

// The page's inline scripts, in order (mmm.js, then app.js): a bare
// <script> opening tag, so the Chart.js tag and the JSON data block are
// left out; any case, and any closing form.
for (const m of page.matchAll(/<script>([\s\S]*?)<\/script\b[^>]*>/gi)) {
  vm.runInContext(m[1], ctx, { filename: "page-script" });
}

// ------------------------------------------------------------ read it

function isHidden(e, stop) {
  for (let n = e; n && n !== stop; n = n.parentNode) if (n.nodeType === 1 && n.hidden) return true;
  return false;
}
// Text inside a closed <details>, other than its <summary>, shows only after
// a click: it goes in "collapsed", never "visible".
function read(root) {
  const visible = [], hover = [], collapsed = [], links = [], stacked = [], prose = [];
  (function go(n, folded) {
    if (n.nodeType === 3) {
      const t = n.data.replace(/\s+/g, " ").trim();
      if (t && !isHidden(n.parentNode, root)) (folded ? collapsed : visible).push(t);
      return;
    }
    if (n !== root && n.hidden) return;
    if (n.tagName === "SCRIPT" || n.tagName === "STYLE") return;
    if (n.attributes.title) hover.push(n.attributes.title);
    // A table that stacks into cards on a phone: each body row's column
    // names, as the cells carry them (data-label).
    if (n.tagName === "TABLE" && /(^|\s)stack(\s|$)/.test(n.className)) {
      const rows = [];
      n.walk((e) => {
        if (e.tagName === "TR" && e.parentNode && e.parentNode.tagName === "TBODY") {
          rows.push(e.childNodes.filter((k) => k.nodeType === 1)
            .map((k) => (k.attributes["data-label"] === undefined ? null : k.attributes["data-label"])));
        }
      });
      stacked.push(rows);
    }
    // Table cells of free text, kept to a readable width on a phone.
    if ((n.tagName === "TD" || n.tagName === "TH") && /(^|\s)prose(\s|$)/.test(n.className)) {
      prose.push(n.textContent.replace(/\s+/g, " ").trim());
    }
    if (n.tagName === "A" && !folded) links.push({ text: n.textContent, href: n.attributes.href || null });
    const closed = n.tagName === "DETAILS" && !("open" in n.attributes);
    n.childNodes.forEach((k) => go(k, folded || (closed && k.tagName !== "SUMMARY")));
  })(root, false);
  return { visible, hover, collapsed, links, ...(stacked.length ? { stacked } : {}),
    ...(prose.length ? { prose } : {}) };
}

const tabs = {};
const tablist = document.getElementById("tabs");
for (const tab of tablist.children) {
  tab.dispatch("click");          // renders the panel on first open
  const id = tab.id.replace(/^tab-/, "");
  if (id === "scenario") {
    for (const s of slides) {
      const at = s.lastIndexOf("="), input = document.getElementById("slider-" + s.slice(0, at));
      input.value = s.slice(at + 1);
      (input.listeners.input || []).forEach((fn) => fn({ target: input }));
    }
  }
  tabs[id] = { title: tab.textContent, ...read(document.getElementById("panel-" + id)), charts: [] };
}
for (const chart of live.values()) {
  const rec = chart.record();
  if (rec.tab && tabs[rec.tab]) tabs[rec.tab].charts.push(rec);
  else errors.push("chart outside a tab: " + rec.id);
}
const out = {
  subtitle: document.getElementById("subtitle").textContent,
  controls: read(document.getElementById("controls")).visible,
  header_links: document.getElementById("links") ? read(document.getElementById("links")).links : [],
  tabs,
  errors: errors.concat(chartErrors),
};
process.stdout.write(JSON.stringify(out));
