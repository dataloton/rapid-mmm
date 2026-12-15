/* Scenario maths for the dashboard, a line-for-line port of results.py:
 * interpolate (PCHIP with its concavity guard, and linear), quantile,
 * MMMResults._ci, _share, _synergy, _evaluate and run_scenario.
 * tests/test_dashboard_parity.py runs this file under Node and checks it
 * against the Python on the same exports. Change both together. */
(function (root) {
  "use strict";

  function sign(v) { return v < 0 ? -1 : 1; }

  // results._edge_slope
  function edgeSlope(h0, h1, d0, d1) {
    var e = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1);
    if (sign(e) !== sign(d0)) return 0;
    if (sign(d0) !== sign(d1) && Math.abs(e) > Math.abs(3 * d0)) return 3 * d0;
    return e;
  }

  // results._hermite: knots and guarded per-segment end slopes, cached per curve.
  var cache = typeof WeakMap !== "undefined" ? new WeakMap() : null;
  function hermite(points) {
    if (cache && cache.has(points)) return cache.get(points);
    var xs = [], ys = [], k;
    if (points.length && points[0][0] > 0) { xs.push(0); ys.push(0); }
    for (k = 0; k < points.length; k++) {
      var x = points[k][0], y = points[k][1];
      if (xs.length && x === xs[xs.length - 1]) ys[ys.length - 1] = y;
      else { xs.push(x); ys.push(y); }
    }
    var n = xs.length, out;
    if (n < 2) {
      out = [xs, ys, [], []];
    } else {
      var h = [], d = [], m;
      for (k = 0; k < n - 1; k++) { h.push(xs[k + 1] - xs[k]); d.push((ys[k + 1] - ys[k]) / h[k]); }
      if (n === 2) m = [d[0], d[0]];
      else {
        m = [];
        for (k = 0; k < n; k++) m.push(0);
        for (k = 1; k < n - 1; k++) {
          if (d[k - 1] * d[k] > 0) {
            var w1 = 2 * h[k] + h[k - 1], w2 = h[k] + 2 * h[k - 1];
            m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k]);
          }
        }
        m[0] = edgeSlope(h[0], h[1], d[0], d[1]);
        m[n - 1] = edgeSlope(h[n - 2], h[n - 3], d[n - 2], d[n - 3]);
      }
      var start = [], end = [];
      for (k = 0; k < n - 1; k++) { start.push(m[k]); end.push(m[k + 1]); }
      for (k = 0; k < n - 1; k++) {
        var a = start[k] - d[k], b = d[k] - end[k];
        if (a >= 0 && b >= 0) {
          if (a > 2 * b) start[k] = d[k] + 2 * b;
          else if (2 * a < b) end[k] = d[k] - 2 * a;
        }
      }
      out = [xs, ys, start, end];
    }
    if (cache) cache.set(points, out);
    return out;
  }

  function pchipValue(points, spend) {
    if (spend <= 0 || !points.length) return 0;
    var hm = hermite(points), xs = hm[0], ys = hm[1], start = hm[2], end = hm[3], n = xs.length;
    if (spend >= xs[n - 1]) return ys[n - 1];
    if (n < 2) return 0;
    // bisect_right(xs, spend) - 1
    var lo = 0, hi = n;
    while (lo < hi) {
      var mid = (lo + hi) >> 1;
      if (spend < xs[mid]) hi = mid; else lo = mid + 1;
    }
    var i = lo - 1;
    var x0 = xs[i], hh = xs[i + 1] - x0, t = (spend - x0) / hh, u = 1 - t;
    return ((1 + 2 * t) * u * u * ys[i] + t * u * u * hh * start[i]
            + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * hh * end[i]);
  }

  // results.interpolate: (0, 0) below the first point, flat above the last.
  function interpolate(points, spend, method) {
    if (method === undefined || method === "pchip") return pchipValue(points, spend);
    if (method !== "linear") throw new Error("interpolation must be pchip or linear, got " + method);
    if (spend <= 0 || !points.length) return 0;
    var n = points.length;
    if (spend >= points[n - 1][0]) return points[n - 1][1];
    // bisect_left on the spends
    var lo = 0, hi = n;
    while (lo < hi) {
      var mid = (lo + hi) >> 1;
      if (points[mid][0] < spend) lo = mid + 1; else hi = mid;
    }
    var i = lo;
    var x0 = i === 0 ? 0 : points[i - 1][0], y0 = i === 0 ? 0 : points[i - 1][1];
    var x1 = points[i][0], y1 = points[i][1];
    if (x1 === x0) return y1;
    return y0 + (y1 - y0) * (spend - x0) / (x1 - x0);
  }

  // results.quantile: linear interpolation, q in [0, 1].
  function quantile(values, q) {
    if (!values.length) throw new Error("no values");
    var s = values.slice().sort(function (a, b) { return a - b; });
    var pos = (s.length - 1) * q;
    var lo = Math.floor(pos), hi = Math.ceil(pos);
    return s[lo] + (s[hi] - s[lo]) * (pos - lo);
  }

  // results._change: scenario minus current, item by item, so an unchanged
  // budget gives exactly 0.
  function change(cur, nw) {
    var t = 0;
    Object.keys(cur[0]).forEach(function (k) { t += nw[0][k] - cur[0][k]; });
    var u = 0;
    Object.keys(cur[1]).forEach(function (k) { u += nw[1][k] - cur[1][k]; });
    return t + u;
  }

  function sum(xs) {
    var t = 0;
    for (var i = 0; i < xs.length; i++) t += xs[i];
    return t;
  }

  function values(obj) {
    return Object.keys(obj).map(function (k) { return obj[k]; });
  }

  // A model as embedded by dashboard.scenario_inputs.
  function Model(inputs) {
    this.inputs = inputs;
    this.names = Object.keys(inputs.channels);
    this.nDraws = this.names.length
      ? Math.min.apply(null, this.names.map(function (n) { return inputs.channels[n].draws.length; }))
      : 0;
    this.interactions = inputs.interactions.map(function (i) {
      return { a: i.channel_a, b: i.channel_b, lift: i.lift, liftDraws: i.lift_draws || [],
               name: i.channel_a + " x " + i.channel_b };
    });
    this.sorted = this.names.slice().sort();
    this.ciLevel = inputs.ci_level;
    this.method = inputs.interpolation || "pchip";
    this.modelSelection = inputs.uncertainty_kind === "model_selection";
  }

  // Channel.predict on the point curve (draw === null) or one draw.
  Model.prototype.predict = function (name, spend, draw) {
    var c = this.inputs.channels[name];
    if (spend < 0) throw new Error("spend for " + name + " must be >= 0, got " + spend);
    if (draw !== null) return interpolate(c.draws[draw], spend, this.method);
    if (!c.curve.length) return spend === c.spend ? c.incremental_outcome : NaN;
    return interpolate(c.curve, spend, this.method);
  };

  Model.prototype.maxCurveSpend = function (name) {
    var c = this.inputs.channels[name];
    return c.curve.length ? c.curve[c.curve.length - 1][0] : c.spend;
  };

  // MMMResults._synergy
  Model.prototype.synergy = function (inter, spend, draw) {
    var ratio = 1;
    var pair = [inter.a, inter.b];
    for (var k = 0; k < 2; k++) {
      var name = pair[k];
      var current = this.predict(name, this.inputs.channels[name].spend, draw);
      if (!current || isNaN(current)) return 0;
      ratio *= this.predict(name, spend[name], draw) / current;
    }
    // Interaction.lift_at: the draw's own lift when the model estimated it.
    var lift = draw !== null && inter.liftDraws.length ? inter.liftDraws[draw] : inter.lift;
    return lift * ratio;
  };

  // MMMResults._evaluate: [per channel, per interaction].
  Model.prototype.evaluate = function (spend, draw) {
    var self = this, perChannel = {}, perInter = {};
    Object.keys(spend).forEach(function (n) { perChannel[n] = self.predict(n, spend[n], draw); });
    this.interactions.forEach(function (i) { perInter[i.name] = self.synergy(i, spend, draw); });
    return [perChannel, perInter];
  };

  // MMMResults._ci: credible interval, or the full range for model-selection spread.
  Model.prototype.ci = function (vals) {
    if (this.modelSelection) return [Math.min.apply(null, vals), Math.max.apply(null, vals)];
    var tail = (1 - this.ciLevel) / 2;
    return [quantile(vals, tail), quantile(vals, 1 - tail)];
  };

  // MMMResults._share for "change_positive" and "net_positive".
  var SHARE_KEYS = { change_positive: ["models_with_gain", "probability_change_positive"],
                     net_positive: ["models_with_net_gain", "probability_net_positive"] };
  Model.prototype.share = function (flags, what) {
    var k = flags.filter(function (f) { return f; }).length, n = flags.length, out = {};
    if (this.modelSelection) out[SHARE_KEYS[what][0]] = { count: k, of: n, text: k + " of " + n + " models" };
    else out[SHARE_KEYS[what][1]] = k / n;
    return out;
  };

  // results._spend_change: 0 when the total is the same but for rounding.
  function spendChange(current, scenario) {
    var t = 0;
    Object.keys(current).forEach(function (n) { t += scenario[n] - current[n]; });
    return Math.abs(t) <= 1e-6 * sum(values(current)) ? 0 : t;
  }

  Model.prototype.currentSpend = function () {
    var out = {}, ch = this.inputs.channels;
    this.names.forEach(function (n) { out[n] = ch[n].spend; });
    return out;
  };

  // MMMResults.run_scenario: the numbers the planner shows.
  Model.prototype.runScenario = function (budget) {
    var self = this;
    Object.keys(budget).forEach(function (n) {
      if (!(n in self.inputs.channels)) throw new Error("Unknown channel " + n);
      if (budget[n] < 0) throw new Error("spend for " + n + " must be >= 0, got " + budget[n]);
    });
    var current = this.currentSpend(), scenario = {};
    this.names.forEach(function (n) { scenario[n] = n in budget ? Number(budget[n]) : current[n]; });

    var cur = this.evaluate(current, null), nw = this.evaluate(scenario, null);
    var dCur = [], dNew = [];
    for (var d = 0; d < this.nDraws; d++) {
      dCur.push(this.evaluate(current, d));
      dNew.push(this.evaluate(scenario, d));
    }

    var rows = this.sorted.map(function (name) {
      var r = {
        channel: name,
        current_spend: current[name],
        scenario_spend: scenario[name],
        current_incremental_outcome: cur[0][name],
        scenario_incremental_outcome: nw[0][name],
        change: nw[0][name] - cur[0][name]
      };
      if (scenario[name] > self.maxCurveSpend(name)) {
        r.warning = "spend is beyond the model's curve; treated as fully saturated";
      }
      if (self.nDraws) {
        r.change_ci = self.ci(dCur.map(function (c, k) { return dNew[k][0][name] - c[0][name]; }));
      }
      return r;
    });

    var interRows = this.interactions.map(function (i) {
      var r = {
        channels: [i.a, i.b],
        current_outcome: cur[1][i.name],
        scenario_outcome: nw[1][i.name],
        change: nw[1][i.name] - cur[1][i.name]
      };
      if (self.nDraws) {
        r.change_ci = self.ci(dCur.map(function (c, k) { return dNew[k][1][i.name] - c[1][i.name]; }));
      }
      return r;
    });

    var curSpend = sum(values(current)), newSpend = sum(values(scenario));
    var curOut = sum(values(cur[0])) + sum(values(cur[1]));
    var newOut = sum(values(nw[0])) + sum(values(nw[1]));
    var out = {
      total_current_spend: curSpend,
      total_scenario_spend: newSpend,
      total_current_incremental_outcome: curOut,
      total_scenario_incremental_outcome: newOut,
      total_change: change(cur, nw),
      scenario_roi: newSpend ? newOut / newSpend : null,
      channels: rows
    };
    if (interRows.length) out.interactions = interRows;
    function add(sh) { Object.keys(sh).forEach(function (key) { out[key] = sh[key]; }); }
    var changes = dCur.map(function (c, k) { return change(c, dNew[k]); });
    if (this.nDraws) {
      out.total_change_ci = this.ci(changes);
      add(this.share(changes.map(function (v) { return v > 0; }), "change_positive"));
    }
    var extra = out.spend_change = spendChange(current, scenario);
    if (this.inputs.money_outcome) {
      out.net_change = out.total_change - extra;
      if (this.nDraws) {
        var net = changes.map(function (v) { return v - extra; });
        out.net_change_ci = this.ci(net);
        add(this.share(net.map(function (v) { return v > 0; }), "net_positive"));
      }
    }
    return out;
  };

  var api = { interpolate: interpolate, quantile: quantile, Model: Model };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.MMM = api;
})(this);
