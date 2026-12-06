// Reads {models: {name: scenario_inputs}, cases: [{model, budget}]} from the
// file named on the command line, runs each case through mmm.js and prints
// the results as JSON. Used by tests/test_dashboard_parity.py.
"use strict";
const fs = require("fs");
const path = require("path");
const MMM = require(path.join(__dirname, "..", "..", "src", "meridian_mcp", "dashboard_assets", "mmm.js"));

const fixture = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const models = {};
for (const [name, inputs] of Object.entries(fixture.models)) models[name] = new MMM.Model(inputs);

const out = {
  scenarios: fixture.cases.map((c) => models[c.model].runScenario(c.budget)),
  interpolate: fixture.interpolate.map((c) => MMM.interpolate(c.points, c.spend, c.method)),
  quantile: fixture.quantile.map((c) => MMM.quantile(c.values, c.q)),
};
process.stdout.write(JSON.stringify(out));
