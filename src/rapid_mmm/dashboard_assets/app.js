/* Dashboard UI. Every number shown comes from the embedded JSON (written by
 * dashboard.py from results.py / compare.py), except the scenario planner,
 * which runs mmm.js, the parity-tested port of results.run_scenario.
 * No text of its own: T() takes a sentence from the catalogue (locales/,
 * the page.* messages), S() puts one the payload holds in English into the
 * page's language. Decide by the payload's codes, never by a shown text. */
(function () {
  "use strict";

  var RAW = JSON.parse(document.getElementById("mmm-data").textContent);
  var QS = new URLSearchParams(location.search);

  // ------------------------------------------------------------ language

  var TEXTS = JSON.parse(document.getElementById("mmm-texts").textContent);
  var LANGS = TEXTS.languages;
  // ?lang=<code> picks one of the languages the page carries.
  var LANG = LANGS[QS.get("lang")] ? QS.get("lang") : TEXTS.opens_in;
  var L = new window.MMMText.Language(LANG, LANGS[LANG]);
  var T = L.t;
  var SENTENCES = LANGS[LANG].sentences;
  function S(text) { return Object.prototype.hasOwnProperty.call(SENTENCES, text) ? SENTENCES[text] : text; }
  function commas(items) { return items.join(L.format.list.comma); }
  function clauses(items) { return items.join(L.format.clause_break); }
  function named(name, text) { return T("page.named", { name: name, text: text }); }
  function brackets(text, more) { return T("page.brackets", { text: text, more: more }); }
  function colon(text) { return T("page.colon", { text: text }); }
  function heads(names) { return names.map(function (n) { return T("page.col." + n); }); }
  // A code the catalogue has a word for, else the payload's own text.
  function word(family, code) { return L.has("page." + family + "." + code) ? T("page." + family + "." + code) : S(code); }

  // Several datasets on one page: ?data=<id> picks one (default the first).
  var DATASETS = RAW.datasets || null;
  var DSET = DATASETS ? (DATASETS.filter(function (d) { return d.id === QS.get("data"); })[0] || DATASETS[0]) : null;
  var DATA = DSET ? DSET.payload : RAW;
  // A geo-level model: ?geo=<geo> shows that geo's curves, spend and synergy.
  var GEOS = DATA.geos || [];
  var GEO = GEOS.indexOf(QS.get("geo")) >= 0 ? QS.get("geo") : null;
  // A geo's name for the reader (the run file's region names); the key stays in ?geo=.
  function GL(g) { return S((DATA.geo_labels || {})[g] || g); }
  var NATIONAL_PM = DATA.per_model;
  if (GEO) {
    var gp = DATA.geo_payloads[GEO];
    DATA = Object.assign({}, DATA, {
      models: DATA.models.filter(function (m) { return gp.models.indexOf(m.model) >= 0; }),
      per_model: gp.per_model, takeaways: gp.takeaways, limit_notes: gp.limit_notes, lacks: gp.lacks,
      compare: null, evidence: null });
  }
  // Models failing the shared health standard: in no number or chart, only
  // named with their failing checks. With none passing the page is health only.
  var FAILED = DATA.failed_models || [];
  var HEALTH_ONLY = !!DATA.health_only;
  var HAS_CHART = typeof window.Chart !== "undefined";
  var MODELS = DATA.models.map(function (m) { return m.model; });
  var PM = DATA.per_model;
  var TK = DATA.takeaways;
  var CREATIVE_MODELS = MODELS.filter(function (m) { return NATIONAL_PM[m] && NATIONAL_PM[m].creatives; });
  // Display names (pymc -> PyMC, tv -> TV); the data keeps the export's names.
  function ML(m) { return S((DATA.labels.models || {})[m] || m); }
  function CL(c) { return S((DATA.labels.channels || {})[c] || c); }
  // A model of a count (orders, sign-ups) says what it counts. Its outcome has
  // no currency, only its spend does; it has no break-even; and its ROI is a
  // number per unit of spend (issue 152). The rule is Python's (count_name).
  function counted(m) { return !!PM[m].counted; }
  function outcomeOf(m) { return S(PM[m].counted || PM[m].summary.outcome); }
  function outcomeCur(m) { return counted(m) ? "" : PM[m].summary.currency; }
  var COUNTS = MODELS.filter(counted), ONLY_COUNTS = COUNTS.length > 0 && COUNTS.length === MODELS.length;
  // "Meridian: …" on a page with several models, the text alone on one with one.
  function perModel(m, text) { return MODELS.length > 1 ? named(ML(m), text) : text; }
  function pairLabel(chs) { return T("page.synergy_of", { names: chs.map(CL).join(" × ") }); }
  // Fix 4: a model whose holdout isn't clean says so beside every ROI and
  // fit figure, charts included. Fix 6: every channel number carries its
  // grade (ROI grade for ROI, curve grade for mROI and curves), or "not
  // graded". The words come from Python (dashboard.grades_payload).
  var HOLDOUT_FLAG = T("page.holdout_flag");
  function holdoutBad(m) { var hh = NATIONAL_PM[m] && NATIONAL_PM[m].health; return !!hh && hh.holdout_clean === false; }
  function flagged(text, bad) { return bad ? brackets(text, HOLDOUT_FLAG) : text; }
  // build_payload words every channel's grade, "not graded" included: one
  // source, so the page has no wording of its own here.
  function gradeText(c, kind) { return S(DATA.grades.channels[c][kind + "_text"]); }
  function curveGrade(c) { return T("page.curve_grade", { grade: gradeText(c, "curve") }); }
  function raiseText(c) { return S(DATA.grades.channels[c].raise_text); }
  // What holds the grade (the cap that decides it), then any looser caps
  // that also apply, so a secondary cap never reads as the grade.
  function setByText(c) { return S(DATA.grades.channels[c].set_by_text); }
  function alsoText(c) { return S(DATA.grades.channels[c].also_text); }
  function pointLabel(c, m, kind) {
    return (MODELS.length > 1 ? CL(c) + " · " + ML(m) : CL(c)) + " · " + gradeText(c, kind) +
      (holdoutBad(m) ? " · " + HOLDOUT_FLAG : "");
  }
  // On a phone the same words, one part per line (Chart.js draws an array
  // as lines), so the axis needs a third of the width.
  var NARROW = "(max-width: 600px)";
  function narrow() { return window.matchMedia(NARROW).matches; }
  function pointLines(c, m, kind) {
    return [CL(c)].concat(MODELS.length > 1 ? [ML(m)] : [], [gradeText(c, kind)],
      holdoutBad(m) ? [HOLDOUT_FLAG] : []);
  }
  function evidenceText(c, m) {
    var bits = [T("page.roi_grade", { grade: gradeText(c, "roi") }), curveGrade(c)];
    if (alsoText(c)) bits.push(setByText(c), alsoText(c));
    if (raiseText(c)) bits.push(raiseText(c));
    if (holdoutBad(m)) bits.push(HOLDOUT_FLAG);
    return clauses(bits);
  }

  // Okabe-Ito: colour-blind-safe, and never the only cue (shapes, labels, tables).
  var OI = { orange: "#E69F00", sky: "#56B4E9", green: "#009E73", yellow: "#F0E442",
             blue: "#0072B2", vermillion: "#D55E00", purple: "#CC79A7" };
  var CHANNEL_COLOURS = [OI.orange, OI.sky, OI.green, OI.purple, OI.vermillion, OI.blue, OI.yellow];
  var MODEL_SHAPES = ["circle", "rectRot", "triangle", "rect"];
  var MODEL_SHAPE_NAMES = ["circle", "diamond", "triangle", "square"];

  function modelColour(i) {
    var dark = document.documentElement.dataset.theme === "dark";
    return [dark ? OI.sky : OI.blue, OI.vermillion, OI.green, OI.purple][i % 4];
  }
  var allChannels = [];
  MODELS.forEach(function (m) {
    Object.keys(PM[m].roi).forEach(function (c) { if (allChannels.indexOf(c) < 0) allChannels.push(c); });
  });
  allChannels.sort();
  function channelColour(name) { return CHANNEL_COLOURS[allChannels.indexOf(name) % CHANNEL_COLOURS.length]; }

  // ------------------------------------------------------------ helpers

  function h(tag, attrs) {
    var el = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v === null || v === undefined || v === false) return;
      if (k === "text") el.textContent = v;
      else if (k === "class") el.className = v;
      else if (k.slice(0, 2) === "on") el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    });
    for (var i = 2; i < arguments.length; i++) append(el, arguments[i]);
    return el;
  }
  function append(el, child) {
    if (child === null || child === undefined || child === false) return;
    if (Array.isArray(child)) { child.forEach(function (c) { append(el, c); }); return; }
    el.appendChild(typeof child === "string" || typeof child === "number"
      ? document.createTextNode(String(child)) : child);
  }

  var NA = L.format.na;
  var SYM = { USD: "$", CAD: "C$", AUD: "A$", EUR: "€", GBP: "£" };
  // Same rules as dashboard.money in Python (i18n.js).
  function money(v, cur) { return L.money(v, cur, SYM); }
  function signedMoney(v, cur) { return (v > 0 ? "+" : "") + money(v, cur); }
  // A negative number takes the minus sign "−", never the hyphen; one that
  // rounds to zero has no sign ("0.00", not "−0.00").
  function minus(s) { s = String(s); return /^-[0.]*$/.test(s) ? s.slice(1) : s.replace(/^-/, "−"); }
  function num(v, d) { return v === null || v === undefined ? NA : L.marks(minus(Number(v).toFixed(d === undefined ? 2 : d))); }
  // Three digits that say something: 0.00813 orders per euro is 0.01 with two
  // decimals, and so is 0.00733. Same rule as dashboard._digits in Python.
  function digits(v) {
    if (v === null || v === undefined || !isFinite(v)) return num(v);
    return num(v, Math.min(10, Math.max(0, 2 - Number(Number(v).toExponential(2).split("e")[1]))));
  }
  // An ROI, or any other return per unit of spend.
  function perUnit(m) { return counted(m) ? digits : num; }
  // Whole percents round half up, as dashboard._pct does in Python.
  function pct(v, d) { return v === null || v === undefined ? NA : L.percent(L.marks(minus(d ? (v * 100).toFixed(d) : Math.round(v * 100)))); }
  function signedPct(v) { return Math.round(v * 100) === 0 ? pct(0) : (v > 0 ? "+" : "") + pct(v); }
  function between(low, high) { return T("page.range", { low: low, high: high }); }
  function range(ci, f) { return ci ? between(f(ci[0]), f(ci[1])) : ""; }
  function dates(windows) { return commas(windows.map(function (d) { return d.length === 2 ? between(d[0], d[1]) : d.join(" "); })); }
  function period(p) { var d = (p || "").split("/"); return d.length === 2 ? between(d[0], d[1]) : d[0]; }
  function ciLevel(m) { return PM[m].summary.ci_level || 0.9; }
  // Robyn's draws are its Pareto-optimal models: a range and a count, not a
  // credible interval and a probability.
  function isRange(m) { return PM[m].summary.uncertainty_kind === "model_selection"; }
  function nDraws(m) { var ch = PM[m].scenario.channels; return ch[Object.keys(ch)[0]].draws.length; }
  function levelInterval(level) { return T("page.level_interval", { level: pct(level) }); }
  function intervalName(m) { return isRange(m) ? T("page.range_across", { n: nDraws(m) }) : levelInterval(ciLevel(m)); }
  function kOfN(x) { return T("page.k_of_n", { count: x.count, of: x.of }); }
  function gainText(o) {
    if (o.models_with_gain) return kOfN(o.models_with_gain);
    return o.probability_change_positive === undefined ? NA : pct(o.probability_change_positive);
  }
  function bandNote() {
    var r = MODELS.filter(isRange), p = MODELS.filter(function (m) { return !isRange(m); });
    var parts = [];
    if (p.length) parts.push(T("page.bands_draws", { level: pct(ciLevel(p[0])) }));
    if (r.length) parts.push(T("page.bands_models", { named: p.length > 0, models: commas(r.map(ML)) }));
    return clauses(parts);
  }

  function badge(kind, symbol, text) {
    return h("span", { class: "badge " + kind }, h("span", { "aria-hidden": "true", text: symbol }), text);
  }
  function verdictBadge(v) {
    if (v === "Healthy") return badge("good", "✓", T("page.verdict.healthy"));
    if (v === "Usable with caution") return badge("warn", "!", T("page.verdict.caution"));
    if (v === "Not reliable") return badge("bad", "✕", T("page.verdict.unreliable"));
    return badge("neutral", "?", v ? S(v) : T("page.verdict.unknown"));
  }
  function agreement(v) { return word("agree", v.replace(/ /g, "_")); }
  function agreeBadge(v) {
    var look = { agree: ["good", "✓"], disagree: ["bad", "✕"], inconclusive: ["neutral", "?"],
                 conflict: ["bad", "✕"], "partly agree": ["warn", "~"] }[v] || ["neutral", "•"];
    return badge(look[0], look[1], L.has("page.agree." + v.replace(/ /g, "_")) ? agreement(v) : S(v));
  }
  function statusBadge(s) {
    s = (s || "").toUpperCase();
    if (s === "PASS") return badge("good", "✓", T("page.status.pass"));
    if (s === "REVIEW") return badge("warn", "!", T("page.status.review"));
    if (s === "FAIL") return badge("bad", "✕", T("page.status.fail"));
    return badge("neutral", "?", S(s.toLowerCase()) || NA);
  }

  // stack: on a phone each row becomes a card, each cell under its
  // column's name (data-label, drawn by CSS, so the text is the same).
  // proseCols: columns of free text (sentences), kept readable on a phone
  // by a minimum width; the table scrolls sideways inside .table-wrap.
  function table(head, rows, numCols, stack, proseCols) {
    numCols = numCols || [];
    proseCols = proseCols || [];
    function cls(i) { return numCols.indexOf(i) >= 0 ? "num" : proseCols.indexOf(i) >= 0 ? "prose" : null; }
    return h("div", { class: "table-wrap" }, h("table", { class: stack ? "stack" : null },
      h("thead", null, h("tr", null, head.map(function (name, i) {
        return h("th", { scope: "col", class: cls(i), text: name });
      }))),
      h("tbody", null, rows.map(function (r) {
        return h("tr", null, r.map(function (c, i) {
          var td = h(i === 0 ? "th" : "td", { scope: i === 0 ? "row" : null,
            class: cls(i), "data-label": stack ? head[i] : null });
          append(td, c);
          return td;
        }));
      }))));
  }
  function dataTable(head, rows, numCols, proseCols) {
    return h("details", null, h("summary", { text: T("page.show_table") }),
      table(head, rows, numCols, false, proseCols));
  }
  function takeaway(text) { return h("p", { class: "takeaway", text: S(text) }); }
  function card(title) {
    var c = h("div", { class: "card" }, title ? h("h3", { text: title }) : null);
    for (var i = 1; i < arguments.length; i++) append(c, arguments[i]);
    return c;
  }
  function plainList(texts) {
    return h("ul", { class: "plain" }, texts.map(function (text) { return h("li", { text: text }); }));
  }
  function modelSelect(id, onchange, value) {
    return h("label", null, T("page.model") + " ",
      h("select", { id: id, onchange: function (e) { onchange(e.target.value); } },
        MODELS.map(function (m) { return h("option", { value: m, selected: m === value, text: ML(m) }); })));
  }
  function shapeIcon(i, colour) {
    var s = MODEL_SHAPES[i % 4], p;
    if (s === "circle") p = '<circle cx="7" cy="7" r="5"/>';
    else if (s === "rectRot") p = '<path d="M7 1.5 12.5 7 7 12.5 1.5 7z"/>';
    else if (s === "triangle") p = '<path d="M7 1.5 12.8 12H1.2z"/>';
    else p = '<rect x="2" y="2" width="10" height="10"/>';
    var span = h("span", { "aria-hidden": "true" });
    span.innerHTML = '<svg width="14" height="14" viewBox="0 0 14 14" fill="' + colour + '">' + p + "</svg>";
    return span.firstChild;
  }
  function swatch(colour) {
    var span = h("span", { "aria-hidden": "true" });
    span.innerHTML = '<svg width="14" height="14"><rect width="14" height="14" rx="3" fill="' + colour + '"/></svg>';
    return span.firstChild;
  }

  // ------------------------------------------------------------ charts

  var builders = {};   // canvas id -> function that (re)builds its chart

  function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  function chartBox(id, label, cls) {
    return h("div", { class: "chart" + (cls ? " " + cls : "") },
      h("canvas", { id: id, role: "img", "aria-label": label }));
  }
  function makeChart(id, build) {
    builders[id] = build;
    if (!HAS_CHART) return;
    var canvas = document.getElementById(id);
    if (!canvas) return;
    var old = Chart.getChart(canvas);
    if (old) old.destroy();
    new Chart(canvas, build());
  }
  function rebuildCharts() {
    if (!HAS_CHART) return;
    applyChartDefaults();
    Object.keys(builders).forEach(function (id) { makeChart(id, builders[id]); });
  }
  function applyChartDefaults() {
    if (!HAS_CHART) return;
    Chart.defaults.locale = LANG;     // an axis with no format of its own (ROI)
    Chart.defaults.color = css("--muted");
    Chart.defaults.borderColor = css("--line");
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.animation = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? false : { duration: 250 };
    Chart.defaults.maintainAspectRatio = false;
    Chart.defaults.plugins.tooltip.backgroundColor = css("--panel");
    Chart.defaults.plugins.tooltip.titleColor = css("--text");
    Chart.defaults.plugins.tooltip.bodyColor = css("--text");
    Chart.defaults.plugins.tooltip.borderColor = css("--line");
    Chart.defaults.plugins.tooltip.borderWidth = 1;
  }

  // A dashed vertical line at x = value (break-even for ROI).
  function refLine(value, text, atBottom) {
    return {
      id: "ref-" + value,
      afterDatasetsDraw: function (chart) {
        var x = chart.scales.x, a = chart.chartArea, ctx = chart.ctx;
        if (value < x.min || value > x.max) return;
        var px = x.getPixelForValue(value);
        ctx.save();
        ctx.strokeStyle = css("--muted"); ctx.setLineDash([4, 4]); ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(px, a.top); ctx.lineTo(px, a.bottom); ctx.stroke();
        ctx.setLineDash([]); ctx.fillStyle = css("--muted"); ctx.font = "12px " + Chart.defaults.font.family;
        ctx.textAlign = "left"; ctx.fillText(text, px + 4, atBottom ? a.bottom - 4 : a.top + 12);
        ctx.restore();
      }
    };
  }
  // Labels inside stacked bar segments that are wide enough.
  var segmentLabels = {
    id: "segment-labels",
    afterDatasetsDraw: function (chart) {
      var ctx = chart.ctx;
      ctx.save();
      ctx.font = "600 12px " + Chart.defaults.font.family;
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      chart.data.datasets.forEach(function (ds, di) {
        var meta = chart.getDatasetMeta(di);
        if (meta.hidden) return;
        meta.data.forEach(function (bar, i) {
          var v = ds.data[i];
          var w = Math.abs(bar.x - bar.base);
          var text = ds.label + " " + pct(v / 100);
          if (!v || w < ctx.measureText(text).width + 10) return;
          ctx.fillStyle = ds.labelColour || "#000";
          ctx.fillText(text, (bar.x + bar.base) / 2, bar.y);
        });
      });
      ctx.restore();
    }
  };

  // Forest plot: one row per (channel, model), point + interval, with a line
  // where a channel breaks even when a model on the page explains money.
  function forestConfig(key, ciKey) {
    var labels = [], intervals = [], points = [], colours = [], shapes = [], tips = [];
    var small = narrow(), lines = 0, measure = T("page.col." + key);
    allChannels.forEach(function (c) {
      MODELS.forEach(function (m, mi) {
        var r = PM[m].roi[c];
        if (!r || r[key] === null || r[key] === undefined) return;
        var kind = key === "roi" ? "roi" : "curve", f = perUnit(m);
        var label = small ? pointLines(c, m, kind) : pointLabel(c, m, kind);
        lines += small ? label.length : 1;
        labels.push(label);
        var ci = r[ciKey] || [r[key], r[key]];
        intervals.push(ci);
        points.push(r[key]);
        colours.push(modelColour(mi));
        shapes.push(MODEL_SHAPES[mi % 4]);
        tips.push(measure + " " + (r[ciKey] ? brackets(f(r[key]), intervalName(m) + " " + range(r[ciKey], f)) : f(r[key])));
      });
    });
    // A phone gets every label (no skipping) and room for its lines: about
    // 14 px a line and 10 px between rows, plus the axis title.
    var canvas = document.getElementById("chart-" + key);
    if (canvas && canvas.parentNode) canvas.parentNode.style.height = small ? (lines * 14 + labels.length * 10 + 70) + "px" : "";
    return {
      type: "bar",
      data: {
        labels: labels,
        datasets: [
          { type: "line", label: measure, data: points, showLine: false,
            pointStyle: shapes, pointRadius: 7, pointHoverRadius: 8, pointBackgroundColor: colours,
            pointBorderColor: css("--panel"), pointBorderWidth: 1.5, order: 0 },
          { type: "bar", label: T("page.interval"), data: intervals, backgroundColor: colours.map(function (c) { return c + "66"; }),
            borderColor: colours, borderWidth: 1, barThickness: 6, borderSkipped: false, order: 1 }
        ]
      },
      options: {
        indexAxis: "y",
        plugins: {
          legend: { display: false },
          tooltip: { filter: function (it) { return it.datasetIndex === 0; },
            callbacks: { label: function (it) { return tips[it.dataIndex]; } } }
        },
        scales: {
          x: { beginAtZero: true, title: { display: true, text: T("page.axis." + key) } },
          y: { grid: { display: false }, ticks: small ? { autoSkip: false, font: { size: 11 } } : {} }
        }
      },
      plugins: ONLY_COUNTS ? [] : [refLine(1, T("page.break_even", { value: num(1, 1) }))]
    };
  }

  function modelLegend() {
    if (MODELS.length < 2) return null;
    return h("div", { class: "legend", "aria-hidden": "true" }, MODELS.map(function (m, i) {
      return h("span", null, shapeIcon(i, modelColour(i)), brackets(ML(m), T("page.shape." + MODEL_SHAPE_NAMES[i % 4])));
    }));
  }

  // ------------------------------------------------------------ tabs

  // Each tab's title is the catalogue's page.tab.<id>.
  var TABS = [
    { id: "overview", render: renderOverview },
    { id: "channels", render: renderChannels },
    { id: "curves", render: renderCurves },
    { id: "scenario", render: renderScenario },
    { id: "optimiser", render: renderOptimiser },
    { id: "creatives", render: renderCreatives, when: function () { return CREATIVE_MODELS.length > 0; } },
    { id: "compare", render: renderCompare, when: function () { return !!DATA.compare; } },
    { id: "evidence", render: renderEvidence, when: function () { return !!DATA.evidence; } },
    { id: "grades", render: renderGrades, when: function () { return !!DATA.grades && DATA.grades.graded && graded().length > 0; } },
    { id: "experiments", render: renderRegister, when: function () { return !!DATA.register; } },
    { id: "health", render: renderHealth }
  ].filter(function (tab) { return HEALTH_ONLY ? tab.id === "health" : !tab.when || tab.when(); });
  function tabTitle(id) { return T("page.tab." + id); }

  function setupTabs() {
    var list = document.getElementById("tabs"), panels = document.getElementById("panels");
    TABS.forEach(function (tb, i) {
      var tab = h("button", { role: "tab", id: "tab-" + tb.id, type: "button", "aria-controls": "panel-" + tb.id,
        "aria-selected": "false", tabindex: "-1", text: tabTitle(tb.id),
        onclick: function () { select(tb.id, true); } });
      tab.addEventListener("keydown", function (e) {
        var k = e.key, j = null;
        if (k === "ArrowRight") j = (i + 1) % TABS.length;
        else if (k === "ArrowLeft") j = (i - 1 + TABS.length) % TABS.length;
        else if (k === "Home") j = 0;
        else if (k === "End") j = TABS.length - 1;
        if (j === null) return;
        e.preventDefault();
        select(TABS[j].id, true);
        document.getElementById("tab-" + TABS[j].id).focus();
      });
      list.appendChild(tab);
      panels.appendChild(h("section", { role: "tabpanel", id: "panel-" + tb.id, "aria-labelledby": "tab-" + tb.id,
        tabindex: "0", hidden: true }));
    });
    window.addEventListener("hashchange", function () { select(fromHash(), false); });
    select(fromHash(), false);
  }
  function fromHash() {
    var id = (location.hash || "").replace("#", "");
    return TABS.some(function (tab) { return tab.id === id; }) ? id : TABS[0].id;
  }
  var rendered = {};
  function select(id, push) {
    TABS.forEach(function (tb) {
      var on = tb.id === id;
      var tab = document.getElementById("tab-" + tb.id), panel = document.getElementById("panel-" + tb.id);
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.setAttribute("tabindex", on ? "0" : "-1");
      panel.hidden = !on;
      if (on && !rendered[tb.id]) { rendered[tb.id] = true; tb.render(panel); }
      if (on) revealTab(tab);
    });
    if (push && location.hash !== "#" + id) history.replaceState(null, "", "#" + id);
  }
  // The tab bar scrolls sideways without a visible scrollbar, so the
  // selected tab is brought into view (sideways only; the page doesn't move).
  function revealTab(tab) {
    var bar = tab.closest ? tab.closest(".tabs-wrap") : null;
    if (!bar || !bar.getBoundingClientRect) return;
    var b = bar.getBoundingClientRect(), r = tab.getBoundingClientRect();
    if (r.left < b.left) bar.scrollLeft -= b.left - r.left + 16;
    else if (r.right > b.right) bar.scrollLeft += r.right - b.right + 16;
  }

  // ------------------------------------------------------------ Creatives

  function renderCreatives(panel) {
    append(panel, [
      h("h2", { text: tabTitle("creatives") }),
      h("p", { class: "lede", text: T("page.creatives.lede", { bands: bandNote(), geo: !!GEO }) })
    ]);
    CREATIVE_MODELS.forEach(function (m, mi) {
      var ce = NATIONAL_PM[m].creatives, cur = ce.currency;
      var rows = ce.creatives.map(function (r) {
        return [r.creative, CL(r.channel), money(r.spend, cur), perUnit(m)(r.roi), num(r.relative_effect),
          range([r.relative_effect_low, r.relative_effect_high], num), pct(r.probability_above_channel), S(r.reading)];
      });
      var better = ce.creatives.filter(function (r) { return !r.flags && r.relative_effect_low > 1; }).map(function (r) { return r.creative; });
      var worse = ce.creatives.filter(function (r) { return !r.flags && r.relative_effect_high < 1; }).map(function (r) { return r.creative; });
      var line = clauses([better.length ? T("page.creatives.better", { names: commas(better), n: better.length }) : T("page.creatives.none")]
        .concat(worse.length ? [T("page.creatives.worse", { names: commas(worse), n: worse.length })] : [])) + L.format.stop;
      if (ce.flagged) line += L.format.between_sentences + T("page.creatives.flagged", { names: commas(ce.flagged), n: ce.flagged.length });
      var id = "chart-creative-" + mi, title = T("page.creatives.card");
      append(panel, card(CREATIVE_MODELS.length > 1 ? named(ML(m), title) : title,
        takeaway(line),
        chartBox(id, T("page.creatives.chart", { line: line }), ce.creatives.length > 6 ? "tall" : null),
        dataTable(heads(["creative", "channel", "spend", "roi", "relative_effect", "interval", "p_above_average", "reading"]),
          rows, [2, 3, 4, 5, 6]),
        h("p", { class: "note", text: S(ce.how_to_read) })));
      makeChart(id, function () {
        return creativeConfig(ce.creatives.map(function (r) {
          return { label: brackets(r.creative, CL(r.channel)), value: r.relative_effect,
            ci: [r.relative_effect_low, r.relative_effect_high], colour: channelColour(r.channel), hollow: !!r.flags };
        }), T("page.creatives.axis"), T("page.creatives.average"));
      });
      if (ce.attributes.length) {
        var aid = "chart-attr-" + mi;
        var arows = ce.attributes.map(function (a) {
          return [a.attribute, a.label, num(a.effect), range([a.effect_low, a.effect_high], num), pct(a.probability_above_1)];
        });
        var clear = ce.attributes.filter(function (a) { return a.effect_low > 1 || a.effect_high < 1; });
        var aline = clear.length ? clauses(clear.map(function (a) {
          return T("page.attributes.effect", { name: a.label, lifts: a.effect > 1, by: pct(Math.abs(a.effect - 1)) });
        })) + L.format.stop : T("page.attributes.none");
        append(panel, card(T("page.attributes.card"), takeaway(aline),
          chartBox(aid, T("page.attributes.chart", { line: aline }), "short"),
          dataTable(heads(["attribute", "level", "effect", "interval", "p_effect"]), arows, [2, 3, 4]),
          h("p", { class: "note", text: T("page.attributes.note") })));
        makeChart(aid, function () {
          return creativeConfig(ce.attributes.map(function (a) {
            return { label: a.label, value: a.effect, ci: [a.effect_low, a.effect_high], colour: css("--accent") || "#0072B2", hollow: false };
          }), T("page.attributes.axis"), T("page.attributes.no_effect"));
        });
      }
    });
  }

  function creativeConfig(items, axis, refText) {
    return {
      type: "bar",
      data: {
        labels: items.map(function (i) { return i.label; }),
        datasets: [
          { type: "line", label: T("page.estimate"), data: items.map(function (i) { return i.value; }), showLine: false,
            pointStyle: "circle", pointRadius: 6, pointHoverRadius: 7,
            pointBackgroundColor: items.map(function (i) { return i.hollow ? css("--panel") : i.colour; }),
            pointBorderColor: items.map(function (i) { return i.colour; }), pointBorderWidth: 2, order: 0 },
          { type: "bar", label: T("page.interval"), data: items.map(function (i) { return i.ci; }),
            backgroundColor: items.map(function (i) { return i.colour + "55"; }), borderColor: items.map(function (i) { return i.colour; }),
            borderWidth: 1, barThickness: 6, borderSkipped: false, order: 1 }
        ]
      },
      options: {
        indexAxis: "y",
        plugins: {
          legend: { display: false },
          tooltip: { filter: function (it) { return it.datasetIndex === 0; },
            callbacks: { label: function (it) { var i = items[it.dataIndex];
              return T("page.creatives.tip", { value: num(i.value), interval: range(i.ci, num), flagged: i.hollow }); } } }
        },
        scales: { x: { title: { display: true, text: axis } }, y: { grid: { display: false } } }
      },
      plugins: [refLine(1, refText)]
    };
  }

  // ------------------------------------------------------------ Overview

  function failedNotice() {
    if (!FAILED.length) return null;
    return h("div", { class: "note warn" }, h("strong", { text: colon(T("page.left_out")) }), " ",
      FAILED.map(function (f) { return S(f.notice); }).join(L.format.between_sentences));
  }

  // Only when the run file marks the business as synthetic.
  function syntheticNotice() {
    var s = DATA.synthetic;
    if (!s) return null;
    return h("div", { class: "note" }, S(s.text) + " ",
      h("a", { href: s.case_study, rel: "noopener", text: T("page.case_study") }), L.format.stop);
  }

  // The run file's notes on the data (the report's A19 shows the same).
  function dataNotes() {
    var n = DATA.data_notes || [];
    if (!n.length) return null;
    return h("div", { class: "note" }, h("strong", { text: colon(T("page.data_notes", { n: n.length })) }), " ",
      n.map(S).join(L.format.between_sentences));
  }

  function renderOverview(panel) {
    append(panel, [
      syntheticNotice(),
      failedNotice(),
      dataNotes(),
      DATA.not_compared ? h("div", { class: "note warn" }, h("strong", { text: colon(T("page.not_compared")) }), " ",
        S(DATA.not_compared)) : null,
      h("h2", { text: tabTitle("overview") }),
      h("p", { class: "lede", text: T("page.overview.lede", { n: MODELS.length, bands: bandNote() }) }),
      h("div", { class: "grid" }, DATA.models.map(function (info) {
        var m = info.model, s = PM[m].summary, cur = outcomeCur(m), f = perUnit(m);
        return card(info.default && MODELS.length > 1 ? brackets(ML(m), T("page.overview.default")) : ML(m),
          takeaway(TK.overview[m]),
          h("dl", { class: "meta" },
            h("dt", { text: T("page.overview.engine") }), h("dd", { text: info.engine || T("page.overview.not_stated") }),
            h("dt", { text: T("page.overview.period") }), h("dd", { text: period(s.period) }),
            h("dt", { text: T("page.overview.outcome") }), h("dd", { text: cur ? brackets(outcomeOf(m), cur) : outcomeOf(m) }),
            h("dt", { text: T("page.overview.health") }), h("dd", null, verdictBadge(info.health_verdict)),
            h("dt", { text: T(isRange(m) ? "page.overview.models" : "page.overview.draws") }), h("dd", { text: isRange(m)
              ? T("page.overview.pareto", { n: info.pareto_models })
              : String(info.posterior_draws) })),
          h("div", { class: "kpis" },
            kpi(T("page.overview.spend"), money(s.total_spend, s.currency)),
            kpi(T("page.incremental", { outcome: outcomeOf(m) }), money(s.total_incremental_outcome, cur),
              s.total_incremental_outcome_ci && range(s.total_incremental_outcome_ci, function (v) { return money(v, cur); })),
            kpi(flagged(T("page.col.roi"), holdoutBad(m)), f(s.total_roi),
              s.total_roi_ci && range(s.total_roi_ci, f))),
          lacksNote(m),
          holdoutBad(m) ? h("p", { class: "note warn", text: S(NATIONAL_PM[m].health.holdout_caveat) || T("page.holdout_leaks") }) : null,
          s.interaction_outcome ? h("p", { class: "note", text: synergyNote(s.interactions, cur) }) : null);
      }))
    ]);
  }
  // Beside the totals of a model without a channel the others have (0.12.4).
  function lacksNote(m) {
    return DATA.lacks && DATA.lacks[m] ? h("p", { class: "note warn", text: S(DATA.lacks[m]) }) : null;
  }
  function synergyNote(list, cur) {
    return list.map(function (x) {
      var estimated = x.source === "estimated", p = x.probability_synergy_positive;
      return T("page.synergy.note", { pair: pairLabel(x.channels), lift: money(x.lift, cur), estimated: estimated,
        has_interval: !!x.lift_ci, interval: x.lift_ci ? range(x.lift_ci, function (v) { return money(v, cur); }) : "",
        has_share: p !== undefined, share: p === undefined ? "" : pct(p) });
    }).concat([T("page.synergy.included")]).join(L.format.between_sentences);
  }

  function kpi(label, value, ci, plain) {
    // A large figure too wide for its box breaks before its currency, not inside it.
    value = String(value).replace(/[\u00a0\u202f](?=[^\u00a0\u202f\d]+$)/, " ");
    return h("div", { class: "kpi" }, h("div", { class: "label", text: label }), h("div", { class: "value", text: value }),
      ci ? h("div", { class: "ci", text: plain ? ci : T("page.interval_is", { range: ci }) }) : null);
  }

  // ------------------------------------------------------------ Channels

  function renderChannels(panel) {
    var rows = [], cols = ["channel", "roi", "roi_interval", "mroi", "mroi_interval"].concat(ONLY_COUNTS ? [] : ["p_roi"], ["evidence"]);
    allChannels.forEach(function (c) {
      MODELS.forEach(function (m) {
        var r = PM[m].roi[c], f = perUnit(m);
        if (!r) return;
        // An ROI above 1 says a channel pays back, which a count can't say.
        var above = counted(m) ? NA : r.models_with_roi_above_1 ? kOfN(r.models_with_roi_above_1)
          : r.probability_roi_above_1 === undefined ? NA : pct(r.probability_roi_above_1);
        rows.push([MODELS.length > 1 ? CL(c) + " · " + ML(m) : CL(c), f(r.roi), range(r.roi_ci, f), f(r.mroi),
          range(r.mroi_ci, f)].concat(ONLY_COUNTS ? [] : [above], [evidenceText(c, m)]));
      });
    });
    append(panel, [
      h("h2", { text: tabTitle("channels") }),
      h("p", { class: "lede", text: [T("page.channels.lede", { bands: bandNote() })]
        .concat(MODELS.some(isRange) ? [T("page.channels.robyn")] : []).join(L.format.between_sentences) }),
      card(T("page.channels.roi"), takeaway(TK.roi), modelLegend(),
        chartBox("chart-roi", T("page.channels.roi_chart", { line: S(TK.roi) }), rows.length > 6 ? "tall" : null),
        gradeNote(),
        dataTable(heads(cols), rows, [1, 2, 3, 4].concat(ONLY_COUNTS ? [] : [5]), [cols.length - 1])),
      card(T("page.channels.mroi"), takeaway(TK.mroi), modelLegend(),
        chartBox("chart-mroi", T("page.channels.mroi_chart", { line: S(TK.mroi) }), rows.length > 6 ? "tall" : null)),
      synergyCard(),
      contributionCard(),
      calibrationCard()
    ]);
    makeChart("chart-roi", function () { return forestConfig("roi", "roi_ci"); });
    makeChart("chart-mroi", function () { return forestConfig("mroi", "mroi_ci"); });
    makeChart("chart-contrib", contributionConfig);
  }

  // "One model: agreement not checked", beside the grades it is about.
  function aloneNote() {
    return DATA.grades && DATA.grades.one_engine
      ? h("p", { class: "note warn", text: S(DATA.grades.one_engine) }) : null;
  }

  // A channel one of the models doesn't have carries no grade: which, and why.
  function leftOutNote() {
    return DATA.grades && DATA.grades.left_out
      ? h("p", { class: "note warn", text: S(DATA.grades.left_out) }) : null;
  }

  // What the grades beside the numbers mean, or that there are none.
  function gradeNote() {
    return [aloneNote(), leftOutNote(), h("p", { class: "note", text: DATA.grades && DATA.grades.graded
      ? T("page.channels.graded") + L.format.between_sentences + S(DATA.grades.standing)
      : T("page.channels.not_graded") })];
  }

  function synergyCard() {
    var rows = [], lines = [];
    MODELS.forEach(function (m) {
      var s = PM[m].summary, cur = outcomeCur(m);
      (s.interactions || []).forEach(function (x) {
        var p = x.probability_synergy_positive, estimated = x.source === "estimated";
        var interval = x.lift_ci ? range(x.lift_ci, function (v) { return money(v, cur); }) : "";
        rows.push([perModel(m, x.channels.map(CL).join(" × ")), money(x.lift, cur), interval,
          p === undefined ? NA : pct(p), T(estimated ? "page.synergy.estimated" : "page.synergy.supplied")]);
        var how = !estimated ? "supplied" : x.lift_ci && x.lift_ci[0] > 0 ? "clear" : "unclear";
        lines.push(perModel(m, T("page.synergy.add", { names: L.join(x.channels.map(CL)), lift: money(x.lift, cur), how: how,
          interval: interval, share: pct(p) })));
      });
    });
    if (!rows.length) return null;
    return card(T("page.synergy.card"),
      lines.map(function (text) { return takeaway(text); }),
      table(heads(["pair", "extra_outcome", "interval", "p_synergy", "source"]), rows, [1, 2, 3]),
      h("p", { class: "note", text: T("page.synergy.how") }));
  }

  // A channel another model has and this one doesn't: no bar and no figure,
  // never 0% (0.12.4). Said above the chart, since nothing can be hovered there.
  function notInModel(c) { return T("page.contribution.not_in_model", { name: CL(c) }); }
  function contributionLine(m) {
    var has = PM[m].contribution.channels.map(function (x) { return x.channel; });
    return [S(TK.contribution[m])].concat(allChannels.filter(function (c) { return has.indexOf(c) < 0; })
      .map(function (c) { return notInModel(c) + L.format.stop; })).join(L.format.between_sentences);
  }
  function contributionCard() {
    var rows = [];
    MODELS.forEach(function (m) {
      var c = PM[m].contribution, cur = outcomeCur(m);
      rows.push([perModel(m, T("page.baseline")), money(c.baseline_outcome, cur), pct(c.baseline_share, 1), ""]);
      c.channels.forEach(function (x) {
        rows.push([perModel(m, CL(x.channel)), money(x.incremental_outcome, cur), pct(x.share_of_total, 1),
          range(x.share_of_total_ci, function (v) { return pct(v, 1); })]);
      });
      c.interactions.forEach(function (x) {
        var tot = c.total_outcome;
        rows.push([perModel(m, pairLabel(x.channels)), money(x.incremental_outcome, cur), pct(x.share_of_total, 1),
          x.incremental_outcome_ci && tot ? range(x.incremental_outcome_ci, function (v) { return pct(v / tot, 1); }) : ""]);
      });
    });
    var lines = MODELS.map(contributionLine);
    return card(T("page.contribution.card"),
      lines.map(function (text) { return takeaway(text); }),
      chartBox("chart-contrib", T("page.contribution.chart", { lines: lines.join(L.format.between_sentences) }), MODELS.length > 2 ? null : "short"),
      dataTable(heads(["source", "outcome", "share", "share_interval"]), rows, [1, 2, 3]));
  }
  function contributionConfig() {
    var parts = ["baseline"].concat(allChannels).concat(["synergy"]);
    var dark = document.documentElement.dataset.theme === "dark";
    var datasets = parts.map(function (p) {
      var colour = p === "baseline" ? (dark ? "#6b6b74" : "#b9b9c0") : p === "synergy" ? OI.yellow : channelColour(p);
      return {
        label: p === "baseline" ? T("page.baseline") : p === "synergy" ? T("page.synergy") : CL(p), backgroundColor: colour, borderColor: css("--panel"), borderWidth: 1,
        labelColour: p === "baseline" ? css("--text") : "#000",
        data: MODELS.map(function (m) {
          var c = PM[m].contribution;
          if (p === "baseline") return 100 * (c.baseline_share || 0);
          if (p === "synergy") return 100 * c.interactions.reduce(function (sum, x) { return sum + (x.share_of_total || 0); }, 0);
          var row = c.channels.filter(function (x) { return x.channel === p; })[0];
          return row ? 100 * row.share_of_total : null;
        })
      };
    }).filter(function (d) { return d.data.some(function (v) { return v > 0; }); });
    return {
      type: "bar",
      data: { labels: MODELS.map(ML), datasets: datasets },
      options: {
        indexAxis: "y",
        scales: { x: { stacked: true, max: 100, ticks: { callback: function (v) { return L.percent(L.marks(String(v))); } } },
                  y: { stacked: true, grid: { display: false } } },
        plugins: { legend: { position: "bottom", labels: { boxWidth: 14 } },
          tooltip: { callbacks: { label: function (it) {
            return it.raw === null ? T("page.contribution.not_in_model", { name: it.dataset.label })
              : named(it.dataset.label, L.percent(num(it.raw, 1))); } } } }
      },
      plugins: [segmentLabels]
    };
  }

  // Fix 3: each channel's calibration as text on the page: which test, and
  // whether in-model or as a prior; refusals with their reason below the
  // table. Worded in Python (dashboard.calibration_payload); the longer
  // account of each calibration stays on hover.
  function calibrationCard() {
    var rows = [], refusals = [];
    allChannels.forEach(function (c) {
      var row = [CL(c)];
      MODELS.forEach(function (m) {
        var r = PM[m].roi[c];
        var st = DATA.calibration && DATA.calibration[m] && DATA.calibration[m].channels[c];
        if (!r || !st) { row.push("—"); return; }
        if (st.status === "calibrated") row.push(h("span", { title: S(st.note) }, badge("good", "✓", T("page.calibration.calibrated")), " " + S(st.text)));
        else if (st.status === "refused") {
          row.push(h("span", null, badge("warn", "!", T("page.calibration.refused")), " " + S(st.text)));
        } else row.push(h("span", null, badge("neutral", "–", S(st.text))));
        // A channel calibrated on one test can have had another refused.
        (st.refused || []).forEach(function (x) {
          refusals.push(named(T("page.calibration.where", { name: CL(c), model: ML(m) }),
            T("page.calibration.set_aside", { test: x.test, reason: S(x.reason) })));
        });
      });
      rows.push(row);
    });
    MODELS.forEach(function (m) {
      ((DATA.calibration && DATA.calibration[m] && DATA.calibration[m].set_aside) || []).forEach(function (x) {
        refusals.push(named(ML(m), T("page.calibration.set_aside", { test: x.test, reason: S(x.reason) })));
      });
    });
    var calibrated = MODELS.map(function (m) {
      var cc = PM[m].health.calibrated_channels || [];
      return named(ML(m), cc.length ? commas(cc.map(CL)) : T("page.none"));
    });
    return card(T("page.calibration.card"),
      takeaway(T("page.calibration.line", { list: clauses(calibrated) })),
      table(heads(["channel"]).concat(MODELS.map(ML)), rows),
      refusals.length ? h("div", null, h("strong", { text: T("page.calibration.aside_title") }), plainList(refusals)) : null,
      h("p", { class: "note", text: T("page.calibration.note") }));
  }

  // ------------------------------------------------------------ Evidence grades

  // 0.12.1: each channel's four answers (docs/design/grades_wording.md). The
  // words come from Python (dashboard.four_answers_payload); the chip shows
  // the letter and the word, never colour alone. Cards stay flat: they are
  // content, not controls.
  var LETTER_KIND = { A: "good", B: "neutral", C: "warn", D: "bad" };
  function graded() {
    return allChannels.filter(function (c) { var g = DATA.grades.channels[c]; return g && g.questions; });
  }
  function renderGrades(panel) {
    var G = DATA.grades;
    append(panel, [
      h("h2", { text: tabTitle("grades") }),
      h("p", { class: "lede", text: S(G.standing) + L.format.between_sentences + T("page.grades.lede") }),
      aloneNote(), leftOutNote()
    ].concat(graded().map(function (c) {
      var g = G.channels[c];
      var rows = g.questions.map(function (a) {
        return [S(a.question),
          h("span", { class: "answer" }, badge(LETTER_KIND[a.letter] || "neutral", a.letter, ""),
            h("span", { text: a.reason ? named(S(a.answer), S(a.reason)) : S(a.answer) })),
          S(a.fix),
          h("details", null, h("summary", { text: T("page.grades.found") }),
            h("p", { text: S(a.found) }), h("p", { class: "note", text: S(a.evidence) }))];
      });
      return card(CL(c) + " · " + commas([g.roi, S(g.grade_words)]),
        takeaway(g.buying_text),
        g.steps.map(function (s) { return h("p", { class: "step", text: S(s[0]) + " " + S(s[1]) }); }),
        h("div", { class: "answers" }, table(heads(["question", "answer", "fix", "evidence"]), rows, [], true, [1, 2, 3])));
    })));
  }

  // Fix 5: the experiments register, worded as the report's A15.
  function renderRegister(panel) {
    var R = DATA.register;
    var status = { used: ["good", "✓"], "not graded": ["neutral", "–"], "not used": ["neutral", "–"] };
    var lift = R.rows.some(function (r) { return r.counted; }) ? "lift_outcome" : "lift_revenue";
    append(panel, [
      h("h2", { text: T("page.register.title") }),
      h("p", { class: "lede", text: S(R.headline) + L.format.between_sentences + T("page.register.lede") }),
      card(null, table(heads(["test", "region", "start", "lift", lift, "status", "why", "calibrates"]),
        R.rows.map(function (r) {
          var look = status[r.status] || ["warn", "!"];
          return [S(r.test), S(r.regions), r.weeks ? brackets(r.start, T("page.weeks", { n: r.weeks })) : String(r.start),
            r.lift_pct_range ? brackets(S(r.lift_pct), S(r.lift_pct_range)) : S(r.lift_pct),
            r.lift === null || r.lift === undefined ? NA : r.lift_ci
              ? brackets(money(r.lift, r.currency), range(r.lift_ci, function (v) { return money(v, r.currency); })) : money(r.lift, r.currency),
            badge(look[0], look[1], T("page.register." + (status[r.status] ? r.status.replace(" ", "_") : "set_aside"))),
            S(r.why), r.calibrated.length ? commas(r.calibrated.map(S)) : T("page.register.no_model")];
        }), [3, 4], true))
    ]);
  }

  // ------------------------------------------------------------ Response curves

  var curveModel = DATA.default_model;
  function renderCurves(panel) {
    append(panel, [
      h("h2", { text: tabTitle("curves") }),
      h("p", { class: "lede", text: T("page.curves.lede", { bands: bandNote() }) }),
      MODELS.length > 1 ? h("div", { class: "controls" }, modelSelect("curve-model", function (m) {
        curveModel = m; drawCurves(); }, curveModel)) : null,
      h("div", { id: "curves" })
    ]);
    drawCurves();
  }
  // The tools' note names the channel by its key ("tv's curve …").
  function shapeNote(c, note) {
    if (S(note) !== note) return S(note);
    return note.indexOf(c) === 0 ? CL(c) + note.slice(c.length) : note;
  }
  function drawCurves() {
    var box = document.getElementById("curves");
    Object.keys(builders).forEach(function (id) {
      if (id.indexOf("chart-curve-") !== 0) return;
      delete builders[id];
      var old = HAS_CHART && Chart.getChart(document.getElementById(id));
      if (old) old.destroy();
    });
    box.textContent = "";
    var m = curveModel, curves = PM[m].curves, spent = cur(m), brought = outcomeCur(m);
    append(box, [
      TK.curves[m] ? takeaway(TK.curves[m]) : null,
      h("div", { class: "grid" }, Object.keys(curves).sort().map(function (c) {
        var k = curves[c], r = PM[m].roi[c];
        var line = T("page.curves.line", { name: CL(c), spend: money(k.current_spend, spent),
          outcome: money(k.current_outcome, brought), mroi: perUnit(m)(r.mroi) });
        var id = "chart-curve-" + c.replace(/[^a-z0-9_-]/gi, "_");
        var rows = k.spend.filter(function (_, i) { return i % 5 === 0 || i === k.spend.length - 1; }).map(function (s) {
          var i = k.spend.indexOf(s);
          return [money(s, spent), money(k.middle[i], brought),
            k.lower ? between(money(k.lower[i], brought), money(k.upper[i], brought)) : NA];
        });
        var shape = r.curve_shape;
        return card(CL(c) + " · " + curveGrade(c), h("p", { class: "takeaway", text: line }),
          raiseText(c) ? h("p", { class: "note", text: T("page.curves.raise", { grade: gradeText(c, "curve"), raise: raiseText(c) }) }) : null,
          alsoText(c) ? h("p", { class: "note", text: T("page.curves.limits", { grade: gradeText(c, "curve"), set_by: setByText(c), also: alsoText(c) }) }) : null,
          // Loud when the estimate itself is S-shaped; a quiet note when
          // only some draws are.
          shape ? h("p", { class: shape.concave ? "note" : "note warn", text: (shape.concave ? "" : "⚠ ") + shapeNote(c, shape.note) }) : null,
          chartBox(id, T("page.curves.chart", { name: CL(c), model: ML(m), line: line }), "short"),
          dataTable([T("page.col.spend"), T("page.incremental", { outcome: outcomeOf(m) }), T("page.col.interval")], rows, [0, 1, 2]));
      }))
    ]);
    Object.keys(curves).forEach(function (c) {
      var id = "chart-curve-" + c.replace(/[^a-z0-9_-]/gi, "_");
      makeChart(id, function () { return curveConfig(m, c); });
    });
  }
  // "lower" is a band's lower edge: drawn, never named (no legend, no tooltip).
  function curveConfig(m, c) {
    var k = PM[m].curves[c], spent = cur(m), brought = outcomeCur(m), colour = channelColour(c);
    var xy = function (ys) { return k.spend.map(function (s, i) { return { x: s, y: ys[i] }; }); };
    var datasets = [];
    if (k.lower) {
      datasets.push({ label: "lower", data: xy(k.lower), borderWidth: 0, pointRadius: 0, fill: false });
      datasets.push({ label: intervalName(m), data: xy(k.upper), borderWidth: 0, pointRadius: 0,
        fill: "-1", backgroundColor: colour + "40", pointStyle: "rect" });
    }
    datasets.push({ label: brackets(T("page.estimate"), curveGrade(c)), data: xy(k.middle), borderColor: colour, backgroundColor: colour, borderWidth: 2.5,
      pointRadius: 0, fill: false, pointStyle: "line" });
    datasets.push({ label: T("page.curves.current"), data: [{ x: k.current_spend, y: k.current_outcome }], showLine: false,
      pointStyle: "triangle", pointRadius: 9, pointBackgroundColor: css("--text"), pointBorderColor: css("--panel") });
    return {
      type: "line",
      data: { datasets: datasets },
      options: {
        parsing: true,
        interaction: { mode: "nearest", intersect: false },
        scales: {
          x: { type: "linear", min: 0, max: k.max_curve_spend, title: { display: true, text: T("page.col.spend") },
               ticks: { callback: function (v) { return money(v, spent); }, maxTicksLimit: 6 } },
          y: { beginAtZero: true, ticks: { callback: function (v) { return money(v, brought); }, maxTicksLimit: 6 } }
        },
        plugins: {
          legend: { display: true, position: "bottom", labels: { boxWidth: 12, usePointStyle: true,
            filter: function (it) { return it.text !== "lower"; } } },
          tooltip: { filter: function (it) { return it.dataset.label !== "lower"; },
            callbacks: { title: function (its) { return T("page.col.spend") + " " + money(its[0].parsed.x, spent); },
              label: function (it) { return named(it.dataset.label, money(it.parsed.y, brought)); } } }
        }
      }
    };
  }

  // ------------------------------------------------------------ Scenario planner

  var scenarioModel = DATA.default_model, scenarioSpend = {};
  function renderScenario(panel) {
    append(panel, [
      h("h2", { text: tabTitle("scenario") }),
      h("p", { class: "lede", text: S(TK.scenario) }),
      MODELS.length > 1 ? h("div", { class: "controls" }, modelSelect("scenario-model", function (m) {
        scenarioModel = m; buildSliders(); }, scenarioModel)) : null,
      h("div", { class: "grid" },
        card(T("page.scenario.spend"), h("div", { class: "sliders", id: "sliders" }),
          h("div", { class: "controls", style: "margin-top:14px" },
            h("button", { type: "button", class: "btn", text: T("page.scenario.reset"),
              onclick: function () { buildSliders(); } }))),
        card(T("page.scenario.result"), h("div", { id: "scenario-out", "aria-live": "polite" }))),
      card(T("page.scenario.by_channel"), h("p", { class: "takeaway", id: "scenario-take" }),
        chartBox("chart-scenario", T("page.scenario.chart"), "short"),
        h("div", { id: "scenario-table" })),
      h("p", { class: "note", text: T("page.scenario.note") })
    ]);
    buildSliders();
  }
  function buildSliders() {
    var m = scenarioModel, inputs = PM[m].scenario, model = new MMM.Model(inputs), cur = inputs.currency;
    var box = document.getElementById("sliders");
    box.textContent = "";
    scenarioSpend = model.currentSpend();
    model.sorted.forEach(function (c) {
      var current = inputs.channels[c].spend, top = Math.max(model.maxCurveSpend(c), current) * 1.0;
      var id = "slider-" + c.replace(/[^a-z0-9_-]/gi, "_");
      var val = h("div", { class: "val", id: id + "-val" });
      var input = h("input", { type: "range", id: id, min: "0", max: String(Math.round(top)),
        step: String(Math.max(1, Math.round(top / 200))), value: String(current),
        "aria-describedby": id + "-val",
        oninput: function (e) { scenarioSpend[c] = Number(e.target.value); update(); } });
      box.appendChild(h("div", { class: "slider-row" }, h("label", { for: id, text: CL(c) }), input, val));
    });
    function update() {
      var res = model.runScenario(scenarioSpend);
      model.sorted.forEach(function (c) {
        var id = "slider-" + c.replace(/[^a-z0-9_-]/gi, "_"), current = inputs.channels[c].spend;
        var v = scenarioSpend[c], el = document.getElementById(id + "-val");
        el.textContent = "";
        append(el, [money(v, cur), h("small", { text: T("page.scenario.against", { change: current ? signedPct(v / current - 1) : "",
          current: money(current, cur) }) + (v > model.maxCurveSpend(c) ? " · " + T("page.scenario.beyond") : "") })]);
        document.getElementById(id).setAttribute("aria-valuetext", money(v, cur));
      });
      showScenario(res, cur, m);
    }
    update();
  }
  var lastScenario = null;
  // How sure a gain is, for the sentences: a count of models, a share of draws, or neither.
  function sureness(models, share) {
    return { how: models ? "models" : share === undefined ? "none" : "draws", count: models && models.count, of: models && models.of,
      share: share === undefined ? "" : pct(share) };
  }
  function showScenario(res, cur, m) {
    lastScenario = { res: res, cur: outcomeCur(m), m: m };
    var out = document.getElementById("scenario-out");
    out.textContent = "";
    var p = res.probability_change_positive, signed = function (v) { return signedMoney(v, outcomeCur(m)); };
    var dSpend = res.total_scenario_spend - res.total_current_spend;
    var changed = res.channels.some(function (r) { return r.scenario_spend !== r.current_spend; });
    // Revenue can rise by less than the extra spend: once the total changes,
    // what is left after it is shown beside the change in revenue.
    var net = res.spend_change && res.net_change !== undefined;
    var netGain = res.models_with_net_gain ? kOfN(res.models_with_net_gain)
      : res.probability_net_positive === undefined ? null : pct(res.probability_net_positive);
    append(out, [
      h("div", { class: "kpis" },
        kpi(T("page.scenario.total"), money(res.total_scenario_spend, cur),
          dSpend ? T("page.scenario.against", { change: signedMoney(dSpend, cur), current: T("page.scenario.current") }) : T("page.scenario.same"), true),
        kpi(T("page.scenario.change_in", { outcome: outcomeOf(m) }), signed(res.total_change),
          res.total_change_ci && range(res.total_change_ci, signed)),
        kpi(T(isRange(m) ? "page.models_gain" : "page.p_gain"), !changed ? NA : gainText(res)),
        net ? kpi(T(res.spend_change > 0 ? "page.scenario.after_extra" : "page.scenario.with_saved"), signed(res.net_change),
          res.net_change_ci && range(res.net_change_ci, signed)) : null,
        net && netGain ? kpi(T(isRange(m) ? "page.scenario.models_gain_after" : "page.scenario.p_gain_after"), netGain) : null,
        kpi(T("page.scenario.roi"), perUnit(m)(res.scenario_roi))),
      res.spend_change && res.net_change === undefined ? h("p", { class: "note warn",
        text: T("page.scenario.not_revenue", { change: signedMoney(res.spend_change, cur), count: counted(m) }) }) : null,
      h("p", { class: "note", text: isRange(m) ? T("page.scenario.how_models", { n: nDraws(m) })
        : p === undefined ? T("page.scenario.how_none") : T("page.scenario.how_draws", { n: nDraws(m) }) })
    ]);

    var rows = res.channels.map(function (r) {
      return [CL(r.channel), money(r.current_spend, cur), money(r.scenario_spend, cur), signed(r.change),
        r.change_ci ? range(r.change_ci, signed) : NA];
    });
    (res.interactions || []).forEach(function (r) {
      rows.push([pairLabel(r.channels), "", "", signed(r.change), r.change_ci ? range(r.change_ci, signed) : NA]);
    });
    var box = document.getElementById("scenario-table");
    box.textContent = "";
    box.appendChild(table(heads(["channel", "current_spend", "scenario_spend", "outcome_change", "interval"]), rows, [1, 2, 3, 4]));
    var take = T("page.scenario.nothing");
    if (changed) {
      take = T("page.scenario.take", Object.assign({ outcome: outcomeOf(m), change: signed(res.total_change) },
        sureness(res.models_with_gain, p)));
      if (net) take += L.format.between_sentences + T("page.scenario.net", Object.assign(
        { more: res.spend_change > 0, spend: money(Math.abs(res.spend_change), cur), net: signed(res.net_change) },
        sureness(res.models_with_net_gain, res.probability_net_positive)));
    }
    document.getElementById("scenario-take").textContent = take;
    if (!HAS_CHART) return;
    var canvas = document.getElementById("chart-scenario"), chart = Chart.getChart(canvas);
    var cfg = scenarioConfig();
    if (chart && chart.data.labels.join() === cfg.data.labels.join()) {
      chart.data.datasets = cfg.data.datasets; chart.update("none");
    } else makeChart("chart-scenario", scenarioConfig);
    builders["chart-scenario"] = scenarioConfig;
  }
  function scenarioConfig() {
    var res = lastScenario.res, cur = lastScenario.cur;
    // Keep the axis readable at "no change": at least ±2% of today's outcome.
    var span = 0.02 * Math.abs(res.total_current_incremental_outcome) || 1;
    var rows = res.channels.map(function (r) { return { label: CL(r.channel), key: r.channel, change: r.change, ci: r.change_ci }; });
    (res.interactions || []).forEach(function (r) { rows.push({ label: T("page.synergy"), key: "synergy", change: r.change, ci: r.change_ci }); });
    var colours = rows.map(function (r) { return r.key === "synergy" ? OI.yellow : channelColour(r.key); });
    return {
      type: "bar",
      data: { labels: rows.map(function (r) { return r.label; }), datasets: [
        { type: "line", label: T("page.change"), data: rows.map(function (r) { return r.change; }), showLine: false,
          pointStyle: "circle", pointRadius: 6, pointBackgroundColor: colours, pointBorderColor: css("--panel"), order: 0 },
        { type: "bar", label: T("page.interval"), data: rows.map(function (r) { return r.ci || [r.change, r.change]; }),
          backgroundColor: colours.map(function (c) { return c + "66"; }), borderColor: colours, borderWidth: 1,
          barThickness: 6, borderSkipped: false, order: 1 }
      ] },
      options: {
        indexAxis: "y", animation: false,
        scales: { x: { suggestedMin: -span, suggestedMax: span,
                       ticks: { callback: function (v) { return signedMoney(v, cur); }, maxTicksLimit: 7 },
                       title: { display: true, text: T("page.col.outcome_change") } }, y: { grid: { display: false } } },
        plugins: { legend: { display: false },
          tooltip: { filter: function (it) { return it.datasetIndex === 0; },
            callbacks: { label: function (it) { var r = rows[it.dataIndex];
              return r.ci ? brackets(signedMoney(r.change, cur), range(r.ci, function (v) { return signedMoney(v, cur); })) : signedMoney(r.change, cur); } } } }
      },
      plugins: [refLine(0, T("page.no_change"))]
    };
  }

  // ------------------------------------------------------------ Optimiser

  var optModel = DATA.default_model,
    optLimit = DATA.default_optimizer_limit || DATA.optimizer_limits[1] || DATA.optimizer_limits[0];
  function limitLabel(k) {
    if (k === "grade") return T("page.optimiser.by_grade");
    return k === "none" ? T("page.optimiser.no_limit") : "±" + pct(Number(k));
  }
  function renderOptimiser(panel) {
    append(panel, [
      h("h2", { text: tabTitle("optimiser") }),
      h("p", { class: "lede", text: T("page.optimiser.lede") }),
      h("div", { class: "controls" },
        MODELS.length > 1 ? modelSelect("opt-model", function (m) { optModel = m; drawOptimiser(); }, optModel) : null,
        h("span", { class: "controls", style: "margin:0" }, h("span", { id: "limit-label", text: T("page.optimiser.limit"), style: "color:var(--muted);font-size:.9rem" }),
          h("div", { class: "seg", role: "group", "aria-labelledby": "limit-label" }, DATA.optimizer_limits.map(function (k) {
            return h("button", { type: "button", "data-limit": k, "aria-pressed": k === optLimit ? "true" : "false",
              text: limitLabel(k),
              onclick: function () {
                optLimit = k;
                document.querySelectorAll("[data-limit]").forEach(function (b) {
                  b.setAttribute("aria-pressed", b.getAttribute("data-limit") === k ? "true" : "false"); });
                drawOptimiser();
              } });
          })))),
      h("div", { id: "optimiser" })
    ]);
    drawOptimiser();
  }
  var PLANS = ["mean", "p10"];      // best on average, cautious
  // The plan's limit note with the page's channel names (the payload's
  // limit_notes; the plan itself stays as the tools give it).
  function limitNote(m, key) {
    var byLimit = (DATA.limit_notes || {})[m] || {};
    return S((byLimit[optLimit] || {})[key] || null);
  }

  function planCard(m, key, o) {
    var sc = o.optimizer.scores || {}, signed = function (v) { return signedMoney(v, outcomeCur(m)); };
    var rows = o.channels.map(function (r) {
      return [CL(r.channel), money(r.current_spend, cur(m)), money(r.scenario_spend, cur(m)),
        r.current_spend ? signedPct(r.scenario_spend / r.current_spend - 1) : NA,
        signed(r.change), r.change_ci ? range(r.change_ci, signed) : NA];
    });
    (o.interactions || []).forEach(function (r) {
      rows.push([pairLabel(r.channels), "", "", "", signed(r.change), r.change_ci ? range(r.change_ci, signed) : NA]);
    });
    return card(T("page.plan." + key),
      h("p", { class: "note", text: key === "mean" ? T("page.plan.mean_note")
        : T("page.plan.p10_note", { models: isRange(m), n: nDraws(m) }) }),
      h("div", { class: "kpis" },
        kpi(T("page.plan.gain"), signed(o.total_change), o.total_change_ci && range(o.total_change_ci, signed)),
        kpi(T(isRange(m) ? "page.models_gain" : "page.p_gain"), gainText(o)),
        kpi(T("page.plan.p10_gain"), sc.p10_gain === undefined ? NA : signed(sc.p10_gain)),
        kpi(T("page.plan.roi"), perUnit(m)(o.scenario_roi))),
      o.optimizer.warning ? h("p", { class: "note warn", text: S(o.optimizer.warning) }) : null,
      limitNote(m, key) ? h("p", { class: "note", text: limitNote(m, key) }) : null,
      dataTable(heads(["channel", "current", "recommended", "change", "outcome_effect", "interval"]), rows, [1, 2, 3, 4, 5]),
      h("p", { class: "note", text: T("page.plan.method", { method: S(o.optimizer.method) }) }));
  }
  function drawOptimiser() {
    var m = optModel, plans = PM[m].optimizer[optLimit], box = document.getElementById("optimiser");
    box.textContent = "";
    var keys = PLANS.filter(function (k) { return plans[k]; });
    append(box, [
      card(null, takeaway(TK.optimizer[m][optLimit]),
        h("div", { class: "kpis" }, kpi(T("page.optimiser.budget"), money(plans.mean.optimizer.total_budget, cur(m))))),
      card(T("page.optimiser.card"),
        h("div", { class: "legend", "aria-hidden": "true" },
          h("span", null, swatch(css("--muted")), T("page.optimiser.current")),
          h("span", null, swatch(modelColour(MODELS.indexOf(m))), T("page.optimiser.best")),
          keys.length > 1 ? h("span", null, swatch(OI.orange), T("page.optimiser.cautious")) : null),
        chartBox("chart-opt", T("page.optimiser.chart", { line: S(TK.optimizer[m][optLimit]) }), "short")),
      h("div", { class: "grid" }, keys.map(function (k) { return planCard(m, k, plans[k]); })),
      keys.length < 2 ? h("p", { class: "note", text: T("page.optimiser.one_plan") }) : null
    ]);
    makeChart("chart-opt", function () { return optConfig(m); });
  }
  function cur(m) { return PM[m].summary.currency; }
  function optConfig(m) {
    var plans = PM[m].optimizer[optLimit], o = plans.mean, c = cur(m), colour = modelColour(MODELS.indexOf(m));
    var datasets = [
      { label: T("page.optimiser.current"), data: o.channels.map(function (r) { return r.current_spend; }),
        backgroundColor: css("--muted") + "99", borderWidth: 0 },
      { label: T("page.optimiser.best"), data: o.channels.map(function (r) { return r.scenario_spend; }),
        backgroundColor: colour + "55", borderColor: colour, borderWidth: 2 }];
    if (plans.p10) datasets.push({ label: T("page.optimiser.cautious"), data: plans.p10.channels.map(function (r) { return r.scenario_spend; }),
      backgroundColor: OI.orange + "33", borderColor: OI.orange, borderWidth: 2, borderDash: [4, 3] });
    return {
      type: "bar",
      data: { labels: o.channels.map(function (r) { return CL(r.channel); }), datasets: datasets },
      options: {
        indexAxis: "y",
        scales: { x: { beginAtZero: true, ticks: { callback: function (v) { return money(v, c); }, maxTicksLimit: 6 } },
                  y: { grid: { display: false } } },
        plugins: { legend: { display: false },
          tooltip: { callbacks: { label: function (it) { return named(it.dataset.label, money(it.raw, c)); } } } }
      }
    };
  }

  // ------------------------------------------------------------ Comparison

  function renderCompare(panel) {
    var c = DATA.compare;
    // Not every model on the page: one fitted on prepared data is left out (issue 168).
    var compared = c.models.map(function (m) { return m.model; });
    var chanRows = c.channels.map(function (r) {
      var row = [CL(r.channel), agreeBadge(r.verdict)];
      compared.forEach(function (m) {
        var x = r.models[m], f = perUnit(m);
        // The median, as every return on the page; roi is the exported point.
        var v = x && f(x.roi_median === undefined ? x.roi : x.roi_median);
        row.push(x ? (x.roi_ci ? brackets(v, range(x.roi_ci, f)) : v) : "—");
      });
      row.push(r.roi_overlap === undefined ? NA : pct(r.roi_overlap));
      var why = [S(r.reason)];
      if (r.pairwise) {
        why.push(T("page.compare.pairs", { list: clauses(Object.keys(r.pairwise).map(function (k) {
          var pair = k.split(" vs ").map(ML);
          return T("page.compare.pair", { a: pair[0], b: pair[1], verdict: agreement(r.pairwise[k]) }); })) }));
        if (r.outlier) why.push(T("page.compare.outlier", { model: ML(r.outlier) }));
      }
      row.push(why.join(L.format.between_sentences));
      return row;
    });
    var opposed = c.optimizer.channels.some(function (r) { return r.verdict === "conflict"; });
    var optRows = c.optimizer.channels.map(function (r) {
      var row = [CL(r.channel), agreeBadge(r.verdict)];
      compared.forEach(function (m) {
        if (!r.directions[m]) { row.push("—"); return; }     // a model without every channel (0.12.4)
        var d = r.directions[m], arrow = d === "increase" ? "▲ " : d === "decrease" ? "▼ " : "■ ";
        var said = word("direction", d);
        row.push(arrow + (r.spend_change_pct && r.spend_change_pct[m] !== undefined ? brackets(said, signedPct(r.spend_change_pct[m])) : said));
      });
      return row;
    });
    var rank = DATA.compare_ranking || c.ranking;
    var fitRows = [];
    ["train", "test"].forEach(function (split) {
      if (!c.fit[split]) return;
      compared.forEach(function (m) {
        var f = c.fit[split][m];
        var bad = (c.fit.caveats && c.fit.caveats[m]) || holdoutBad(m);
        if (f) fitRows.push([flagged(T("page.split." + split) + " · " + ML(m), bad), num(f.r_squared), pct(f.mape, 1), pct(f.wmape, 1)]);
      });
    });
    var fitCaveats = c.fit.caveats ? Object.keys(c.fit.caveats).map(function (m) {
      return h("li", null, h("strong", { text: colon(ML(m)) }), " ", S(c.fit.caveats[m])); }) : [];
    append(panel, [
      h("h2", { text: tabTitle("compare") }),
      h("p", { class: "lede", text: S(DATA.compare_basis || c.basis) }),
      c.warnings.length ? h("div", { class: "note warn" }, h("strong", { text: colon(T("page.compare.before")) }), " ",
        plainList((DATA.compare_warnings || c.warnings).map(S))) : null,
      card(T("page.compare.plain"), takeaway(TK.compare), h("p", { class: "summary-text", text: S(DATA.compare_summary || c.summary) })),
      card(T("page.compare.agree"),
        h("p", { class: "note", text: T("page.compare.key") }),
        table(heads(["channel", "verdict"]).concat(compared.map(function (m) {
          return flagged(T("page.compare.model_roi", { model: ML(m) }), holdoutBad(m)); })).concat(heads(["overlap", "why"])), chanRows,
          compared.map(function (_, i) { return i + 2; }).concat([compared.length + 2]))),
      h("div", { class: "grid" },
        card(T("page.compare.ranking"),
          takeaway(rank.same_order ? T("page.compare.same_order", { n: compared.length }) :
            T("page.compare.other_order", { swaps: rank.swapped_pairs.length > 0,
              pairs: clauses(rank.swapped_pairs.map(function (p) { return L.join(p.map(CL)); })) })),
          h("ol", { class: "plain" }, compared.map(function (m) {
            return h("li", null, h("strong", { text: colon(flagged(ML(m), holdoutBad(m))) }), " ",
              rank.by_roi[m].map(CL).join(" > "));
          }))),
        card(T("page.compare.advice"),
          optRows.length ? takeaway(T(opposed ? "page.compare.opposed" : "page.compare.same_way")) : null,
          optRows.length ? table(heads(["channel", "verdict"]).concat(compared.map(ML)), optRows) : null,
          h("p", { class: "note", text: S(c.optimizer.note) }))),
      fitRows.length ? card(T("page.compare.fit"),
        h("p", { class: "note", text: c.fit.holdout_window && c.fit.holdout_window.dates
          ? named(T("page.health.holdout"), dates(c.fit.holdout_window.dates)) : "" }),
        table(heads(["split_model", "r2", "mape", "wmape"]), fitRows, [1, 2, 3]),
        fitCaveats.length ? h("div", { class: "note warn" }, h("strong", { text: colon(T("page.compare.not_clean")) }), " ",
          h("ul", { class: "plain" }, fitCaveats)) : null) : null
    ]);
  }

  // ------------------------------------------------------------ Other evidence
  // A no-media forecast benchmark and an MTA cross-check: evidence beside the
  // MMMs, never part of the comparison's verdicts.

  function methodLabel(m) {
    if (L.has("page.method." + m)) return T("page.method." + m);
    return m.replace(/_/g, " ").replace(/^markov\b/, "Markov").replace(/^shapley\b/, "Shapley");
  }
  function mediaBadge(v) {
    if (v === "better") return badge("good", "✓", T("page.media.better"));
    if (v === "about the same") return badge("warn", "!", T("page.media.same"));
    if (v === "worse") return badge("bad", "✕", T("page.media.worse"));
    return badge("neutral", "?", S(v) || NA);
  }
  function renderEvidence(panel) {
    var ev = DATA.evidence;
    append(panel, [
      h("h2", { text: tabTitle("evidence") }),
      h("p", { class: "lede", text: T("page.evidence.lede") }),
      ev.benchmarks.map(benchmarkCard),
      ev.mta.map(mtaCard)
    ]);
    ev.benchmarks.forEach(function (b, i) { makeChart("chart-bench-" + i, function () { return benchConfig(b); }); });
    ev.mta.forEach(function (x, i) { makeChart("chart-mta-" + i, function () { return mtaConfig(x); }); });
  }
  function benchmarkCard(b, i) {
    var cur = b.counted ? "" : b.currency, rows = [];
    MODELS.forEach(function (m) {
      var a = b.models[m];
      rows.push([flagged(ML(m), holdoutBad(m)), a.mmm ? pct(a.mmm.mape, 1) : NA, a.mmm ? num(a.mmm.r_squared) : NA,
        a.comparable ? mediaBadge(a.verdict) : badge("neutral", "?", T("page.media.not_comparable")),
        a.comparable ? signedPct(a.mape_improvement) : "",
        [a.text, a.weeks_compared, a.weeks_note, a.holdout_caveat].filter(Boolean).map(S).join(L.format.between_sentences)]);
    });
    var test = b.primary.fit.test;
    rows.push([S(b.primary.label), pct(test.mape, 1), num(test.r_squared), T("page.bench.benchmark"), "", T("page.bench.controls")]);
    if (b.secondary) {
      var s2 = b.secondary.fit.test;
      rows.push([S(b.secondary.label), pct(s2.mape, 1), num(s2.r_squared), T("page.bench.context"), "", T("page.bench.history")]);
    }
    var fcRows = b.forecast.map(function (r) {
      var row = [r.date, money(r.actual, cur)];
      MODELS.forEach(function (m) {
        var p = (b.models[m].predictions || []).filter(function (x) { return x.date === r.date; })[0];
        row.push(p ? money(p.predicted, cur) : "—");
      });
      row.push(money(r.forecast, cur), between(money(r.lower, cur), money(r.upper, cur)));
      return row;
    });
    var notes = b.notes || {};
    return card(T("page.bench.card", { n: b.forecast.length, dates: dates(b.holdout_window.dates) }),
      takeaway(b.takeaway),
      chartBox("chart-bench-" + i, T("page.bench.chart", { level: pct(b.interval_level), line: S(b.takeaway) })),
      table(heads(["forecast", "holdout_mape", "holdout_r2", "no_media", "mape_change", "reading"]), rows, [1, 2, 4]),
      dataTable(heads(["week", "actual"]).concat(MODELS.map(ML)).concat([T("page.bench.forecast"), levelInterval(b.interval_level)]),
        fcRows, MODELS.map(function (_, k) { return k + 1; }).concat([MODELS.length + 2, MODELS.length + 3])),
      h("p", { class: "note", text: [T("page.bench.note", { dotted: !!b.secondary, name: b.name, engine: b.engine }),
        S(notes.data), S(notes.convergence)].filter(Boolean).join(L.format.between_sentences) }));
  }
  // An interval (noTip) has no line in the tooltip.
  function benchConfig(b) {
    var cur = b.counted ? "" : b.currency, labels = b.forecast.map(function (r) { return r.date; });
    var grey = css("--muted"), datasets = [
      { label: "lower", data: b.forecast.map(function (r) { return r.lower; }), borderWidth: 0, pointRadius: 0, fill: false, noTip: true },
      { label: T("page.bench.interval", { level: pct(b.interval_level) }), data: b.forecast.map(function (r) { return r.upper; }),
        borderWidth: 0, pointRadius: 0, fill: "-1", backgroundColor: grey + "33", pointStyle: "rect", noTip: true },
      { label: T("page.bench.forecast"), data: b.forecast.map(function (r) { return r.forecast; }), borderColor: grey,
        backgroundColor: grey, borderDash: [6, 4], borderWidth: 2, pointRadius: 0, pointStyle: "line" }
    ];
    if (b.secondary) datasets.push({ label: T("page.bench.arima"), data: b.forecast.map(function (r) { return r.forecast_arima; }),
      borderColor: grey, backgroundColor: grey, borderDash: [2, 3], borderWidth: 1.5, pointRadius: 0, pointStyle: "line" });
    MODELS.forEach(function (m, mi) {
      var by = {};
      (b.models[m].predictions || []).forEach(function (p) { by[p.date] = p.predicted; });
      if (!Object.keys(by).length) return;
      datasets.push({ label: flagged(ML(m), holdoutBad(m)),
        data: labels.map(function (d) { return by[d] === undefined ? null : by[d]; }),
        borderColor: modelColour(mi), backgroundColor: modelColour(mi), borderWidth: 1.5,
        pointStyle: MODEL_SHAPES[mi % 4], pointRadius: 5 });
    });
    datasets.push({ label: T("page.col.actual"), data: b.forecast.map(function (r) { return r.actual; }), borderColor: css("--text"),
      backgroundColor: css("--text"), borderWidth: 3, pointRadius: 3, pointStyle: "circle" });
    return {
      type: "line",
      data: { labels: labels, datasets: datasets },
      options: {
        interaction: { mode: "index", intersect: false },
        scales: { y: { ticks: { callback: function (v) { return money(v, cur); }, maxTicksLimit: 6 } },
                  x: { grid: { display: false } } },
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 12, usePointStyle: true,
            filter: function (it) { return it.text !== "lower"; } } },
          tooltip: { filter: function (it) { return !it.dataset.noTip; },
            callbacks: { label: function (it) { return named(it.dataset.label, money(it.parsed.y, cur)); } } }
        }
      }
    };
  }
  // What MTA credits per unit of spend, as each model's ROI is compared with it
  // (evidence.mta_crosscheck): revenue for a model of revenue, else conversions.
  var OF_REVENUE = MODELS.filter(function (m) {
    return !counted(m) && PM[m].summary.outcome.trim().toLowerCase() === "revenue"; }).length;
  var MTA_WHAT = OF_REVENUE === MODELS.length ? "money" : OF_REVENUE ? "both" : "count";
  var MTA_COLS = { money: ["mta_roas"], count: ["mta_conversions"], both: ["mta_roas", "mta_conversions"] }[MTA_WHAT];
  function mtaCard(x, i) {
    var c = x.crosscheck, rows = [], n = 0;
    c.channels.forEach(function (r) {
      if (!r.measurable) {
        rows.push([CL(r.channel), "—", "—"].concat(MTA_COLS.map(function () { return "—"; }),
          MODELS.map(function () { return T("page.mta.unmeasured"); })));
        return;
      }
      c.methods.forEach(function (meth) {
        var a = r.mta[meth];
        if (!a) return;
        n++;
        var said = { mta_roas: num(a.roas), mta_conversions: digits(a.conversions_per_spend) };
        rows.push([CL(r.channel), methodLabel(meth), money(a.spend, x.currency)].concat(MTA_COLS.map(function (k) {
          return said[k]; }), MODELS.map(function (m) {
          var q = (r.ratio[meth] || {})[m];
          return q === undefined || q === null ? "—" : num(q) + "× · " + S(r.reading[meth][m]);
        })));
      });
    });
    var dark = c.channels.filter(function (r) { return !r.measurable; }).map(function (r) { return CL(r.channel); });
    return card(x.period ? brackets(T("page.mta.card"), period(x.period)) : T("page.mta.card"),
      h("div", { class: "note warn" }, h("strong", { text: colon(T("page.mta.care")) }), " ", plainList(c.caveats.map(S))),
      takeaway(c.summary_label),
      c.warnings_label.length ? h("ul", { class: "plain note" }, c.warnings_label.map(function (w) { return h("li", { text: S(w) }); })) : null,
      modelLegend(),
      chartBox("chart-mta-" + i, T("page.mta.chart", { what: MTA_WHAT, line: S(c.summary_label) }), n > 8 ? "tall" : null),
      dark.length ? h("p", { class: "note", text: T("page.mta.dark", { names: commas(dark), n: dark.length }) }) : null,
      table(heads(["channel", "method", "spend"].concat(MTA_COLS)).concat(MODELS.map(function (m) { return T("page.mta.ratio", { model: ML(m) }); })),
        rows, MTA_COLS.length > 1 ? [2, 3, 4] : [2, 3]),
      h("p", { class: "note", text: S(c.note) }));
  }
  function mtaConfig(x) {
    var c = x.crosscheck, labels = [], sets = MODELS.map(function () { return []; });
    c.channels.forEach(function (r) {
      if (!r.measurable) {
        labels.push(CL(r.channel) + " — " + T("page.mta.unmeasured"));
        sets.forEach(function (d) { d.push(null); });
        return;
      }
      c.methods.forEach(function (meth) {
        if (!r.mta[meth]) return;
        labels.push(CL(r.channel) + " · " + methodLabel(meth));
        MODELS.forEach(function (m, mi) {
          var q = (r.ratio[meth] || {})[m];
          sets[mi].push(q === undefined || q === null ? null : [1, q]);
        });
      });
    });
    return {
      type: "bar",
      data: { labels: labels, datasets: MODELS.map(function (m, mi) {
        return { label: ML(m), data: sets[mi], backgroundColor: modelColour(mi) + "cc", borderColor: modelColour(mi),
          borderWidth: 1, borderSkipped: false, pointStyle: MODEL_SHAPES[mi % 4] };
      }) },
      options: {
        indexAxis: "y",
        scales: {
          x: { type: "logarithmic", min: 0.02, max: 5, title: { display: true, text: T("page.mta.axis", { what: MTA_WHAT }) },
               ticks: { callback: function (v) { return [0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5].indexOf(v) >= 0 ? L.marks(String(v)) + "×" : ""; } } },
          y: { grid: { display: false } }
        },
        plugins: {
          legend: { display: false },
          tooltip: { filter: function (it) { return it.raw !== null; },
            callbacks: { label: function (it) { return named(it.dataset.label, T("page.mta.tip", { ratio: num(it.raw[1]) })); } } }
        }
      },
      plugins: [refLine(1, T("page.mta.same"), true)]
    };
  }

  // ------------------------------------------------------------ Health

  function checksTable(checks, messages) {
    return table(heads(["check", "status", "message"]), checks.map(function (c, i) {
      return [S(c.name), statusBadge(c.status), S(messages[i])]; }));
  }
  function renderHealth(panel) {
    append(panel, [
      h("h2", { text: tabTitle("health") }),
      h("p", { class: "lede" }, T("page.health.lede"), L.format.between_sentences,
        // The definition as of the version that built the page, never main.
        h("a", { href: DATA.health_docs.href, rel: "noopener", text: T("page.health.docs", { version: DATA.health_docs.version }) }),
        L.format.stop),
      h("div", { class: "stack" }, MODELS.map(function (m) {
        var hh = PM[m].health, fitRows = [];
        Object.keys(hh.fit || {}).forEach(function (level) {
          // Data with one region: the "geo" rows repeat the national ones.
          if (level === "geo" && JSON.stringify(hh.fit.geo) === JSON.stringify(hh.fit.national)) return;
          ["all", "train", "test"].forEach(function (split) {
            var f = hh.fit[level][split];
            if (f) fitRows.push([flagged(word("level", level) + " · " + T("page.split." + split), split === "test" && holdoutBad(m)),
              num(f.r_squared), pct(f.mape, 1), pct(f.wmape, 1)]);
          });
        });
        var against = DATA.evidence ? DATA.evidence.benchmarks.map(function (b) { return b.models[m]; }).filter(Boolean) : [];
        var adds = against.filter(function (a) { return a.comparable; });
        return card(ML(m), takeaway(TK.health[m]),
          h("p", null, verdictBadge(hh.verdict), " ", S(hh.explanation)),
          adds.map(function (a) { return h("p", null, mediaBadge(a.verdict), " ", flagged(S(a.text), holdoutBad(m))); }),
          // A verdict that counts no forecast says so: it may only look better for that (issue 177).
          against.length && !adds.length ? h("p", null, badge("neutral", "?", T("page.media.not_comparable")), " ",
            T("page.health.not_compared", { model: ML(m), tab: T("page.tab.evidence") })) : null,
          hh.warnings.length ? h("div", null, h("strong", { text: T("page.health.warnings") }),
            plainList(PM[m].health_text.warnings.map(S))) : null,
          h("dl", { class: "meta" },
            hh.source ? [h("dt", { text: T("page.col.source") }), h("dd", { text: S(hh.source) })] : null,
            // Worded in Python from the shared standard's constants (fix 2).
            PM[m].standard.rhat_line ? [h("dt", { text: T("page.health.rhat") }), h("dd", { text: S(PM[m].standard.rhat_line) })] : null,
            [h("dt", { text: T("page.health.standard") }), h("dd", null, statusBadge(PM[m].standard.status),
              hh.convergence_standard ? " " + S(hh.convergence_standard) : null)],
            hh.health_score !== undefined && hh.health_score !== null ? [h("dt", { text: T("page.health.score") }), h("dd", { text: L.marks(String(hh.health_score)) })] : null,
            [h("dt", { text: T("page.health.holdout") }), h("dd", { text: hh.holdout_window && hh.holdout_window.dates
              ? dates(hh.holdout_window.dates) + (hh.holdout_caveat ? L.format.stop + L.format.between_sentences + S(hh.holdout_caveat) : "")
              : T(hh.holdout ? "page.yes" : "page.none") })]),
          hh.checks && hh.checks.length ? h("div", { style: "margin-top:12px" }, checksTable(hh.checks, PM[m].health_text.checks)) : null,
          fitRows.length ? h("div", { style: "margin-top:12px" },
            table(heads(["fit", "r2", "mape", "wmape"]), fitRows, [1, 2, 3])) : null,
          hh.notes ? h("p", { class: "note", text: PM[m].health_text.notes.map(S).join(L.format.between_sentences) }) : null);
      })),
      FAILED.length ? h("div", { class: "stack" }, FAILED.map(function (f) {
        // As the report's A17: the failing checks, never a result.
        return card(named(S(f.label), T("page.health.left_out")),
          h("p", null, verdictBadge("Not reliable"), " ", T("page.health.fails")),
          checksTable(f.checks, f.checks.map(function (c) { return c.message; })));
      })) : null
    ]);
  }

  // ------------------------------------------------------------ theme + boot

  var THEMES = ["auto", "light", "dark"];
  var themePref = "auto";
  try { themePref = localStorage.getItem("rapid-mmm-theme") || "auto"; } catch (e) { /* storage off */ }
  var mql = window.matchMedia("(prefers-color-scheme: dark)");
  // Crossing the phone width redraws the charts with that width's labels.
  window.matchMedia(NARROW).addEventListener("change", rebuildCharts);
  function applyTheme() {
    var dark = themePref === "dark" || (themePref === "auto" && mql.matches);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document.getElementById("theme-label").textContent = T("page.theme." + themePref);
    document.getElementById("theme-icon").textContent = themePref === "auto" ? "◐" : dark ? "☾" : "☀";
    document.getElementById("theme").setAttribute("aria-label", T("page.theme.button", { theme: themePref }));
  }
  document.getElementById("theme").addEventListener("click", function () {
    themePref = THEMES[(THEMES.indexOf(themePref) + 1) % THEMES.length];
    try { localStorage.setItem("rapid-mmm-theme", themePref); } catch (e) { /* storage off */ }
    applyTheme(); rebuildCharts();
  });
  if (mql.addEventListener) mql.addEventListener("change", function () { if (themePref === "auto") { applyTheme(); rebuildCharts(); } });

  // The template's own texts, which it holds in English for a page whose
  // scripts don't run.
  function setupTexts() {
    document.documentElement.setAttribute("lang", LANG);
    document.documentElement.setAttribute("dir", LANGS[LANG].dir);
    var title = document.getElementById("title");
    if (title.getAttribute("data-text")) document.title = title.textContent = T(title.getAttribute("data-text"));
    document.getElementById("skip").textContent = T("page.skip");
    document.getElementById("nochart").textContent = T("page.no_charts");
    document.getElementById("sections").setAttribute("aria-label", T("page.sections"));
    var credit = document.getElementById("foot").children[0];
    if (credit) {
      var link = credit.children[0], around = T("page.credit", { name: "\n" }).split("\n");
      credit.textContent = "";
      append(credit, [around[0], link, around[1]]);
    }
  }

  setupTexts();
  applyTheme();
  applyChartDefaults();
  document.getElementById("nochart").hidden = HAS_CHART;
  document.getElementById("subtitle").textContent = (HEALTH_ONLY ? T("page.subtitle.none")
    : T("page.subtitle.models", { n: MODELS.length, names: commas(MODELS.map(ML)) })) +
    (GEO ? " · " + T("page.subtitle.geo", { geo: GL(GEO) }) : GEOS.length ? " · " + T("page.level.national") : "");
  // 0.12.2: grades resting on one engine say so above every tab.
  if (!HEALTH_ONLY && DATA.grades && DATA.grades.one_engine) {
    append(document.getElementById("subtitle"), [" · ", h("strong", { class: "alone", text: S(DATA.grades.one_engine) })]);
  }
  // Above every tab: models exported as revenue whose outcome column says a
  // count, so the page shows them as one (issue 152).
  if (DATA.counted_note) {
    document.getElementById("counted").textContent = S(DATA.counted_note);
    document.getElementById("counted").hidden = false;
  }
  // Links to other pages (--link), under the subtitle; none by default.
  (function () {
    var box = document.getElementById("links");
    var links = RAW.links || [];
    if (!box) return;
    box.hidden = !links.length;
    links.forEach(function (l, i) {
      append(box, [i ? " · " : null, h("a", { href: l.href, text: l.text })]);
    });
  })();
  setupControls();
  document.getElementById("footer").textContent = T("page.footer", { generator: DATA.generator }) +
    (LANGS[LANG].review ? L.format.between_sentences + LANGS[LANG].review + L.format.stop : "");
  setupTabs();

  // Language, dataset and geo pickers: each reloads the page with ?lang= /
  // ?data= / ?geo=, keeping the others and the tab.
  function setupControls() {
    var box = document.getElementById("controls");
    if (!box) return;
    function go(data, geo, lang) {
      var q = new URLSearchParams();
      if (data) q.set("data", data);
      if (geo) q.set("geo", geo);
      if (lang !== TEXTS.opens_in) q.set("lang", lang);
      var qs = q.toString();
      location.href = location.pathname + (qs ? "?" + qs : "") + location.hash;
    }
    if (DATASETS && DATASETS.length > 1) {
      append(box, h("label", { class: "ctl" }, T("page.dataset") + " ",
        h("select", { id: "dataset-select", onchange: function (e) { go(e.target.value, null, LANG); } },
          DATASETS.map(function (d) { return h("option", { value: d.id, selected: d === DSET, text: d.label }); }))));
    }
    if (GEOS.length) {
      append(box, h("label", { class: "ctl" }, T("page.geo") + " ",
        h("select", { id: "geo-select", onchange: function (e) { go(DSET && DSET.id, e.target.value, LANG); } },
          [h("option", { value: "", selected: !GEO, text: T("page.all_geos") })].concat(
            GEOS.map(function (g) { return h("option", { value: g, selected: g === GEO, text: GL(g) }); })))));
    }
    // Each language by its own name, so a reader finds theirs in any of them.
    if (Object.keys(LANGS).length > 1) {
      append(box, h("label", { class: "ctl" }, T("page.language") + " ",
        h("select", { id: "language-select", onchange: function (e) { go(DSET && DSET.id, GEO, e.target.value); } },
          Object.keys(LANGS).map(function (code) {
            return h("option", { value: code, lang: code, selected: code === LANG, text: LANGS[code].name }); }))));
    }
  }
})();
