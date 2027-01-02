// Screen 2: what works on this computer. `rapid-mmm doctor` finds it out
// (doctor.for_page); this file writes it in the reader's language.
"use strict";

SCREENS.system = (() => {
  const NAMES = { pymc: "PyMC-Marketing", meridian: "Google Meridian", robyn: "Robyn" };
  const STATUS = { ready: ["good", "ok"], missing: ["off", "off"], broken: ["warn", "warn"], unavailable: ["warn", "bad"] };
  const AVX2 = { true: "yes", false: "no", null: "unknown" };

  const name = (engine) => NAMES[engine] ?? t("system.hb");
  const found = () => (jobs.doctor?.state === "done" ? jobs.doctor.result : null);
  const checkAgain = () => button(t("system.again"), { onclick: () => again("doctor") });

  /** The line under "Checking this computer": which engine it is on. */
  function doing() {
    const now = jobs.doctor?.doing;
    if (!now) return "\u00a0";                             // the line keeps its place
    return now.env ? t("system.checking_in", { engine: name(now.engine), env: now.env })
      : t("system.checking", { engine: name(now.engine) });
  }

  // ---------------------------------------------------------------- the cards

  /** What was measured: [name, value, what it means]. Without a value, a place for it. */
  const cards = (rows) => el("dl", { class: rows.length === 4 ? "facts even" : "facts" }, rows.map(([title, value, note]) => el("div", {},
    el("dt", {}, title), value ? el("dd", {}, value) : el("dd", { class: "blank" }), note && el("dd", { class: "help" }, note))));

  /** That it is still going on, here and on the last screen. */
  const going = () => [el("span", { class: "spinner" }),
    el("div", {}, el("p", { class: "strong" }, t("system.running")), el("p", { id: "doing" }, doing()))];

  function goesOn() {
    if (byId("doing").textContent !== doing()) byId("doing").textContent = doing();
  }

  const waiting = () => [
    el("section", { class: "card going" }, going()),
    cards([[t("system.cpu")], [t("system.memory")], [t("system.disk")], [t("system.python")], [t("system.r")]])];

  function measured({ avx2, memory, disk, python, r, needs }) {
    const size = ({ gb }) => (gb === null ? t("system.unread") : t("system.gb", { n: said.marks(String(gb)) }));
    const forFits = {
      low: () => t("system.memory.low", { least: needs.memory }), some: () => t("system.memory.some", { good: needs.memory_good }),
      enough: () => t("system.memory.enough"),
    };
    const rows = [
      avx2 === "not needed" ? [t("system.cpu"), t("system.avx2.unneeded"), t("system.avx2.unneeded_note")]
        : [t("system.cpu"), t(`system.avx2.${AVX2[avx2]}`), t("system.avx2.note")],
      [t("system.memory"), size(memory), memory.level && forFits[memory.level]()],
      [t("system.disk"), size(disk), disk.level && (disk.level === "enough" ? t("system.disk.enough")
        : t("system.disk.some", { two: needs.disk, four: needs.disk_good }))],
      [t("system.python"), `Python ${python}`, t("system.python.note", { needed: needs.python })]];
    const robyn = r && (!r.there ? t("system.r.none") : r.robyn ? t("system.r.ready", { version: r.robyn }) : t("system.r.half"));
    return cards(robyn ? [...rows, [t("system.r"), robyn, t("system.r.note")]] : rows);
  }

  // --------------------------------------------------------------- the engines

  /** What is in an engine's way, and the commands for it. */
  function step(engine, { why, commands, seconds, arviz }, python) {
    const says = {
      avx2: () => [el("p", {}, t("system.step.avx2")), el("p", {}, outside(wizard.known.links.colab, t("system.colab")))],
      arviz: () => el("p", {}, t("system.step.arviz", { version: arviz })),
      broken: () => el("p", {}, t("system.step.broken")),
      missing: () => engine === "robyn" && el("p", {}, t("system.step.robyn")),
      python: () => el("p", {}, t("system.step.python", { version: python.split(".").slice(0, 2).join(".") })),
      r: () => el("p", {}, rich("system.step.r", { address: outside(wizard.known.links.r, "r-project.org", { class: "whole" }) })),
      r_package: () => el("p", {}, t("system.step.r_package")),
      unchecked: () => el("p", {}, t("system.step.unchecked", { seconds })),
    };
    return [says[why](), commands.map(toCopy)];
  }

  function engines({ engines: rows, python, forecast, problems }) {
    const ready = rows.filter(({ status }) => status === "ready").length;
    const row = ({ engine, status, env, steps }) => el("tr", { role: "row" },
      el("th", { scope: "row", role: "rowheader" }, name(engine)),
      el("td", { role: "cell" }, state(...STATUS[status], t(`system.status.${status}`))),
      el("td", { role: "cell", class: steps.length || env ? "fix" : "fix empty" },
        status === "ready" && env && el("p", {}, t("system.own_env", { env })), steps.map((one) => step(engine, one, python))));
    return el("section", { class: "card", "aria-labelledby": "engines" },
      el("h2", { id: "engines" }, t("system.engines")), el("p", {}, t("system.engines.what")),
      el("table", { class: "engines", role: "table", "aria-labelledby": "engines" },
        el("thead", { role: "rowgroup" }, el("tr", { role: "row" },
          ["engine", "status", "fix"].map((col) => el("th", { scope: "col", role: "columnheader" }, t(`system.col.${col}`))))),
        el("tbody", { role: "rowgroup" }, rows.map(row))),
      el("p", {}, t("system.no_install")),
      ready < 2 && note("warn", el("p", {}, t(ready ? "system.fewer.one" : "system.fewer.none")),
        !problems.length && el("p", {}, t("system.can_go_on"))),
      el("hr"),
      forecast.ready ? el("p", {}, t("system.forecast.ready"))
        : [el("p", {}, t("system.forecast.missing")), toCopy(forecast.command),
          forecast.stop_first && el("p", {}, t("system.stop_first"))]);
  }

  // ---------------------------------------------------------------- the screen

  function blocked({ problems, needs }) {
    const why = {
      python: ({ version }) => el("p", {}, t("system.why.python", { version, needed: needs.python })),
      models: ({ where, problem }) => [el("p", {}, t("system.why.models", { folder: where })), el("p", {}, inEnglish(problem))],
      folder: ({ where }) => el("p", {}, t("system.why.folder", { folder: where })),
    };
    return verdict("bad", t("system.cannot_read"),
      [problems.map((one) => why[one.why](one)), el("p", {}, t("system.fix_first"))], checkAgain());
  }

  const canGoOn = () => jobs.doctor?.state === "failed" || found()?.problems.length === 0;

  return {
    going,
    goesOn,
    jobs: ["doctor"],
    enter() {
      if (!found()) follow("doctor");
    },
    /** How the check is going: the line changes in place, and the end draws the screen again. */
    hear(told) {
      if (told.state === "running") {
        if (!byId("doing")) draw();
        goesOn();
        if (told.doing) tell(doing());
        return;
      }
      if (told.state === "failed") {
        trouble(new Refusal(told.error));
        return;
      }
      draw();
      tell(t(found().problems.length ? "system.cannot_read" : "system.can_read"));
    },
    intro: () => [],
    body() {
      const facts = found();
      if (jobs.doctor?.state === "failed") return el("div", {}, checkAgain());
      if (!facts) return waiting();
      return [facts.problems.length ? blocked(facts) : verdict("good", t("system.can_read"), [], checkAgain()),
        measured(facts), engines(facts)];
    },
    bar: () => [back("about"), canGoOn() && onward()],
    next() {
      if (!canGoOn()) return;
      finished("system");
      open("data");
    },
  };
})();
