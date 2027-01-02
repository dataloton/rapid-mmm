// Screen 4: whether the data can be modelled. `rapid-mmm check` judges the
// file and wizard/findings.py picks a sentence for each thing it found; this
// file writes them in the reader's language, what blocks a fit first.
"use strict";

SCREENS.check = (() => {
  const FIGURES = ["weeks", "regions", "channels", "findings"];
  const opened = new Set();                                        // the closed groups that were opened

  const told = () => (jobs.check?.state === "done" ? jobs.check.result : null);
  const found = () => (told()?.verdict ? told() : null);
  const install = () => told()?.install;                           // the check isn't installed: the command for it
  const refusal = () => (jobs.check?.state === "failed" ? new Refusal(jobs.check.error) : null);
  const blocks = () => found()?.verdict === "not ready";
  /** Whether what is wrong is in the file, so that a corrected one helps. */
  const inTheFile = () => blocks() || Boolean(refusal() && said.has(`wizard.refused.${refusal().code}`));

  // ------------------------------------------------------------ the sentences

  /** A figure as the check writes it ("5,145,330", "1.4"), with the reader's own marks. */
  const figure = (text) => text.replace(/[,.]/g, (mark) => (mark === "." ? said.format.decimal : said.format.group));

  const weekday = (date) => new Intl.DateTimeFormat(said.code, { weekday: "long", timeZone: "UTC" }).format(new Date(date));

  /** Several values in one, with how many `more` there are: "a, b and 3 more", "a; b; and 3 more", "28, 29 or 30". */
  function listed({ list, by, more }) {
    const items = list.map(value), { comma, or } = said.format.list;
    const rest = more ? [t(`finding.${more[0]}`, more[1])] : [];
    if (by === "semicolon") return [...items, ...rest].join(said.format.clause_break);
    if (by === "list") return items.reduce((a, b) => t("finding.list", { a, b }));
    if (by === "or") return items.length < 2 ? items[0] : items.slice(0, -1).join(comma) + or + items.at(-1);
    return [items.join(comma), ...rest].join(" ");
  }

  /** A sentence's value (findings.py says which kinds there are). */
  function value(one) {
    if (Array.isArray(one)) return sentence(one).join("");         // a sentence inside another
    if (one?.figure) return figure(one.figure);
    if (one?.weekday) return weekday(one.weekday);
    if (one?.list) return listed(one);
    return one;
  }

  function sentence([key, values]) {
    const named = Object.entries(values);
    const settings = named.filter(([, one]) => one?.code).map(([name, one]) => [name, el("code", {}, one.code)]);
    return rich(`finding.${key}`, Object.fromEntries(settings),
      Object.fromEntries(named.filter(([, one]) => !one?.code).map(([name, one]) => [name, value(one)])));
  }

  /** What the page says about one check: a paragraph for each thing, or the check's own English. */
  function words(check, bold) {
    if (check.english) return el("p", {}, inEnglish(check.english));
    return check.said.map((paragraph) => {
      const parts = paragraph.flatMap((one, i) => (i ? [" ", ...sentence(one)] : sentence(one)));
      return el("p", {}, bold ? lead(parts) : parts);
    });
  }

  // --------------------------------------------------------------- the groups

  const count = (items) => el("span", { class: "count" }, String(items.length));
  const list = (items, sign) => el("ul", {}, items.map((one) => el("li", {}, icon(sign), el("div", {}, one))));

  const group = (name, tone, checks) => checks.length > 0 && el("section", { class: `card group ${tone}`, "aria-labelledby": name },
    el("h2", { id: name }, t(`check.${name}`), " ", count(checks)), list(checks.map((one) => words(one, true)), tone));

  const closed = (name, tone, items) => items.length > 0 && el("section", { class: `card group ${tone}` },
    el("details", { open: opened.has(name), ontoggle: ({ target }) => { opened[target.open ? "add" : "delete"](name); } },
      el("summary", { id: name }, t(`check.${name}`), " ", count(items), icon("closed", 18)), list(items, tone)));

  const figures = (facts) => el("dl", { class: "figures" }, FIGURES.map((name) => el("div", {}, el("dt", {}, t(`check.${name}`)),
    !facts ? el("dd", { class: "blank" })
      : facts[name] === null ? el("dd", { class: "words" }, t("check.national")) : el("dd", {}, String(facts[name])))));

  // ---------------------------------------------------------------- the screen

  /** For a file that is read where it is: it can be corrected there. */
  const correctIt = () => jobs.check.in_place && inTheFile()
    && el("p", { class: "strong" }, t("check.correct_it", { file: jobs.check.in_place }));

  function judged(facts) {
    const [n, weigh] = [facts.fix_first.length, facts.weigh.length];
    if (blocks()) {
      return verdict("bad", t("check.not_ready"),
        [el("p", {}, t("check.not_ready.told", { n, weigh })), el("p", {}, t("check.wont")), correctIt()]);
    }
    if (facts.verdict === "ready") return verdict("good", t("check.ready"), el("p", {}, t("check.ready.told")));
    return verdict("warn", t("check.caution"), el("p", {}, weigh ? t("check.caution.told", { n: weigh }) : t("check.caution.clean")));
  }

  function results(facts) {
    const { fix_first: first, weigh, passed, not_checked: not } = facts;
    const off = not.map((one) => words(one, false));
    if (facts.waiting) off.push(el("p", {}, t("check.after_fix")));
    if (facts.unanswered) {
      off.push(el("p", {}, t("check.questionnaire"), " ", outside(wizard.known.links.questionnaire, t("check.questionnaire.how"))));
    }
    return [judged(facts), figures({ ...facts, findings: first.length + weigh.length }),
      group("fix_first", "bad", first), group("weigh", "warn", weigh),
      closed("passed", "ok", passed.map((one) => words(one, false))), closed("not_checked", "off", off),
      el("p", {}, outside(wizard.known.links.requirements, t("check.looks_for")))];
  }

  const waiting = () => [
    el("section", { class: "card going" }, el("span", { class: "spinner" }), el("p", { class: "strong" }, t("check.running"))),
    figures(null)];

  const notInstalled = ({ command: text, stop_first: stop }) => el("section", { class: "card" },
    el("p", {}, lead(t("check.not_installed"))), toCopy(text), stop && el("p", {}, t("system.stop_first")));

  function stopped(problem) {
    const own = inTheFile() ? el("p", {}, lead(inOwnWords(problem))) : parts(problem).map((part) => el("p", {}, part));
    return verdict("bad", t("check.failed"), [own, problem.details && el("pre", { lang: ENGLISH }, problem.details), correctIt()]);
  }

  const goOn = (sign) => {
    if (sign) finished("check", sign);                             // a check that isn't installed hasn't been done
    open("dashboard");
  };

  return {
    jobs: ["check"],
    title: () => t(found() ? "check.title" : "step.check"),
    enter() {
      if (!told()) follow("check");
    },
    hear({ state }) {
      if (state === "running") {
        tell(t("check.running"));
        return;
      }
      draw();
      tell(refusal() ? t("check.failed") : install() ? t("check.not_installed") : byId("verdict").textContent);
    },
    intro: () => [],
    body() {
      if (refusal()) return stopped(refusal());
      if (install()) return notInstalled(install());
      return found() ? results(found()) : waiting();
    },
    bar() {
      if (!told() && !refusal()) return [back("data")];
      if (found() && !blocks()) return [back("data"), onward()];
      const anyway = button(t("check.anyway"), { class: "quiet", id: "anyway", onclick: () => goOn(blocks() && "warn") });
      return [back("data"), !refusal() && anyway,
        onward(t(inTheFile() && !jobs.check.in_place ? "check.choose_corrected" : "system.again"))];
    },
    async next() {
      if (!told() && !refusal()) return;
      if (found() && !blocks()) goOn("tick");
      else if (!inTheFile()) again("check");
      else if (jobs.check.in_place) await SCREENS.data.again();
      else {
        open("data");
        SCREENS.data.choose();
      }
    },
  };
})();
