/* Dashboard UI. Every number shown comes from the embedded JSON (written by
 * dashboard.py from results.py / compare.py), except the scenario planner,
 * which runs mmm.js, the parity-tested port of results.run_scenario. */
(function () {
  "use strict";

  var RAW = JSON.parse(document.getElementById("mmm-data").textContent);
  var QS = new URLSearchParams(location.search);
  // Several datasets on one page: ?data=<id> picks one (default the first).
  var DATASETS = RAW.datasets || null;
  var DSET = DATASETS ? (DATASETS.filter(function (d) { return d.id === QS.get("data"); })[0] || DATASETS[0]) : null;
  var DATA = DSET ? DSET.payload : RAW;
  // A geo-level model: ?geo=<geo> shows that geo's curves, spend and synergy.
  var GEOS = DATA.geos || [];
  var GEO = GEOS.indexOf(QS.get("geo")) >= 0 ? QS.get("geo") : null;
  // A geo's name for the reader (the run file's region names); the key stays in ?geo=.
  function GL(g) { return (DATA.geo_labels || {})[g] || g; }
  var NATIONAL_PM = DATA.per_model;
  if (GEO) {
    var gp = DATA.geo_payloads[GEO];
    DATA = Object.assign({}, DATA, {
      models: DATA.models.filter(function (m) { return gp.models.indexOf(m.model) >= 0; }),
      per_model: gp.per_model, takeaways: gp.takeaways, limit_notes: gp.limit_notes,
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
  function ML(m) { return (DATA.labels.models || {})[m] || m; }
  function CL(c) { return (DATA.labels.channels || {})[c] || c; }
  function pairLabel(chs) { return "Synergy: " + chs.map(CL).join(" × "); }
  // Fix 4: a model whose holdout isn't clean says so beside every ROI and
  // fit figure, charts included. Fix 6: every channel number carries its
  // grade (ROI grade for ROI, curve grade for mROI and curves), or "not
  // graded". The words come from Python (dashboard.grades_payload).
  var HOLDOUT_FLAG = "holdout not clean";
  function holdoutBad(m) { var hh = NATIONAL_PM[m] && NATIONAL_PM[m].health; return !!hh && hh.holdout_clean === false; }
  // build_payload words every channel's grade, "not graded" included: one
  // source, so the page has no wording of its own here.
  function gradeText(c, kind) { return DATA.grades.channels[c][kind + "_text"]; }
  function raiseText(c) { return DATA.grades.channels[c].raise_text; }
  // What holds the grade (the cap that decides it), then any looser caps
  // that also apply, so a secondary cap never reads as the grade.
  function setByText(c) { return DATA.grades.channels[c].set_by_text; }
  function alsoText(c) { return DATA.grades.channels[c].also_text; }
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
    var bits = ["ROI " + gradeText(c, "roi"), "curve " + gradeText(c, "curve")];
    if (alsoText(c)) bits.push(setByText(c), alsoText(c));
    if (raiseText(c)) bits.push(raiseText(c));
    if (holdoutBad(m)) bits.push(HOLDOUT_FLAG);
    return bits.join("; ");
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

  var SYM = { USD: "$", CAD: "C$", AUD: "A$", EUR: "€", GBP: "£" };
  // Same rules as dashboard.money in Python.
  function money(v, cur) {
    if (v === null || v === undefined || isNaN(v)) return "n/a";
    var sign = v < 0 ? "−" : "", a = Math.abs(v), body;
    if (a >= 1e6) body = (a / 1e6).toFixed(2) + "M";
    else if (a >= 1e3) body = a < 1e4 ? (a / 1e3).toFixed(1) + "k" : (a / 1e3).toFixed(0) + "k";
    else body = a.toFixed(0);
    var sym = SYM[cur] || "";
    return sym ? sign + sym + body : sign + body + (cur ? " " + cur : "");
  }
  function signedMoney(v, cur) { return (v > 0 ? "+" : "") + money(v, cur); }
  // A negative number takes the minus sign "−", never the hyphen; one that
  // rounds to zero has no sign ("0.00", not "−0.00").
  function minus(s) { s = String(s); return /^-[0.]*%?$/.test(s) ? s.slice(1) : s.replace(/^-/, "−"); }
  function num(v, d) { return v === null || v === undefined ? "n/a" : minus(Number(v).toFixed(d === undefined ? 2 : d)); }
  // Whole percents round half up, as dashboard._pct does in Python.
  function pct(v, d) { return v === null || v === undefined ? "n/a" : minus(d ? (v * 100).toFixed(d) + "%" : Math.round(v * 100) + "%"); }
  function signedPct(v) { return Math.round(v * 100) === 0 ? "0%" : (v > 0 ? "+" : "") + pct(v); }
  function range(ci, f) { return ci ? f(ci[0]) + " to " + f(ci[1]) : ""; }
  function ciLevel(m) { return PM[m].summary.ci_level || 0.9; }
  // Robyn's draws are its Pareto-optimal models: a range and a count, not a
  // credible interval and a probability.
  function isRange(m) { return PM[m].summary.uncertainty_kind === "model_selection"; }
  function nDraws(m) { var ch = PM[m].scenario.channels; return ch[Object.keys(ch)[0]].draws.length; }
  function intervalName(m) { return isRange(m) ? "range across " + nDraws(m) + " models" : pct(ciLevel(m)) + " interval"; }
  function gainText(o) {
    if (o.models_with_gain) return o.models_with_gain.text;
    return o.probability_change_positive === undefined ? "n/a" : pct(o.probability_change_positive);
  }
  function bandNote() {
    var r = MODELS.filter(isRange), p = MODELS.filter(function (m) { return !isRange(m); });
    var parts = [];
    if (p.length) parts.push(pct(ciLevel(p[0])) + " intervals across posterior draws");
    if (r.length) parts.push((p.length ? "for " + r.map(ML).join(", ") + ", " : "") +
      "the range across its Pareto-optimal models (model-selection spread, not a posterior)");
    return parts.join("; ");
  }

  function badge(kind, symbol, text) {
    return h("span", { class: "badge " + kind }, h("span", { "aria-hidden": "true", text: symbol }), text);
  }
  function verdictBadge(v) {
    if (v === "Healthy") return badge("good", "✓", v);
    if (v === "Usable with caution") return badge("warn", "!", v);
    if (v === "Not reliable") return badge("bad", "✕", v);
    return badge("neutral", "?", v || "Unknown");
  }
  function agreeBadge(v) {
    if (v === "agree") return badge("good", "✓", "agree");
    if (v === "disagree") return badge("bad", "✕", "disagree");
    if (v === "inconclusive") return badge("neutral", "?", "inconclusive");
    if (v === "conflict") return badge("bad", "✕", "conflict");
    if (v === "partly agree") return badge("warn", "~", "partly agree");
    return badge("neutral", "•", v);
  }
  function statusBadge(s) {
    s = (s || "").toUpperCase();
    if (s === "PASS") return badge("good", "✓", "pass");
    if (s === "REVIEW") return badge("warn", "!", "review");
    if (s === "FAIL") return badge("bad", "✕", "fail");
    return badge("neutral", "?", s.toLowerCase() || "n/a");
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
      h("thead", null, h("tr", null, head.map(function (t, i) {
        return h("th", { scope: "col", class: cls(i), text: t });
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
    return h("details", null, h("summary", { text: "Show the numbers as a table" }),
      table(head, rows, numCols, false, proseCols));
  }
  function takeaway(text) { return h("p", { class: "takeaway", text: text }); }
  function card(title) {
    var c = h("div", { class: "card" }, title ? h("h3", { text: title }) : null);
    for (var i = 1; i < arguments.length; i++) append(c, arguments[i]);
    return c;
  }
  function modelSelect(id, onchange, value) {
    return h("label", null, "Model ",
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

  // Forest plot: one row per (channel, model), point + interval.
  function forestConfig(key, ciKey, refText) {
    var labels = [], intervals = [], points = [], colours = [], shapes = [], tips = [];
    var small = narrow(), lines = 0;
    allChannels.forEach(function (c) {
      MODELS.forEach(function (m, mi) {
        var r = PM[m].roi[c];
        if (!r || r[key] === null || r[key] === undefined) return;
        var kind = key === "roi" ? "roi" : "curve";
        var label = small ? pointLines(c, m, kind) : pointLabel(c, m, kind);
        lines += small ? label.length : 1;
        labels.push(label);
        var ci = r[ciKey] || [r[key], r[key]];
        intervals.push(ci);
        points.push(r[key]);
        colours.push(modelColour(mi));
        shapes.push(MODEL_SHAPES[mi % 4]);
        tips.push(num(r[key]) + (r[ciKey] ? " (" + intervalName(m) + " " + range(r[ciKey], num) + ")" : ""));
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
          { type: "line", label: key === "roi" ? "ROI" : "mROI", data: points, showLine: false,
            pointStyle: shapes, pointRadius: 7, pointHoverRadius: 8, pointBackgroundColor: colours,
            pointBorderColor: css("--panel"), pointBorderWidth: 1.5, order: 0 },
          { type: "bar", label: "interval", data: intervals, backgroundColor: colours.map(function (c) { return c + "66"; }),
            borderColor: colours, borderWidth: 1, barThickness: 6, borderSkipped: false, order: 1 }
        ]
      },
      options: {
        indexAxis: "y",
        plugins: {
          legend: { display: false },
          tooltip: { filter: function (it) { return it.datasetIndex === 0; },
            callbacks: { label: function (it) { return (key === "roi" ? "ROI " : "mROI ") + tips[it.dataIndex]; } } }
        },
        scales: {
          x: { beginAtZero: true, title: { display: true, text: key === "roi"
            ? "Incremental outcome per unit of spend" : "Return on the next unit of spend" } },
          y: { grid: { display: false }, ticks: small ? { autoSkip: false, font: { size: 11 } } : {} }
        }
      },
      plugins: [refLine(1, refText)]
    };
  }

  function modelLegend() {
    if (MODELS.length < 2) return null;
    return h("div", { class: "legend", "aria-hidden": "true" }, MODELS.map(function (m, i) {
      return h("span", null, shapeIcon(i, modelColour(i)), ML(m) + " (" + MODEL_SHAPE_NAMES[i % 4] + ")");
    }));
  }

  // ------------------------------------------------------------ tabs

  var TABS = [
    { id: "overview", title: "Overview", render: renderOverview },
    { id: "channels", title: "Channels", render: renderChannels },
    { id: "curves", title: "Response curves", render: renderCurves },
    { id: "scenario", title: "Scenario planner", render: renderScenario },
    { id: "optimiser", title: "Optimiser", render: renderOptimiser },
    { id: "creatives", title: "Creative effectiveness", render: renderCreatives, when: function () { return CREATIVE_MODELS.length > 0; } },
    { id: "compare", title: "Model comparison", render: renderCompare, when: function () { return !!DATA.compare; } },
    { id: "evidence", title: "Other evidence", render: renderEvidence, when: function () { return !!DATA.evidence; } },
    { id: "grades", title: "Evidence grades", render: renderGrades, when: function () { return !!DATA.grades && DATA.grades.graded && graded().length > 0; } },
    { id: "experiments", title: "Experiments", render: renderRegister, when: function () { return !!DATA.register; } },
    { id: "health", title: "Model health", render: renderHealth }
  ].filter(function (t) { return HEALTH_ONLY ? t.id === "health" : !t.when || t.when(); });

  function setupTabs() {
    var list = document.getElementById("tabs"), panels = document.getElementById("panels");
    TABS.forEach(function (t, i) {
      var tab = h("button", { role: "tab", id: "tab-" + t.id, type: "button", "aria-controls": "panel-" + t.id,
        "aria-selected": "false", tabindex: "-1", text: t.title,
        onclick: function () { select(t.id, true); } });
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
      panels.appendChild(h("section", { role: "tabpanel", id: "panel-" + t.id, "aria-labelledby": "tab-" + t.id,
        tabindex: "0", hidden: true }));
    });
    window.addEventListener("hashchange", function () { select(fromHash(), false); });
    select(fromHash(), false);
  }
  function fromHash() {
    var id = (location.hash || "").replace("#", "");
    return TABS.some(function (t) { return t.id === id; }) ? id : TABS[0].id;
  }
  var rendered = {};
  function select(id, push) {
    TABS.forEach(function (t) {
      var on = t.id === id;
      var tab = document.getElementById("tab-" + t.id), panel = document.getElementById("panel-" + t.id);
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.setAttribute("tabindex", on ? "0" : "-1");
      panel.hidden = !on;
      if (on && !rendered[t.id]) { rendered[t.id] = true; t.render(panel); }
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
      h("h2", { text: "Creative effectiveness" }),
      h("p", { class: "lede", text: "Each creative's effect per unit of spend against its channel's average creative " +
        "(1 = the channel's spend-weighted average). Points are estimates, bars are " + bandNote() + "." +
        (GEO ? " Creative effects are estimated nationally; they are the same in every geo." : "") })
    ]);
    CREATIVE_MODELS.forEach(function (m, mi) {
      var ce = NATIONAL_PM[m].creatives, cur = ce.currency;
      var rows = ce.creatives.map(function (r) {
        return [r.creative, CL(r.channel), money(r.spend, cur), num(r.roi), num(r.relative_effect),
          range([r.relative_effect_low, r.relative_effect_high], num), pct(r.probability_above_channel), r.reading];
      });
      var better = ce.creatives.filter(function (r) { return !r.flags && r.relative_effect_low > 1; }).map(function (r) { return r.creative; });
      var worse = ce.creatives.filter(function (r) { return !r.flags && r.relative_effect_high < 1; }).map(function (r) { return r.creative; });
      var line = (better.length ? better.join(", ") + (better.length > 1 ? " beat" : " beats") + " its channel's average creative" : "No creative clearly beats its channel's average") +
        (worse.length ? "; " + worse.join(", ") + (worse.length > 1 ? " fall" : " falls") + " short of it" : "") + ".";
      if (ce.flagged) line += " " + ce.flagged.join(", ") + (ce.flagged.length > 1 ? " are" : " is") +
        " flagged: too little spend or variation to estimate on " + (ce.flagged.length > 1 ? "their" : "its") + " own.";
      var id = "chart-creative-" + mi;
      append(panel, card((CREATIVE_MODELS.length > 1 ? ML(m) + ": " : "") + "Creatives against their channel",
        takeaway(line),
        chartBox(id, "Relative effect of each creative. " + line, ce.creatives.length > 6 ? "tall" : null),
        dataTable(["Creative", "Channel", "Spend", "ROI", "Relative effect", "Interval", "P(above channel average)", "Reading"],
          rows, [2, 3, 4, 5, 6]),
        h("p", { class: "note", text: ce.how_to_read })));
      makeChart(id, function () {
        return creativeConfig(ce.creatives.map(function (r) {
          return { label: r.creative + " (" + CL(r.channel) + ")", value: r.relative_effect,
            ci: [r.relative_effect_low, r.relative_effect_high], colour: channelColour(r.channel), hollow: !!r.flags };
        }), "Effect per unit of spend vs the channel's average creative", "channel average (1.0)");
      });
      if (ce.attributes.length) {
        var aid = "chart-attr-" + mi;
        var arows = ce.attributes.map(function (a) {
          return [a.attribute, a.label, num(a.effect), range([a.effect_low, a.effect_high], num), pct(a.probability_above_1)];
        });
        var clear = ce.attributes.filter(function (a) { return a.effect_low > 1 || a.effect_high < 1; });
        var aline = clear.length ? clear.map(function (a) {
          return a.label + " " + (a.effect > 1 ? "lifts" : "cuts") + " effectiveness by about " + pct(Math.abs(a.effect - 1));
        }).join("; ") + "." : "No attribute's effect is clearly different from its reference level.";
        append(panel, card("What creative attributes do", takeaway(aline),
          chartBox(aid, "Attribute effects. " + aline, "short"),
          dataTable(["Attribute", "Level vs reference", "Effect", "Interval", "P(effect > 1)"], arows, [2, 3, 4]),
          h("p", { class: "note", text: "An attribute effect multiplies effectiveness against the reference level, compared within channels." })));
        makeChart(aid, function () {
          return creativeConfig(ce.attributes.map(function (a) {
            return { label: a.label, value: a.effect, ci: [a.effect_low, a.effect_high], colour: css("--accent") || "#0072B2", hollow: false };
          }), "Effect against the reference level", "no effect (1.0)");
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
          { type: "line", label: "estimate", data: items.map(function (i) { return i.value; }), showLine: false,
            pointStyle: "circle", pointRadius: 6, pointHoverRadius: 7,
            pointBackgroundColor: items.map(function (i) { return i.hollow ? css("--panel") : i.colour; }),
            pointBorderColor: items.map(function (i) { return i.colour; }), pointBorderWidth: 2, order: 0 },
          { type: "bar", label: "interval", data: items.map(function (i) { return i.ci; }),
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
              return num(i.value) + " (interval " + range(i.ci, num) + ")" + (i.hollow ? ", flagged" : ""); } } }
        },
        scales: { x: { title: { display: true, text: axis } }, y: { grid: { display: false } } }
      },
      plugins: [refLine(1, refText)]
    };
  }

  // ------------------------------------------------------------ Overview

  function failedNotice() {
    if (!FAILED.length) return null;
    return h("div", { class: "note warn" }, h("strong", { text: "Left out: " }),
      FAILED.map(function (f) { return f.notice; }).join(" "));
  }

  // Only when the run file marks the business as synthetic.
  function syntheticNotice() {
    var s = DATA.synthetic;
    if (!s) return null;
    return h("div", { class: "note" }, s.text + " ",
      h("a", { href: s.case_study, rel: "noopener", text: "Read the case study" }), ".");
  }

  // The run file's notes on the data (the report's A19 shows the same).
  function dataNotes() {
    var n = DATA.data_notes || [];
    if (!n.length) return null;
    return h("div", { class: "note" }, h("strong", { text: (n.length > 1 ? "Data notes" : "Data note") + ": " }),
      n.join(" "));
  }

  function renderOverview(panel) {
    append(panel, [
      syntheticNotice(),
      failedNotice(),
      dataNotes(),
      DATA.not_compared ? h("div", { class: "note warn" }, h("strong", { text: "Not compared: " }),
        DATA.not_compared) : null,
      h("h2", { text: "Overview" }),
      h("p", { class: "lede", text: (MODELS.length > 1 ? MODELS.length + " models fitted to the same business. "
        : "One model. ") + "Intervals are " + bandNote() + "." }),
      h("div", { class: "grid" }, DATA.models.map(function (info) {
        var m = info.model, s = PM[m].summary, cur = s.currency;
        return card(ML(m) + (info.default && MODELS.length > 1 ? " (default)" : ""),
          takeaway(TK.overview[m]),
          h("dl", { class: "meta" },
            h("dt", { text: "Engine" }), h("dd", { text: info.engine || "not stated" }),
            h("dt", { text: "Period" }), h("dd", { text: (s.period || "").replace("/", " to ") }),
            h("dt", { text: "Outcome" }), h("dd", { text: s.outcome + (cur ? " (" + cur + ")" : "") }),
            h("dt", { text: "Health" }), h("dd", null, verdictBadge(info.health_verdict)),
            h("dt", { text: isRange(m) ? "Models" : "Draws" }), h("dd", { text: isRange(m)
              ? info.pareto_models + " Pareto-optimal (model-selection spread, not a posterior)"
              : String(info.posterior_draws) })),
          h("div", { class: "kpis" },
            kpi("Total media spend", money(s.total_spend, cur)),
            kpi("Incremental " + s.outcome, money(s.total_incremental_outcome, cur),
              s.total_incremental_outcome_ci && range(s.total_incremental_outcome_ci, function (v) { return money(v, cur); })),
            kpi(holdoutBad(m) ? "ROI (" + HOLDOUT_FLAG + ")" : "ROI", num(s.total_roi),
              s.total_roi_ci && range(s.total_roi_ci, num))),
          holdoutBad(m) ? h("p", { class: "note warn", text: NATIONAL_PM[m].health.holdout_caveat ||
            "Not a clean holdout: the engine leaks the held-out weeks into the fit." }) : null,
          s.interaction_outcome ? h("p", { class: "note", text: synergyNote(s.interactions, cur) }) : null);
      }))
    ]);
  }
  function synergyNote(list, cur) {
    return list.map(function (x) {
      var t = pairLabel(x.channels) + ": " + money(x.lift, cur);
      if (x.source === "estimated") {
        t += " (estimated by the model" + (x.lift_ci ? ", interval " + range(x.lift_ci, function (v) { return money(v, cur); }) : "") +
          (x.probability_synergy_positive !== undefined ? "; P(synergy > 0) " + pct(x.probability_synergy_positive) : "") + ")";
      } else {
        t += " (supplied in interactions.csv, not estimated by the model)";
      }
      return t;
    }).join(". ") + ". Included in the incremental outcome above.";
  }

  function kpi(label, value, ci, plain) {
    return h("div", { class: "kpi" }, h("div", { class: "label", text: label }), h("div", { class: "value", text: value }),
      ci ? h("div", { class: "ci", text: plain ? ci : "interval " + ci }) : null);
  }

  // ------------------------------------------------------------ Channels

  function renderChannels(panel) {
    var rows = [];
    allChannels.forEach(function (c) {
      MODELS.forEach(function (m) {
        var r = PM[m].roi[c];
        if (!r) return;
        rows.push([MODELS.length > 1 ? CL(c) + " · " + ML(m) : CL(c), num(r.roi), range(r.roi_ci, num), num(r.mroi),
          range(r.mroi_ci, num), r.models_with_roi_above_1 ? r.models_with_roi_above_1.text
            : r.probability_roi_above_1 === undefined ? "n/a" : pct(r.probability_roi_above_1),
          evidenceText(c, m)]);
      });
    });
    append(panel, [
      h("h2", { text: "Channels" }),
      h("p", { class: "lede", text: "ROI is switch-off ROI: the outcome lost if the channel were switched off for the whole period, per unit of its spend, including any synergy it's part of, so it means the same for every engine. Marginal ROI (mROI) is the return on the next unit. Points are estimates, bars are " + bandNote() + ". Contributions below count each synergy once, on its own line, so they add up to the total." }),
      card("Return on investment", takeaway(TK.roi), modelLegend(),
        chartBox("chart-roi", "ROI per channel and model: " + TK.roi, rows.length > 6 ? "tall" : null),
        gradeNote(),
        dataTable(["Channel", "ROI", "ROI interval", "mROI", "mROI interval", "P(ROI > 1) or models", "Evidence"], rows, [1, 2, 3, 4, 5], [6])),
      card("Marginal return", takeaway(TK.mroi), modelLegend(),
        chartBox("chart-mroi", "Marginal ROI per channel and model: " + TK.mroi, rows.length > 6 ? "tall" : null)),
      synergyCard(),
      contributionCard(),
      calibrationCard()
    ]);
    makeChart("chart-roi", function () { return forestConfig("roi", "roi_ci", "break-even (1.0)"); });
    makeChart("chart-mroi", function () { return forestConfig("mroi", "mroi_ci", "break-even (1.0)"); });
    makeChart("chart-contrib", contributionConfig);
  }

  // What the grades beside the numbers mean, or that there are none.
  function gradeNote() {
    return h("p", { class: "note", text: DATA.grades && DATA.grades.graded
      ? "Each channel's label carries its evidence grade, A (strongest) to D: the ROI grade beside ROI, the curve grade beside marginal ROI and the curves. The table says what would raise it. " + DATA.grades.standing
      : "Not graded: this page was built without a grades file, so no channel's evidence is graded." });
  }

  function synergyCard() {
    var rows = [], lines = [];
    MODELS.forEach(function (m) {
      var s = PM[m].summary, cur = s.currency;
      (s.interactions || []).forEach(function (x) {
        var p = x.probability_synergy_positive;
        rows.push([(MODELS.length > 1 ? ML(m) + ": " : "") + x.channels.map(CL).join(" × "), money(x.lift, cur),
          x.lift_ci ? range(x.lift_ci, function (v) { return money(v, cur); }) : "",
          p === undefined ? "n/a" : pct(p), x.source === "estimated" ? "estimated by the model" : "supplied (interactions.csv)"]);
        var pre = (MODELS.length > 1 ? ML(m) + ": " : "") + x.channels.map(CL).join(" and ");
        if (x.source !== "estimated") lines.push(pre + " add " + money(x.lift, cur) + " together, a figure supplied with the model, not estimated by it.");
        else if (x.lift_ci && x.lift_ci[0] > 0) lines.push(pre + " add " + money(x.lift, cur) + " together, and the interval is above zero.");
        else lines.push(pre + " add an estimated " + money(x.lift, cur) + " together, but the interval (" +
          range(x.lift_ci, function (v) { return money(v, cur); }) + ") includes zero: P(synergy > 0) is " + pct(p) +
          ", so don't plan on it.");
      });
    });
    if (!rows.length) return null;
    return card("Synergy between channels",
      lines.map(function (t) { return takeaway(t); }),
      table(["Pair", "Extra outcome at current spend", "Interval", "P(synergy > 0)", "Source"], rows, [1, 2, 3]),
      h("p", { class: "note", text: "Synergy is only estimated for the pairs declared in the fit config, with a prior centred on zero. " +
        "Its uncertainty is carried draw by draw into the scenario planner and optimiser." }));
  }

  function contributionCard() {
    var rows = [];
    MODELS.forEach(function (m) {
      var c = PM[m].contribution, cur = PM[m].summary.currency;
      var prefix = MODELS.length > 1 ? ML(m) + ": " : "";
      rows.push([prefix + "Baseline", money(c.baseline_outcome, cur), pct(c.baseline_share, 1), ""]);
      c.channels.forEach(function (x) {
        rows.push([prefix + CL(x.channel), money(x.incremental_outcome, cur), pct(x.share_of_total, 1),
          range(x.share_of_total_ci, function (v) { return pct(v, 1); })]);
      });
      c.interactions.forEach(function (x) {
        var tot = c.total_outcome;
        rows.push([prefix + pairLabel(x.channels), money(x.incremental_outcome, cur), pct(x.share_of_total, 1),
          x.incremental_outcome_ci && tot ? range(x.incremental_outcome_ci, function (v) { return pct(v / tot, 1); }) : ""]);
      });
    });
    var lines = MODELS.map(function (m) { return TK.contribution[m]; });
    return card("Where the outcome comes from",
      lines.map(function (t) { return takeaway(t); }),
      chartBox("chart-contrib", "Share of total outcome by source. " + lines.join(" "), MODELS.length > 2 ? null : "short"),
      dataTable(["Source", "Outcome", "Share of total", "Share interval"], rows, [1, 2, 3]));
  }
  function contributionConfig() {
    var parts = ["baseline"].concat(allChannels).concat(["synergy"]);
    var dark = document.documentElement.dataset.theme === "dark";
    var datasets = parts.map(function (p) {
      var colour = p === "baseline" ? (dark ? "#6b6b74" : "#b9b9c0") : p === "synergy" ? OI.yellow : channelColour(p);
      return {
        label: p === "baseline" ? "Baseline" : p === "synergy" ? "Synergy" : CL(p), backgroundColor: colour, borderColor: css("--panel"), borderWidth: 1,
        labelColour: p === "baseline" ? css("--text") : "#000",
        data: MODELS.map(function (m) {
          var c = PM[m].contribution;
          if (p === "baseline") return 100 * (c.baseline_share || 0);
          if (p === "synergy") return 100 * c.interactions.reduce(function (t, x) { return t + (x.share_of_total || 0); }, 0);
          var row = c.channels.filter(function (x) { return x.channel === p; })[0];
          return row ? 100 * row.share_of_total : 0;
        })
      };
    }).filter(function (d) { return d.data.some(function (v) { return v > 0; }); });
    return {
      type: "bar",
      data: { labels: MODELS.map(ML), datasets: datasets },
      options: {
        indexAxis: "y",
        scales: { x: { stacked: true, max: 100, ticks: { callback: function (v) { return v + "%"; } } },
                  y: { stacked: true, grid: { display: false } } },
        plugins: { legend: { position: "bottom", labels: { boxWidth: 14 } },
          tooltip: { callbacks: { label: function (it) { return it.dataset.label + ": " + minus(it.raw.toFixed(1)) + "%"; } } } }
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
        if (st.status === "calibrated") row.push(h("span", { title: st.note }, badge("good", "✓", "calibrated"), " " + st.text));
        else if (st.status === "refused") {
          row.push(h("span", null, badge("warn", "!", "refused"), " " + st.text));
        } else row.push(h("span", null, badge("neutral", "–", st.text)));
        // A channel calibrated on one test can have had another refused.
        (st.refused || []).forEach(function (x) {
          refusals.push(CL(c) + " in " + ML(m) + ": " + x.test + " was set aside. " + x.reason);
        });
      });
      rows.push(row);
    });
    MODELS.forEach(function (m) {
      ((DATA.calibration && DATA.calibration[m] && DATA.calibration[m].set_aside) || []).forEach(function (x) {
        refusals.push(ML(m) + ": " + x.test + " was set aside. " + x.reason);
      });
    });
    var calibrated = MODELS.map(function (m) {
      var cc = PM[m].health.calibrated_channels || [];
      return ML(m) + ": " + (cc.length ? cc.map(CL).join(", ") : "none");
    });
    return card("Calibration with experiments",
      takeaway("Channels calibrated with a lift test — " + calibrated.join("; ") + "."),
      table(["Channel"].concat(MODELS.map(ML)), rows),
      refusals.length ? h("div", null, h("strong", { text: "Tests set aside" }),
        h("ul", { class: "plain" }, refusals.map(function (t) { return h("li", { text: t }); }))) : null,
      h("p", { class: "note", text: "A calibrated channel's ROI is anchored to a real experiment, so it deserves more weight than an uncalibrated one." }));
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
      h("h2", { text: "Evidence grades" }),
      h("p", { class: "lede", text: G.standing + " Each grade answers four questions, and the weakest answer sets it: A Confident, B Likely, C Unclear, D Unreliable." })
    ].concat(graded().map(function (c) {
      var g = G.channels[c];
      var rows = g.questions.map(function (a) {
        return [a.question,
          h("span", { class: "answer" }, badge(LETTER_KIND[a.letter] || "neutral", a.letter, ""),
            h("span", { text: a.answer + (a.reason ? ": " + a.reason : "") })),
          a.fix,
          h("details", null, h("summary", { text: "What we found" }),
            h("p", { text: a.found }), h("p", { class: "note", text: a.evidence }))];
      });
      return card(CL(c) + " · " + g.roi + ", " + g.grade_words,
        takeaway(g.buying_text),
        g.steps.map(function (s) { return h("p", { class: "step", text: s[0] + " " + s[1] }); }),
        h("div", { class: "answers" }, table(["Question", "Answer", "Fix", "Evidence"], rows, [], true, [1, 2, 3])));
    })));
  }

  // Fix 5: the experiments register, worded as the report's A15.
  function renderRegister(panel) {
    var R = DATA.register;
    append(panel, [
      h("h2", { text: "Experiments register" }),
      h("p", { class: "lede", text: R.headline + " A test set aside stays on record but never moves a model." }),
      card(null, table(["Test", "Region", "Start", "Lift", "Lift in revenue (90% range)", "Status", "Why", "Calibrates"],
        R.rows.map(function (r) {
          return [r.test, r.regions, r.start + (r.weeks ? " (" + r.weeks + " weeks)" : ""),
            r.lift_pct + (r.lift_pct_range ? " (" + r.lift_pct_range + ")" : ""),
            r.lift === null || r.lift === undefined ? "n/a" : money(r.lift, r.currency) +
              (r.lift_ci ? " (" + range(r.lift_ci, function (v) { return money(v, r.currency); }) + ")" : ""),
            r.status === "used" ? badge("good", "✓", "used") :
              r.status === "not graded" ? badge("neutral", "–", "not graded") :
              r.status === "not used" ? badge("neutral", "–", "not used") : badge("warn", "!", "set aside"),
            r.why, r.calibrated.length ? r.calibrated.join(", ") : "no model on this page"];
        }), [3, 4], true))
    ]);
  }

  // ------------------------------------------------------------ Response curves

  var curveModel = DATA.default_model;
  function renderCurves(panel) {
    append(panel, [
      h("h2", { text: "Response curves" }),
      h("p", { class: "lede", text: "Incremental outcome at each spend level, drawn as a smooth monotone curve through the exported points. The line is the estimate, the shaded band " +
        bandNote() + ", and the marker today's spend." }),
      MODELS.length > 1 ? h("div", { class: "controls" }, modelSelect("curve-model", function (m) {
        curveModel = m; drawCurves(); }, curveModel)) : null,
      h("div", { id: "curves" })
    ]);
    drawCurves();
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
    var m = curveModel, curves = PM[m].curves, cur = PM[m].summary.currency, outcome = PM[m].summary.outcome;
    append(box, [
      TK.curves[m] ? takeaway(TK.curves[m]) : null,
      h("div", { class: "grid" }, Object.keys(curves).sort().map(function (c) {
        var k = curves[c], r = PM[m].roi[c];
        var line = CL(c) + ": " + money(k.current_spend, cur) + " today returns " + money(k.current_outcome, cur) +
          "; the next unit returns " + num(r.mroi) + ".";
        var id = "chart-curve-" + c.replace(/[^a-z0-9_-]/gi, "_");
        var rows = k.spend.filter(function (_, i) { return i % 5 === 0 || i === k.spend.length - 1; }).map(function (s) {
          var i = k.spend.indexOf(s);
          return [money(s, cur), money(k.mean[i], cur), k.lower ? money(k.lower[i], cur) + " to " + money(k.upper[i], cur) : "n/a"];
        });
        var shape = r.curve_shape;
        return card(CL(c) + " · curve " + gradeText(c, "curve"), h("p", { class: "takeaway", text: line }),
          raiseText(c) ? h("p", { class: "note", text: "Curve " + gradeText(c, "curve") + "; " + raiseText(c) + "." }) : null,
          alsoText(c) ? h("p", { class: "note", text: "Curve " + gradeText(c, "curve") + ", " + setByText(c) + "; " + alsoText(c) + "." }) : null,
          // Loud when the estimate itself is S-shaped; a quiet note when
          // only some draws are.
          shape ? h("p", { class: shape.concave ? "note" : "note warn", text: (shape.concave ? "" : "⚠ ") +
            (shape.note.indexOf(c) === 0 ? CL(c) + shape.note.slice(c.length) : shape.note) }) : null,
          chartBox(id, "Response curve for " + CL(c) + " in " + ML(m) + ". " + line, "short"),
          dataTable(["Spend", "Incremental " + outcome, "Interval"], rows, [0, 1, 2]));
      }))
    ]);
    Object.keys(curves).forEach(function (c) {
      var id = "chart-curve-" + c.replace(/[^a-z0-9_-]/gi, "_");
      makeChart(id, function () { return curveConfig(m, c); });
    });
  }
  function curveConfig(m, c) {
    var k = PM[m].curves[c], cur = PM[m].summary.currency, colour = channelColour(c);
    var xy = function (ys) { return k.spend.map(function (s, i) { return { x: s, y: ys[i] }; }); };
    var datasets = [];
    if (k.lower) {
      datasets.push({ label: "lower", data: xy(k.lower), borderWidth: 0, pointRadius: 0, fill: false });
      datasets.push({ label: intervalName(m), data: xy(k.upper), borderWidth: 0, pointRadius: 0,
        fill: "-1", backgroundColor: colour + "40", pointStyle: "rect" });
    }
    datasets.push({ label: "estimate (curve " + gradeText(c, "curve") + ")", data: xy(k.mean), borderColor: colour, backgroundColor: colour, borderWidth: 2.5,
      pointRadius: 0, fill: false, pointStyle: "line" });
    datasets.push({ label: "current spend", data: [{ x: k.current_spend, y: k.current_outcome }], showLine: false,
      pointStyle: "triangle", pointRadius: 9, pointBackgroundColor: css("--text"), pointBorderColor: css("--panel") });
    return {
      type: "line",
      data: { datasets: datasets },
      options: {
        parsing: true,
        interaction: { mode: "nearest", intersect: false },
        scales: {
          x: { type: "linear", min: 0, max: k.max_curve_spend, title: { display: true, text: "Spend" },
               ticks: { callback: function (v) { return money(v, cur); }, maxTicksLimit: 6 } },
          y: { beginAtZero: true, ticks: { callback: function (v) { return money(v, cur); }, maxTicksLimit: 6 } }
        },
        plugins: {
          legend: { display: true, position: "bottom", labels: { boxWidth: 12, usePointStyle: true,
            filter: function (it) { return it.text !== "lower"; } } },
          tooltip: { filter: function (it) { return it.dataset.label !== "lower"; },
            callbacks: { title: function (its) { return "Spend " + money(its[0].parsed.x, cur); },
              label: function (it) { return it.dataset.label + ": " + money(it.parsed.y, cur); } } }
        }
      }
    };
  }

  // ------------------------------------------------------------ Scenario planner

  var scenarioModel = DATA.default_model, scenarioSpend = {};
  function renderScenario(panel) {
    append(panel, [
      h("h2", { text: "Scenario planner" }),
      h("p", { class: "lede", text: TK.scenario }),
      MODELS.length > 1 ? h("div", { class: "controls" }, modelSelect("scenario-model", function (m) {
        scenarioModel = m; buildSliders(); }, scenarioModel)) : null,
      h("div", { class: "grid" },
        card("Spend per channel", h("div", { class: "sliders", id: "sliders" }),
          h("div", { class: "controls", style: "margin-top:14px" },
            h("button", { type: "button", class: "btn", text: "Reset to current spend",
              onclick: function () { buildSliders(); } }))),
        card("Result", h("div", { id: "scenario-out", "aria-live": "polite" }))),
      card("Change by channel", h("p", { class: "takeaway", id: "scenario-take" }),
        chartBox("chart-scenario", "Change in incremental outcome by channel for the chosen budget", "short"),
        h("div", { id: "scenario-table" })),
      h("p", { class: "note", text: "Interpolated from the exported response curves; spend beyond a curve's last point is treated as fully saturated. Synergy between channels is included and scales with each channel's response." })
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
        append(el, [money(v, cur), h("small", { text: (current ? signedPct(v / current - 1) : "") + " vs " + money(current, cur) +
          (v > model.maxCurveSpend(c) ? " · beyond curve" : "") })]);
        document.getElementById(id).setAttribute("aria-valuetext", money(v, cur));
      });
      showScenario(res, cur, m);
    }
    update();
  }
  var lastScenario = null;
  function showScenario(res, cur, m) {
    lastScenario = { res: res, cur: cur, m: m };
    var out = document.getElementById("scenario-out");
    out.textContent = "";
    var p = res.probability_change_positive;
    var dSpend = res.total_scenario_spend - res.total_current_spend;
    var changed = res.channels.some(function (r) { return r.scenario_spend !== r.current_spend; });
    // Revenue can rise by less than the extra spend: once the total changes,
    // what is left after it is shown beside the change in revenue.
    var net = res.spend_change && res.net_change !== undefined;
    var netGain = res.models_with_net_gain ? res.models_with_net_gain.text
      : res.probability_net_positive === undefined ? null : pct(res.probability_net_positive);
    append(out, [
      h("div", { class: "kpis" },
        kpi("Total spend", money(res.total_scenario_spend, cur), dSpend ? signedMoney(dSpend, cur) + " vs current" : "same as current", true),
        kpi("Change in " + PM[m].summary.outcome, signedMoney(res.total_change, cur),
          res.total_change_ci && range(res.total_change_ci, function (v) { return signedMoney(v, cur); })),
        kpi(isRange(m) ? "Models with a gain" : "P(gain)", !changed ? "n/a" : gainText(res)),
        net ? kpi(res.spend_change > 0 ? "After the extra spend" : "With the spend saved", signedMoney(res.net_change, cur),
          res.net_change_ci && range(res.net_change_ci, function (v) { return signedMoney(v, cur); })) : null,
        net && netGain ? kpi(isRange(m) ? "Models with a gain after spend" : "P(gain after spend)", netGain) : null,
        kpi("Scenario ROI", num(res.scenario_roi))),
      res.spend_change && res.net_change === undefined ? h("p", { class: "note warn", text: "Total spend changes by " +
        signedMoney(res.spend_change, cur) + ". The outcome isn't recorded as revenue, so the spend can't be taken off it." }) : null,
      h("p", { class: "note", text: isRange(m)
        ? "The interval is the range across " + nDraws(m) + " Pareto-optimal Robyn models, and the count is how many of them show a gain: model-selection spread, not a posterior."
        : p === undefined ? "No posterior draws were exported, so there is no interval." :
        "P(gain) is the share of " + nDraws(m) + " posterior draws in which the outcome rises." })
    ]);

    var rows = res.channels.map(function (r) {
      return [CL(r.channel), money(r.current_spend, cur), money(r.scenario_spend, cur), signedMoney(r.change, cur),
        r.change_ci ? range(r.change_ci, function (v) { return signedMoney(v, cur); }) : "n/a"];
    });
    (res.interactions || []).forEach(function (r) {
      rows.push([pairLabel(r.channels), "", "", signedMoney(r.change, cur),
        r.change_ci ? range(r.change_ci, function (v) { return signedMoney(v, cur); }) : "n/a"]);
    });
    var t = document.getElementById("scenario-table");
    t.textContent = "";
    t.appendChild(table(["Channel", "Current spend", "Scenario spend", "Change in outcome", "Interval"], rows, [1, 2, 3, 4]));
    document.getElementById("scenario-take").textContent = changed
      ? "This budget changes " + PM[m].summary.outcome + " by " + signedMoney(res.total_change, cur) +
        (res.models_with_gain ? ", a gain in " + res.models_with_gain.text :
         p === undefined ? "" : ", a gain in " + pct(p) + " of posterior draws") + "." +
        (net ? " " + (res.spend_change > 0 ? "After the extra " : "With the saving of ") + money(Math.abs(res.spend_change), cur) +
          (res.spend_change > 0 ? " of spend" : "") + " that is " + signedMoney(res.net_change, cur) +
          (netGain ? ", a gain in " + netGain + (isRange(m) ? "" : " of posterior draws") : "") +
          ", before the cost of the products sold." : "")
      : "At current spend nothing changes; move a slider to try a budget.";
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
    (res.interactions || []).forEach(function (r) { rows.push({ label: "Synergy", key: "synergy", change: r.change, ci: r.change_ci }); });
    var colours = rows.map(function (r) { return r.key === "synergy" ? OI.yellow : channelColour(r.key); });
    return {
      type: "bar",
      data: { labels: rows.map(function (r) { return r.label; }), datasets: [
        { type: "line", label: "change", data: rows.map(function (r) { return r.change; }), showLine: false,
          pointStyle: "circle", pointRadius: 6, pointBackgroundColor: colours, pointBorderColor: css("--panel"), order: 0 },
        { type: "bar", label: "interval", data: rows.map(function (r) { return r.ci || [r.change, r.change]; }),
          backgroundColor: colours.map(function (c) { return c + "66"; }), borderColor: colours, borderWidth: 1,
          barThickness: 6, borderSkipped: false, order: 1 }
      ] },
      options: {
        indexAxis: "y", animation: false,
        scales: { x: { suggestedMin: -span, suggestedMax: span,
                       ticks: { callback: function (v) { return signedMoney(v, cur); }, maxTicksLimit: 7 },
                       title: { display: true, text: "Change in outcome" } }, y: { grid: { display: false } } },
        plugins: { legend: { display: false },
          tooltip: { filter: function (it) { return it.datasetIndex === 0; },
            callbacks: { label: function (it) { var r = rows[it.dataIndex];
              return signedMoney(r.change, cur) + (r.ci ? " (" + range(r.ci, function (v) { return signedMoney(v, cur); }) + ")" : ""); } } } }
      },
      plugins: [refLine(0, "no change")]
    };
  }

  // ------------------------------------------------------------ Optimiser

  var optModel = DATA.default_model,
    optLimit = DATA.default_optimizer_limit || DATA.optimizer_limits[1] || DATA.optimizer_limits[0];
  function limitLabel(k) {
    if (k === "grade") return "By grade";
    return k === "none" ? "No limit" : "±" + Math.round(Number(k) * 100) + "%";
  }
  function renderOptimiser(panel) {
    append(panel, [
      h("h2", { text: "Optimiser" }),
      h("p", { class: "lede", text: "The split of today's total budget that the model predicts does best, with each channel allowed to move by at most the chosen limit, or with no limit (spend still never goes past the end of a channel's curve). Tight limits often bind, and then the best-on-average and cautious plans are the same." }),
      h("div", { class: "controls" },
        MODELS.length > 1 ? modelSelect("opt-model", function (m) { optModel = m; drawOptimiser(); }, optModel) : null,
        h("span", { class: "controls", style: "margin:0" }, h("span", { id: "limit-label", text: "Limit per channel", style: "color:var(--muted);font-size:.9rem" }),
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
  var PLAN_NAMES = { mean: "Best on average", p10: "Cautious (best 10th percentile)" };
  // The plan's limit note with the page's channel names (the payload's
  // limit_notes; the plan itself stays as the tools give it).
  function limitNote(m, key) {
    var byLimit = (DATA.limit_notes || {})[m] || {};
    return (byLimit[optLimit] || {})[key] || null;
  }

  function planCard(m, key, o) {
    var cur = PM[m].summary.currency, sc = o.optimizer.scores || {};
    var rows = o.channels.map(function (r) {
      return [CL(r.channel), money(r.current_spend, cur), money(r.scenario_spend, cur),
        r.current_spend ? signedPct(r.scenario_spend / r.current_spend - 1) : "n/a",
        signedMoney(r.change, cur), r.change_ci ? range(r.change_ci, function (v) { return signedMoney(v, cur); }) : "n/a"];
    });
    (o.interactions || []).forEach(function (r) {
      rows.push([pairLabel(r.channels), "", "", "", signedMoney(r.change, cur),
        r.change_ci ? range(r.change_ci, function (v) { return signedMoney(v, cur); }) : "n/a"]);
    });
    return card(PLAN_NAMES[key],
      h("p", { class: "note", text: key === "mean"
        ? "Maximises the expected outcome."
        : "Maximises the outcome in a bad case: the 10th percentile across " + (isRange(m) ? nDraws(m) + " models" : "posterior draws") +
          ". Gives up some expected gain to protect the downside." }),
      h("div", { class: "kpis" },
        kpi("Expected gain", signedMoney(o.total_change, cur),
          o.total_change_ci && range(o.total_change_ci, function (v) { return signedMoney(v, cur); })),
        kpi(isRange(m) ? "Models with a gain" : "P(gain)", gainText(o)),
        kpi("10th-percentile gain", sc.p10_gain === undefined ? "n/a" : signedMoney(sc.p10_gain, cur)),
        kpi("ROI after", num(o.scenario_roi))),
      o.optimizer.warning ? h("p", { class: "note warn", text: o.optimizer.warning }) : null,
      limitNote(m, key) ? h("p", { class: "note", text: limitNote(m, key) }) : null,
      dataTable(["Channel", "Current", "Recommended", "Change", "Outcome change", "Interval"], rows, [1, 2, 3, 4, 5]),
      h("p", { class: "note", text: "Method: " + o.optimizer.method + "." }));
  }
  function drawOptimiser() {
    var m = optModel, plans = PM[m].optimizer[optLimit], box = document.getElementById("optimiser");
    box.textContent = "";
    var keys = Object.keys(PLAN_NAMES).filter(function (k) { return plans[k]; });
    append(box, [
      card(null, takeaway(TK.optimizer[m][optLimit]),
        h("div", { class: "kpis" }, kpi("Budget", money(plans.mean.optimizer.total_budget, cur(m))))),
      card("Current vs recommended spend",
        h("div", { class: "legend", "aria-hidden": "true" },
          h("span", null, swatch(css("--muted")), "current"),
          h("span", null, swatch(modelColour(MODELS.indexOf(m))), "best on average"),
          keys.length > 1 ? h("span", null, swatch(OI.orange), "cautious") : null),
        chartBox("chart-opt", "Current, best-on-average and cautious spend per channel. " + TK.optimizer[m][optLimit], "short")),
      h("div", { class: "grid" }, keys.map(function (k) { return planCard(m, k, plans[k]); })),
      keys.length < 2 ? h("p", { class: "note", text: "No draws were exported, so only the plan that is best on average is shown." }) : null
    ]);
    makeChart("chart-opt", function () { return optConfig(m); });
  }
  function cur(m) { return PM[m].summary.currency; }
  function optConfig(m) {
    var plans = PM[m].optimizer[optLimit], o = plans.mean, c = cur(m), colour = modelColour(MODELS.indexOf(m));
    var datasets = [
      { label: "current", data: o.channels.map(function (r) { return r.current_spend; }),
        backgroundColor: css("--muted") + "99", borderWidth: 0 },
      { label: "best on average", data: o.channels.map(function (r) { return r.scenario_spend; }),
        backgroundColor: colour + "55", borderColor: colour, borderWidth: 2 }];
    if (plans.p10) datasets.push({ label: "cautious", data: plans.p10.channels.map(function (r) { return r.scenario_spend; }),
      backgroundColor: OI.orange + "33", borderColor: OI.orange, borderWidth: 2, borderDash: [4, 3] });
    return {
      type: "bar",
      data: { labels: o.channels.map(function (r) { return CL(r.channel); }), datasets: datasets },
      options: {
        indexAxis: "y",
        scales: { x: { beginAtZero: true, ticks: { callback: function (v) { return money(v, c); }, maxTicksLimit: 6 } },
                  y: { grid: { display: false } } },
        plugins: { legend: { display: false },
          tooltip: { callbacks: { label: function (it) { return it.dataset.label + ": " + money(it.raw, c); } } } }
      }
    };
  }

  // ------------------------------------------------------------ Comparison

  function renderCompare(panel) {
    var c = DATA.compare;
    var chanRows = c.channels.map(function (r) {
      var row = [CL(r.channel), agreeBadge(r.verdict)];
      MODELS.forEach(function (m) {
        var x = r.models[m];
        row.push(x ? num(x.roi) + (x.roi_ci ? " (" + range(x.roi_ci, num) + ")" : "") : "—");
      });
      row.push(r.roi_overlap === undefined ? "n/a" : pct(r.roi_overlap));
      var why = r.reason;
      if (r.pairwise) why += " Pairs: " + Object.keys(r.pairwise).map(function (k) {
        return k.split(" vs ").map(ML).join(" vs ") + " " + r.pairwise[k]; }).join("; ") + "." +
        (r.outlier ? " " + ML(r.outlier) + " is the outlier." : "");
      row.push(why);
      return row;
    });
    var optRows = c.optimizer.channels.map(function (r) {
      var row = [CL(r.channel), agreeBadge(r.verdict)];
      MODELS.forEach(function (m) {
        var d = r.directions[m], arrow = d === "increase" ? "▲ " : d === "decrease" ? "▼ " : "■ ";
        row.push(arrow + d + (r.spend_change_pct && r.spend_change_pct[m] !== undefined ? " (" + signedPct(r.spend_change_pct[m]) + ")" : ""));
      });
      return row;
    });
    var rank = c.ranking;
    var fitRows = [];
    ["train", "test"].forEach(function (split) {
      if (!c.fit[split]) return;
      MODELS.forEach(function (m) {
        var f = c.fit[split][m];
        var flag = (c.fit.caveats && c.fit.caveats[m]) || holdoutBad(m) ? " (" + HOLDOUT_FLAG + ")" : "";
        if (f) fitRows.push([split + " · " + ML(m) + flag, num(f.r_squared), pct(f.mape, 1), pct(f.wmape, 1)]);
      });
    });
    var fitCaveats = c.fit.caveats ? Object.keys(c.fit.caveats).map(function (m) {
      return h("li", null, h("strong", { text: ML(m) + ": " }), c.fit.caveats[m]); }) : [];
    append(panel, [
      h("h2", { text: "Model comparison" }),
      h("p", { class: "lede", text: DATA.compare_basis || c.basis }),
      c.warnings.length ? h("div", { class: "note warn" }, h("strong", { text: "Before you compare: " }),
        h("ul", { class: "plain" }, (DATA.compare_warnings || c.warnings).map(function (w) { return h("li", { text: w }); }))) : null,
      card("In plain English", takeaway(TK.compare), h("p", { class: "summary-text", text: DATA.compare_summary || c.summary })),
      card("Do the models agree on each channel?",
        h("p", { class: "note", text: "✓ agree: ROI intervals overlap by at least half of the narrower one. ✕ disagree: they don't overlap at all, or two models' medians have opposite signs. ? inconclusive: they overlap by less than half, or a model's interval is wider than its ROI, so it can't support either call." }),
        table(["Channel", "Verdict"].concat(MODELS.map(function (m) {
          return ML(m) + " ROI" + (holdoutBad(m) ? " (" + HOLDOUT_FLAG + ")" : ""); })).concat(["Overlap", "Why"]), chanRows,
          MODELS.map(function (_, i) { return i + 2; }).concat([MODELS.length + 2]))),
      h("div", { class: "grid" },
        card("Ranking by ROI",
          takeaway(rank.same_order ? (MODELS.length > 2 ? "Every model ranks" : "Both models rank") + " the channels in the same order." :
            "The models rank channels differently" + (rank.swapped_pairs.length ? ": they swap " +
              rank.swapped_pairs.map(function (p) { return p.map(CL).join(" and "); }).join("; ") : "") + "."),
          h("ol", { class: "plain" }, MODELS.map(function (m) {
            return h("li", null, h("strong", { text: ML(m) + (holdoutBad(m) ? " (" + HOLDOUT_FLAG + ")" : "") + ": " }),
              rank.by_roi[m].map(CL).join(" > "));
          }))),
        card("Budget advice",
          takeaway(optRows.some(function (r) { return r[1].textContent.indexOf("conflict") >= 0; })
            ? "Their optimisers pull some channels in opposite directions." : "Their optimisers point the same way."),
          table(["Channel", "Verdict"].concat(MODELS.map(ML)), optRows),
          h("p", { class: "note", text: c.optimizer.note }))),
      fitRows.length ? card("Fit on the same holdout window",
        h("p", { class: "note", text: c.fit.holdout_window && c.fit.holdout_window.dates
          ? "Holdout: " + c.fit.holdout_window.dates.map(function (d) { return d.join(" to "); }).join(", ") : "" }),
        table(["Split · model", "R²", "MAPE", "wMAPE"], fitRows, [1, 2, 3]),
        fitCaveats.length ? h("div", { class: "note warn" }, h("strong", { text: "Not a clean holdout: " }),
          h("ul", { class: "plain" }, fitCaveats)) : null) : null
    ]);
  }

  // ------------------------------------------------------------ Other evidence
  // A no-media forecast benchmark and an MTA cross-check: evidence beside the
  // MMMs, never part of the comparison's verdicts.

  function methodLabel(m) {
    return m.replace(/_/g, " ").replace(/^markov\b/, "Markov").replace(/^shapley\b/, "Shapley")
      .replace(/^last click/, "Last click").replace(/^linear/, "Linear");
  }
  function mediaBadge(v) {
    if (v === "better") return badge("good", "✓", "beats it");
    if (v === "about the same") return badge("warn", "!", "about the same");
    if (v === "worse") return badge("bad", "✕", "worse");
    return badge("neutral", "?", v || "n/a");
  }
  function renderEvidence(panel) {
    var ev = DATA.evidence;
    append(panel, [
      h("h2", { text: "Other evidence" }),
      h("p", { class: "lede", text: "Evidence beside the MMMs, never part of the comparison's verdicts. " +
        "A no-media forecast is a benchmark: an MMM should predict held-out weeks better than it, or its media effects aren't helping. " +
        "Multi-touch attribution (MTA) is a digital cross-check: correlational, and blind to offline media. " +
        "Experiments (lift tests) remain the strongest evidence." }),
      ev.benchmarks.map(benchmarkCard),
      ev.mta.map(mtaCard)
    ]);
    ev.benchmarks.forEach(function (b, i) { makeChart("chart-bench-" + i, function () { return benchConfig(b); }); });
    ev.mta.forEach(function (x, i) { makeChart("chart-mta-" + i, function () { return mtaConfig(x); }); });
  }
  function benchmarkCard(b, i) {
    var cur = b.currency, rows = [];
    MODELS.forEach(function (m) {
      var a = b.models[m];
      rows.push([ML(m) + (holdoutBad(m) ? " (" + HOLDOUT_FLAG + ")" : ""), a.mmm ? pct(a.mmm.mape, 1) : "n/a", a.mmm ? num(a.mmm.r_squared) : "n/a",
        a.comparable ? mediaBadge(a.verdict) : badge("neutral", "?", "not comparable"),
        a.comparable ? signedPct(a.mape_improvement) : "",
        [a.text, a.weeks_compared ? " " + a.weeks_compared : "",
         a.holdout_caveat ? " " + a.holdout_caveat : ""].join("")]);
    });
    var t = b.primary.fit.test;
    rows.push([b.primary.label, pct(t.mape, 1), num(t.r_squared), "benchmark", "", "Same controls as the MMMs, no media."]);
    if (b.secondary) {
      var s2 = b.secondary.fit.test;
      rows.push([b.secondary.label, pct(s2.mape, 1), num(s2.r_squared), "context", "", "The outcome's own history only."]);
    }
    var fcRows = b.forecast.map(function (r) {
      var row = [r.date, money(r.actual, cur)];
      MODELS.forEach(function (m) {
        var p = (b.models[m].predictions || []).filter(function (x) { return x.date === r.date; })[0];
        row.push(p ? money(p.predicted, cur) : "—");
      });
      row.push(money(r.forecast, cur), money(r.lower, cur) + " to " + money(r.upper, cur));
      return row;
    });
    var win = b.holdout_window.dates.map(function (d) { return d.join(" to "); }).join(", ");
    return card("What media adds (" + b.forecast.length + " held-out weeks, " + win + ")",
      takeaway(b.takeaway),
      chartBox("chart-bench-" + i, "Held-out weeks: actual outcome, each model's prediction and the no-media forecast with its " +
        pct(b.interval_level) + " interval. " + b.takeaway),
      table(["Forecast", "Holdout MAPE", "Holdout R²", "Against no media", "MAPE change", "Reading"], rows, [1, 2, 4]),
      dataTable(["Week", "Actual"].concat(MODELS.map(ML)).concat(["No-media forecast", pct(b.interval_level) + " interval"]),
        fcRows, MODELS.map(function (_, k) { return k + 1; }).concat([MODELS.length + 2, MODELS.length + 3])),
      h("p", { class: "note", text: "The MMMs saw the held-out weeks' actual spend and controls; the no-media forecast saw the same controls but no media" +
        (b.secondary ? " (the dotted line is the outcome's own history alone)" : "") +
        ". Beating it is necessary, not sufficient, evidence that the media effects are right. Benchmark: " +
        b.name + " (" + b.engine + ")." +
        (b.notes && b.notes.data ? " " + b.notes.data : "") +
        (b.notes && b.notes.convergence ? " " + b.notes.convergence : "") }));
  }
  function benchConfig(b) {
    var cur = b.currency, labels = b.forecast.map(function (r) { return r.date; });
    var grey = css("--muted"), datasets = [
      { label: "lower", data: b.forecast.map(function (r) { return r.lower; }), borderWidth: 0, pointRadius: 0, fill: false },
      { label: "No-media " + pct(b.interval_level) + " interval", data: b.forecast.map(function (r) { return r.upper; }),
        borderWidth: 0, pointRadius: 0, fill: "-1", backgroundColor: grey + "33", pointStyle: "rect" },
      { label: "No-media forecast", data: b.forecast.map(function (r) { return r.forecast; }), borderColor: grey,
        backgroundColor: grey, borderDash: [6, 4], borderWidth: 2, pointRadius: 0, pointStyle: "line" }
    ];
    if (b.secondary) datasets.push({ label: "Outcome-only ARIMA", data: b.forecast.map(function (r) { return r.forecast_arima; }),
      borderColor: grey, backgroundColor: grey, borderDash: [2, 3], borderWidth: 1.5, pointRadius: 0, pointStyle: "line" });
    MODELS.forEach(function (m, mi) {
      var by = {};
      (b.models[m].predictions || []).forEach(function (p) { by[p.date] = p.predicted; });
      if (!Object.keys(by).length) return;
      datasets.push({ label: ML(m) + (holdoutBad(m) ? " (" + HOLDOUT_FLAG + ")" : ""),
        data: labels.map(function (d) { return by[d] === undefined ? null : by[d]; }),
        borderColor: modelColour(mi), backgroundColor: modelColour(mi), borderWidth: 1.5,
        pointStyle: MODEL_SHAPES[mi % 4], pointRadius: 5 });
    });
    datasets.push({ label: "Actual", data: b.forecast.map(function (r) { return r.actual; }), borderColor: css("--text"),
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
          tooltip: { filter: function (it) { return it.dataset.label !== "lower" && it.dataset.label.indexOf("interval") < 0; },
            callbacks: { label: function (it) { return it.dataset.label + ": " + money(it.parsed.y, cur); } } }
        }
      }
    };
  }
  function mtaCard(x, i) {
    var c = x.crosscheck, rows = [], n = 0;
    c.channels.forEach(function (r) {
      if (!r.measurable) {
        rows.push([CL(r.channel), "—", "—", "—"].concat(MODELS.map(function () { return "not measurable by MTA"; })));
        return;
      }
      c.methods.forEach(function (meth) {
        var a = r.mta[meth];
        if (!a) return;
        n++;
        rows.push([CL(r.channel), methodLabel(meth), money(a.spend, x.currency), num(a.roas)].concat(MODELS.map(function (m) {
          var q = (r.ratio[meth] || {})[m];
          return q === undefined || q === null ? "—" : num(q) + "× · " + r.reading[meth][m];
        })));
      });
    });
    var dark = c.channels.filter(function (r) { return !r.measurable; }).map(function (r) { return CL(r.channel); });
    return card("MTA cross-check" + (x.period ? " (" + x.period.replace("/", " to ") + ")" : ""),
      h("div", { class: "note warn" }, h("strong", { text: "Read MTA with care: " }),
        h("ul", { class: "plain" }, c.caveats.map(function (t) { return h("li", { text: t }); }))),
      takeaway(c.summary_label),
      c.warnings_label.length ? h("ul", { class: "plain note" }, c.warnings_label.map(function (w) { return h("li", { text: w }); })) : null,
      modelLegend(),
      chartBox("chart-mta-" + i, "MTA ROAS divided by each model's ROI, per channel and attribution method, on a log scale; 1 means they agree. " +
        c.summary_label, n > 8 ? "tall" : null),
      dark.length ? h("p", { class: "note", text: dark.join(", ") + (dark.length === 1 ? " is" : " are") +
        " not measurable by MTA: no tracked touchpoints, as is usual for offline media. That is not evidence of zero effect; the MMMs and lift tests are the evidence there." }) : null,
      table(["Channel", "Method", "Spend", "MTA ROAS"].concat(MODELS.map(function (m) { return "MTA ÷ " + ML(m) + " ROI"; })), rows, [2, 3]),
      h("p", { class: "note", text: c.note }));
  }
  function mtaConfig(x) {
    var c = x.crosscheck, labels = [], sets = MODELS.map(function () { return []; });
    c.channels.forEach(function (r) {
      if (!r.measurable) {
        labels.push(CL(r.channel) + " — not measurable by MTA");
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
          x: { type: "logarithmic", min: 0.02, max: 5, title: { display: true, text: "MTA ROAS ÷ MMM ROI (log scale)" },
               ticks: { callback: function (v) { return [0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5].indexOf(v) >= 0 ? v + "×" : ""; } } },
          y: { grid: { display: false } }
        },
        plugins: {
          legend: { display: false },
          tooltip: { filter: function (it) { return it.raw !== null; },
            callbacks: { label: function (it) { return it.dataset.label + ": MTA is " + num(it.raw[1]) + "× its ROI"; } } }
        }
      },
      plugins: [refLine(1, "1× = MTA and MMM agree", true)]
    };
  }

  // ------------------------------------------------------------ Health

  function renderHealth(panel) {
    append(panel, [
      h("h2", { text: "Model health" }),
      h("p", { class: "lede", text: "Exported fit diagnostics, turned into a verdict. Check these before acting on any number." }),
      h("div", { class: "stack" }, MODELS.map(function (m) {
        var hh = PM[m].health, fitRows = [];
        Object.keys(hh.fit || {}).forEach(function (level) {
          ["all", "train", "test"].forEach(function (split) {
            var f = hh.fit[level][split];
            if (f) fitRows.push([level + " · " + split + (split === "test" && holdoutBad(m) ? " (" + HOLDOUT_FLAG + ")" : ""),
              num(f.r_squared), pct(f.mape, 1), pct(f.wmape, 1)]);
          });
        });
        var adds = DATA.evidence ? DATA.evidence.benchmarks.map(function (b) { return b.models[m]; })
          .filter(function (a) { return a && a.comparable; }) : [];
        return card(ML(m), takeaway(TK.health[m]),
          h("p", null, verdictBadge(hh.verdict), " ", hh.explanation),
          adds.map(function (a) { return h("p", null, mediaBadge(a.verdict), " ", a.text +
            (holdoutBad(m) ? " (" + HOLDOUT_FLAG + ")" : "")); }),
          hh.warnings.length ? h("div", null, h("strong", { text: "Warnings" }),
            h("ul", { class: "plain" }, PM[m].health_text.warnings.map(function (w) { return h("li", { text: w }); }))) : null,
          h("dl", { class: "meta" },
            hh.source ? [h("dt", { text: "Source" }), h("dd", { text: hh.source })] : null,
            // Worded in Python from the shared standard's constants (fix 2).
            PM[m].standard.rhat_line ? [h("dt", { text: "Max R-hat" }), h("dd", { text: PM[m].standard.rhat_line })] : null,
            [h("dt", { text: "Shared standard" }), h("dd", null, statusBadge(PM[m].standard.status),
              hh.convergence_standard ? " " + hh.convergence_standard : null)],
            hh.health_score !== undefined && hh.health_score !== null ? [h("dt", { text: "Health score" }), h("dd", { text: String(hh.health_score) })] : null,
            [h("dt", { text: "Holdout" }), h("dd", { text: hh.holdout_window && hh.holdout_window.dates
              ? hh.holdout_window.dates.map(function (d) { return d.join(" to "); }).join(", ") +
                (hh.holdout_caveat ? ". " + hh.holdout_caveat : "") : (hh.holdout ? "yes" : "none") })]),
          hh.checks && hh.checks.length ? h("div", { style: "margin-top:12px" },
            table(["Check", "Status", "Message"], hh.checks.map(function (c) {
              return [c.name, statusBadge(c.status), PM[m].health_text.checks[hh.checks.indexOf(c)]]; }))) : null,
          fitRows.length ? h("div", { style: "margin-top:12px" },
            table(["Fit", "R²", "MAPE", "wMAPE"], fitRows, [1, 2, 3])) : null,
          hh.notes ? h("p", { class: "note", text: PM[m].health_text.notes.join(" ") }) : null);
      })),
      FAILED.length ? h("div", { class: "stack" }, FAILED.map(function (f) {
        // As the report's A17: the failing checks, never a result.
        return card(f.label + ": left out",
          h("p", null, verdictBadge("Not reliable"), " ", "Fails the shared health standard, so none of its " +
            "results are on this page."),
          table(["Check", "Status", "Message"], f.checks.map(function (c) {
            return [c.name, statusBadge(c.status), c.message]; })));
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
    document.getElementById("theme-label").textContent = themePref[0].toUpperCase() + themePref.slice(1);
    document.getElementById("theme-icon").textContent = themePref === "auto" ? "◐" : dark ? "☾" : "☀";
    document.getElementById("theme").setAttribute("aria-label", "Colour theme: " +
      (themePref === "auto" ? "follow system" : themePref) + ". Click to change.");
  }
  document.getElementById("theme").addEventListener("click", function () {
    themePref = THEMES[(THEMES.indexOf(themePref) + 1) % THEMES.length];
    try { localStorage.setItem("rapid-mmm-theme", themePref); } catch (e) { /* storage off */ }
    applyTheme(); rebuildCharts();
  });
  if (mql.addEventListener) mql.addEventListener("change", function () { if (themePref === "auto") { applyTheme(); rebuildCharts(); } });

  applyTheme();
  applyChartDefaults();
  document.getElementById("nochart").hidden = HAS_CHART;
  document.getElementById("subtitle").textContent = (HEALTH_ONLY
    ? "No model passes the health checks, so no results are shown"
    : MODELS.length > 1 ? MODELS.length + " models: " + MODELS.map(ML).join(", ") : "Model: " + ML(MODELS[0])) +
    (GEO ? " · geo: " + GL(GEO) : GEOS.length ? " · national" : "");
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
  document.getElementById("footer").textContent = "Built with " + DATA.generator +
    " from the same results code as the MCP tools. Charts: Chart.js. No data leaves this page.";
  setupTabs();

  // Dataset and geo pickers: each reloads the page with ?data= / ?geo=, keeping the tab.
  function setupControls() {
    var box = document.getElementById("controls");
    if (!box) return;
    function go(data, geo) {
      var q = new URLSearchParams();
      if (data) q.set("data", data);
      if (geo) q.set("geo", geo);
      var qs = q.toString();
      location.href = location.pathname + (qs ? "?" + qs : "") + location.hash;
    }
    if (DATASETS && DATASETS.length > 1) {
      append(box, h("label", { class: "ctl" }, "Dataset ",
        h("select", { id: "dataset-select", onchange: function (e) { go(e.target.value, null); } },
          DATASETS.map(function (d) { return h("option", { value: d.id, selected: d === DSET, text: d.label }); }))));
    }
    if (GEOS.length) {
      append(box, h("label", { class: "ctl" }, "Geo ",
        h("select", { id: "geo-select", onchange: function (e) { go(DSET && DSET.id, e.target.value); } },
          [h("option", { value: "", selected: !GEO, text: "National (all geos)" })].concat(
            GEOS.map(function (g) { return h("option", { value: g, selected: g === GEO, text: GL(g) }); })))));
    }
  }
})();
