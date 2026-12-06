/* Scenario maths for the dashboard, a line-for-line port of results.py:
 * interpolate, quantile, MMMResults._synergy, _evaluate and run_scenario.
 * tests/test_dashboard_parity.py runs this file under Node and checks it
 * against the Python on the same exports. Change both together. */
(function (root) {
  "use strict";

  // results.interpolate: (0, 0) below the first point, flat above the last.
  function interpolate(points, spend) {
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
      return { a: i.channel_a, b: i.channel_b, lift: i.lift, name: i.channel_a + " x " + i.channel_b };
    });
    this.sorted = this.names.slice().sort();
    this.ciLevel = inputs.ci_level;
  }

  // Channel.predict on the point curve (draw === null) or one draw.
  Model.prototype.predict = function (name, spend, draw) {
    var c = this.inputs.channels[name];
    if (spend < 0) throw new Error("spend for " + name + " must be >= 0, got " + spend);
    if (draw !== null) return interpolate(c.draws[draw], spend);
    if (!c.curve.length) return spend === c.spend ? c.incremental_outcome : NaN;
    return interpolate(c.curve, spend);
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
    return inter.lift * ratio;
  };

  // MMMResults._evaluate: [per channel, per interaction].
  Model.prototype.evaluate = function (spend, draw) {
    var self = this, perChannel = {}, perInter = {};
    Object.keys(spend).forEach(function (n) { perChannel[n] = self.predict(n, spend[n], draw); });
    this.interactions.forEach(function (i) { perInter[i.name] = self.synergy(i, spend, draw); });
    return [perChannel, perInter];
  };

  Model.prototype.ci = function (vals) {
    var tail = (1 - this.ciLevel) / 2;
    return [quantile(vals, tail), quantile(vals, 1 - tail)];
  };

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
      total_change: newOut - curOut,
      scenario_roi: newSpend ? newOut / newSpend : null,
      channels: rows
    };
    if (interRows.length) out.interactions = interRows;
    if (this.nDraws) {
      var changes = dCur.map(function (c, k) {
        var n = dNew[k];
        return sum(values(n[0])) + sum(values(n[1])) - sum(values(c[0])) - sum(values(c[1]));
      });
      out.total_change_ci = this.ci(changes);
      out.probability_change_positive =
        changes.filter(function (v) { return v > 0; }).length / changes.length;
    }
    return out;
  };

  var api = { interpolate: interpolate, quantile: quantile, Model: Model };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.MMM = api;
})(this);
