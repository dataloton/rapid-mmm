// Screen 5: the setup is saved. It opens the example dashboard, and the
// user's own once a model is fitted, and gives the commands that fit one and
// the ones that connect an AI app (wizard/results.py finds them).
"use strict";

SCREENS.dashboard = (() => {
  const CONNECTS = { claude: "claude-desktop", gemini: "antigravity", cursor: "cursor" };        // about.js's apps, as `connect` names them

  let facts = null;

  /** The dashboard behind the first button. It is built as soon as the screen opens. */
  const first = () => (facts.models.length ? "own" : "example");
  const blocked = () => facts.verdict === "not ready";
  const fits = () => (blocked() ? [] : facts.fits ?? []);
  const checking = () => !blocked() && facts.to_fit > 0 && !facts.fits;       // which engines are ready isn't known yet

  /** What there is to show now. It is asked again when somebody comes back from the terminal. */
  async function look() {
    let found;
    try {
      found = await ask("results");
    } catch (problem) {
      trouble(problem);
      return;
    }
    const isNew = JSON.stringify(found) !== JSON.stringify(facts);
    facts = found;
    if (wizard.step !== "dashboard" || !isNew) return;
    draw();
    follow(first());
  }

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && wizard.step === "dashboard" && facts && !wizard.lost) look();
  });

  const card = (id, ...told) => el("section", { class: "card", "aria-labelledby": id }, el("h2", { id }, t(`dashboard.${id}`)), told);
  const path = (folder) => el("code", { class: "path" }, folder);

  // ------------------------------------------------------------ the dashboards

  function opens(name, tone) {
    const label = t(`dashboard.${name}.open`);
    const anew = () => { if (jobs[name]?.state === "failed") follow(name, true); };
    return el("div", { class: "act" },
      outside(`${facts.dashboards[name]}?lang=${said.code}`, label, { class: `button ${tone}`, id: `open-${name}`, onclick: anew },
        [icon("out", 18), label]),
      el("p", {}, t(`dashboard.${name}.what`, { models: facts.models.join(said.format.list.comma) })));
  }

  const failure = (problem) => [el("p", { class: "fact strong bad" }, icon("bad"), t("dashboard.failed")),
    parts(problem).map((part) => el("p", {}, part)), problem.details && el("pre", { lang: ENGLISH }, problem.details)];

  /** How the first dashboard is coming along, under its button. */
  function coming() {
    const { state = "running", result, error } = jobs[first()] ?? {};
    const told = {
      running: () => el("p", { class: "fact" }, el("span", { class: "spinner" }), t("dashboard.preparing")),
      failed: () => failure(new Refusal(error)),
      done: () => result.told.map((line) => el("p", {}, inEnglish(line))),
    };
    return el("div", { id: "coming", class: "coming", "data-state": state }, told[state]());
  }

  function dashboards() {
    const own = facts.models.length > 0;
    return [
      facts.problem && el("section", { class: "card alert" }, failure(new Refusal(facts.problem))),
      own && el("section", { class: "card" }, opens("own", "tinted"), coming(), !fits().length && !checking() && noHoldout()),
      card("example", opens("example", own ? "" : "tinted"), !own && coming())];
  }

  // -------------------------------------------------------------- the commands

  const noHoldout = () => !facts.holds_back && note("", el("p", {}, t("dashboard.fit.no_holdout")),
    el("p", {}, outside(wizard.known.links.holdout, t("dashboard.fit.holdout"))));

  function fit({ command: text, wrong_names: names, for_example: example }) {
    return text ? toCopy(text) : note("warn", el("p", {}, t("dashboard.fit.robyn",
      { n: names.length, names: names.join(said.format.list.comma), example })));
  }

  function toFit() {
    const goes = (step, label) => el("div", {}, button(t(label), { onclick: () => open(step) }));
    if (blocked()) return card("fit", note("warn", el("p", {}, t("dashboard.fit.not_ready"))), goes("check", "dashboard.fit.to_check"));
    if (checking()) return card("fit", el("div", { class: "going" }, SCREENS.system.going()));
    if (facts.ready === 0) return card("fit", el("p", {}, t("dashboard.fit.no_engine")), goes("system", "dashboard.fit.to_system"));
    const given = fits().filter(({ command: text }) => text).length;
    return fits().length > 0 && card("fit",
      given > 0 && el("p", {}, t(given > 1 ? "dashboard.fit.several" : "dashboard.fit.one")), fits().map(fit),
      given > 0 && [el("p", {}, t("dashboard.fit.time")), el("p", {}, rich("dashboard.fit.then", { command: command() }))], noHoldout(),
      el("p", {}, rich("dashboard.fit.configs", { folder: path(facts.configs) })));
  }

  // --------------------------------------------------------------- the AI apps

  function apps() {
    const { ai_apps: named, ai_use: use } = wizard.known.profile;
    const how = el("p", {}, outside(wizard.known.links.apps, t("dashboard.apps.how")));
    if (use === "web") return card("apps", el("p", {}, t("about.web_only")), how);
    const connects = named.filter((app) => app in CONNECTS).map((app) => facts.connect[CONNECTS[app]]);
    return card("apps",
      connects.map(({ name, command: text }) => [el("p", {}, t("dashboard.apps.connect", { app: name })), toCopy(text)]),
      connects.length === 0 && el("p", {}, t("dashboard.apps.all")),
      connects.length > 0 && !facts.models.length && el("p", {}, t("dashboard.apps.example")),
      named.includes("chatgpt") && el("p", {}, t("dashboard.apps.chatgpt")),
      named.includes("copilot") && el("p", {}, t("dashboard.apps.none", { app: "Microsoft Copilot" })), how);
  }

  // ---------------------------------------------------------------- the screen

  const elsewhere = (name) => outside(wizard.known.links[name], t(`dashboard.${name}`), { class: "button small" },
    [t(`dashboard.${name}`), icon("out", 18)]);

  return {
    jobs: ["example", "own", "doctor"],
    enter() {
      facts = null;
      look();
    },
    hear({ state }, name) {
      if (!facts) return;
      if (name === "doctor") {
        if (state !== "running") look();
        else if (checking()) SCREENS.system.goesOn();
        return;
      }
      if (name !== first()) return;
      if (byId("coming").dataset.state !== state) byId("coming").replaceWith(coming());
      if (state !== "done") tell(t(state === "failed" ? "dashboard.failed" : "dashboard.preparing"));
      if (checking() && !following.doctor) follow("doctor");             // only now: the slow steps take turns
    },
    intro: () => [],
    body: () => facts && [dashboards(), toFit(), apps(), el("div", { class: "links" },
      el("button", { type: "button", class: "small", id: "ask", onclick: askTheCommunity }, icon("talk", 18), t("dashboard.ask")),
      elsewhere("releases"), " ", elsewhere("linkedin"))],
    bar: () => [back("check"), el("p", { class: "where" }, rich("dashboard.finish.what", { folder: path(wizard.known.folder) })),
      onward(t("dashboard.finish"))],
    async next() {
      await ask("finish");
      for (const name of Object.keys(following)) following[name] = null;         // nobody is there to answer them
      lose(new Refusal({ code: "closed" }));
    },
  };
})();
