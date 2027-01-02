// The setup wizard's page (docs/design/setup_wizard.md): the door, the texts
// and the frame around the five screens. Each screen has a file of its own
// and adds itself to SCREENS.
//
// The key in the address is swapped, once, for a session token. The token
// stays in this tab's sessionStorage, so a reload works, and goes in a header
// on every request. Everything is written as text nodes, never as HTML.
"use strict";

const STEPS = ["about", "system", "data", "check", "dashboard"];
const SCREENS = {};
const COMMAND = "rapid-mmm wizard";
const ENGLISH = "en";
const byId = (id) => document.getElementById(id);

const wizard = {
  known: null,           // what the server said last: version, folder, file, language, profile
  step: STEPS[0],
  done: {},              // the steps finished so far, which can be opened again, each with its sign: "tick" or "warn"
  lost: null,            // why the page can't go on, once it can't
  problem: null,         // what the server refused on this screen
};

// ------------------------------------------------------------------ the door

// Some browser settings block storage. The page then works until it is reloaded.
const kept = (() => {
  let store = null;
  try {
    store = window.sessionStorage;
  } catch { /* the page keeps nothing */ }
  return {
    get: (name) => store?.getItem(`rapid-mmm-wizard-${name}`) ?? null,
    set: (name, value) => store?.setItem(`rapid-mmm-wizard-${name}`, value),
    drop: (name) => store?.removeItem(`rapid-mmm-wizard-${name}`),
  };
})();
let token = null;

/** What the wizard refused, in its three parts. `code` names the ones the
 * page has in both languages, with the `values` they need. A bug (its code is
 * "bug") has the address to report it at and the details that go in the report. */
class Refusal extends Error {
  constructor({ code, values = {}, what, why, next_step, address, details, log }) {
    super(what);
    Object.assign(this, { code, values, why, next: next_step, address });
    this.details = details && `Details: ${details}${log ? `\nFull details: ${log}` : ""}`;
  }
}

const ask = (action, body = {}) => send(action, JSON.stringify(body), { "Content-Type": "application/json" });

async function send(action, body, headers) {
  if (token) headers["X-Wizard-Token"] = token;
  let answer;
  try {
    answer = await fetch(`/api/${action}`, { method: "POST", headers, body });
  } catch {
    throw new Refusal({ code: "stopped" });
  }
  const told = await answer.json();
  if (!answer.ok) throw new Refusal(told.error);
  return told;
}

async function connect() {
  const key = new URLSearchParams(location.hash.slice(1)).get("key");
  history.replaceState(null, "", location.pathname);       // first: out of the address bar
  token = kept.get("token");
  if (key) {
    try {
      token = (await ask("session", { key })).token;
      kept.set("token", token);
    } catch (refusal) {
      if (!token) throw refusal;                           // this tab used the key itself, earlier
    }
  }
  return ask("state");
}

// ----------------------------------------------------------------- the texts

let languages = {};      // each language's texts and formats, as i18n.js wants them
let said = null;         // the language on the page

/** The commands are for PowerShell on Windows: one that starts with & only works there. */
const t = (key, values) => said.t(`wizard.${key}`, { windows: wizard.known?.windows ? "yes" : "no", ...values });

/** A text with elements in place of some values: a command in <code>, say. */
function rich(key, elements, values = {}) {
  const names = Object.keys(elements);
  const marked = t(key, { ...values, ...Object.fromEntries(names.map((name, i) => [name, `\u0000${i}\u0000`])) });
  return marked.split("\u0000").map((part, i) => (i % 2 ? elements[names[part]] : part));
}

/** The first language the page has: one chosen in this tab, else the one the
 * models folder names, else the browser's, else English. */
function firstLanguage(...wished) {
  const codes = wished.flat().filter(Boolean).flatMap((code) => [code, code.split("-")[0].toLowerCase()]);
  return codes.find((code) => code in languages) ?? ENGLISH;
}

function speak(code) {
  said = new MMMText.Language(code, languages[code]);
  document.documentElement.lang = code;
  document.documentElement.dir = languages[code].dir;
  document.title = t("tab");
  byId("setup").textContent = t("setup");
  fill(byId("local"), icon("computer"), t("local"));
  byId("language-name").textContent = t("language");
  byId("language").value = code;
}

// ------------------------------------------------------------------ elements

/** Put these in `node`, in place of what it held. A part that isn't needed (null, false) is left out. */
const fill = (node, ...children) => node.replaceChildren(...children.flat(Infinity).filter((child) => child != null && child !== false));

/** An element with its attributes, listeners (`onclick`) and children. */
function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value === true) node.setAttribute(name, "");
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  fill(node, children);
  return node;
}

const CIRCLE = "M10 2.5a7.5 7.5 0 100 15 7.5 7.5 0 000-15z";
const ICONS = {
  bad: `${CIRCLE}M7.3 7.3l5.4 5.4M12.7 7.3l-5.4 5.4`,
  closed: "M7.5 4.5l5.5 5.5-5.5 5.5",
  computer: "M3 4h14v9.5H3zM7 17h6M10 13.5V17",
  copy: "M7.5 7.5h9v9h-9zM4.5 12.5h-1v-9h9v1",
  down: "M5 8l5 5 5-5",
  file: "M5 2.5h6.5L15.5 6.5v11H5zM11.5 2.5v4h4M7.5 10.5h5.5M7.5 13.5h5.5",
  globe: `${CIRCLE}M2.7 10h14.6M10 2.5c2.4 2 3.4 4.6 3.4 7.5s-1 5.5-3.4 7.5c-2.4-2-3.4-4.6-3.4-7.5s1-5.5 3.4-7.5z`,
  info: `${CIRCLE}M10 9v4.5M10 6.4v.1`,
  off: `${CIRCLE}M6.5 10h7`,
  ok: `${CIRCLE}M6.7 10.3l2.3 2.3 4.4-4.8`,
  out: "M8 4H4v12h12v-4M11.5 3.5h5v5M16.5 3.5L9 11",
  talk: "M3 4h14v10H9l-3.5 3v-3H3z",
  tick: "M4 10.5l4 4 8-9",
  up: "M10 13V3.5M6 7.5l4-4 4 4M3.5 16.5h13",
  warn: "M10 3L2.4 16.5h15.2zM10 8v4M10 14.2v.1",
};

/** Decoration beside a word that says the same, so a screen reader skips it. */
function icon(name, size = 20) {
  const [svg, path] = ["svg", "path"].map((tag) => document.createElementNS("http://www.w3.org/2000/svg", tag));
  const attributes = { class: `icon ${name}`, viewBox: "0 0 20 20", width: size, height: size, "aria-hidden": "true" };
  for (const [key, value] of Object.entries(attributes)) svg.setAttribute(key, value);
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

const button = (label, attributes) => el("button", { type: "button", ...attributes }, label);
const back = (step) => button(t("back"), { id: "back", onclick: () => open(step) });
const onward = (label = t("continue")) => el("button", { type: "submit", form: "screen", class: "main", id: "next" }, label);

/** What opens the wizard again. With a folder of one's own it is long, and may break. */
function command() {
  const text = wizard.known?.command ?? COMMAND;
  return el("code", { class: text !== COMMAND && "path" }, text);
}

/** A link that opens in a tab of its own, so that the setup stays open. `inside`: what it shows, with a sign beside its name. */
const outside = (address, name, attributes = {}, inside = name) => el("a",
  { href: address, target: "_blank", rel: "noreferrer", "aria-label": t("new_tab", { link: name }), ...attributes }, inside);

/** What opens the question box, beside the steps or under the screen. */
const stuck = (place) => el("button", { type: "button", class: `quiet ${place}`, id: `stuck-${place}`, onclick: askTheCommunity },
  icon("talk", 18), t("stuck"));

/** Say something to a screen reader, wherever the focus is. A slow step says the same words every
 * second, which isn't news. The line is emptied soon after, so that nobody finds old news on the page. */
const news = { text: "", timer: 0 };
function tell(text) {
  clearTimeout(news.timer);
  if (text !== news.text) byId("news").textContent = news.text = text;
  if (text) news.timer = setTimeout(() => tell(""), 5000);
}

/** A command, with a button that copies it. A browser that doesn't allow
 * that gets the command selected, ready for Ctrl+C. */
let commands = 0;
function toCopy(text) {
  const id = `command-${++commands}`;
  const label = el("span", {}, t("copy"));
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      window.getSelection().selectAllChildren(byId(id));
      return;
    }
    label.textContent = t("copied");
    tell(t("copied"));
    setTimeout(() => {
      label.textContent = t("copy");
      tell("");
    }, 2000);
  };
  const parts = text.split(/(--[a-z-]+)/).map((part, i) => (i % 2 ? el("span", { class: "option" }, part) : part));
  return el("div", { class: text.length > 22 ? "to-copy long" : "to-copy" }, el("code", { id }, parts),
    el("button", { type: "button", class: "small", "aria-describedby": id, onclick: copy }, icon("copy", 18), label));
}

/** A word on how something is, with its sign. `tone`: good, warn, bad or off. */
const state = (tone, sign, word) => el("span", { class: `state ${tone}` }, icon(sign, 18), word);

const note = (tone, ...told) => el("div", { class: `note ${tone}` }, icon(tone === "warn" ? "warn" : "info"), el("div", {}, told));

/** What a check found, at the top of its screen, before any detail. */
const verdict = (tone, title, told, action) => el("section", { class: `card verdict ${tone}`, "aria-labelledby": "verdict" },
  el("span", { class: "sign" }, icon({ good: "ok", warn: "warn", bad: "bad" }[tone], 26)),
  el("div", { class: "told" }, el("h2", { id: "verdict" }, title), told), action);

/** Words that only the program has, in its own English. */
const inEnglish = (text) => [said.code !== ENGLISH && `${t("in_english")} `, el("span", { lang: ENGLISH }, text)];

/** A text field, its help under it, and what is wrong with it in between. */
function field(id, { label, help, wrong, ...input }) {
  const about = [wrong && `${id}-wrong`, help && `${id}-help`].filter(Boolean).join(" ");
  return el("div", { class: "field", id: `${id}-field` },
    el("label", { for: id }, label),
    el("input", { id, type: "text", ...input, "aria-describedby": about || null, "aria-invalid": wrong ? "true" : null }),
    wrongAt(id, wrong),
    help && el("p", { class: "help", id: `${id}-help` }, help));
}

/** One answer of a question: a radio button, or a checkbox where several can be given. */
const choice = (type, name, value, label, checked, onchange) => el("label", { class: "choice" },
  el("input", { type, name, value, checked, onchange, id: `${name}-${value}` }), el("span", {}, label));

/** A list to choose one from: [value, label] each. */
const menu = (id, options, chosen, attributes) => el("span", { class: "menu" },
  el("select", { id, ...attributes }, options.map(([value, label]) => el("option", { value, selected: value === chosen }, label))),
  icon("down", 18));

/** What is wrong with a field, under it. The field names it in `aria-describedby`. */
const wrongAt = (id, text) => text && el("p", { class: "wrong", id: `${id}-wrong` }, icon("bad", 18), el("span", {}, text));

/** A sentence with its first words in bold: what happened, before what it means. */
function lead(told) {
  const parts = [told].flat();
  const at = parts.findIndex((part) => FIRST_WORDS.test(part));
  if (at < 0) return told;
  const [first] = parts[at].match(FIRST_WORDS);
  return [el("b", {}, parts.slice(0, at), first), parts[at].slice(first.length), parts.slice(at + 1)];
}
const FIRST_WORDS = /^.*?[:.?](?=\s)/s;

/** A box over the page, which can't be used until it is closed: with one of
 * its buttons, or Escape. The focus then goes back to where it was, also when
 * the page has been drawn again behind it. */
function box(inside, end, title = null) {
  const from = document.activeElement?.id;
  const closed = () => {
    dialog.remove();
    byId(from)?.focus();
  };
  const dialog = el("dialog", { class: "box", "aria-labelledby": "box-title", onclose: closed },
    title && el("h2", { id: "box-title" }, title), el("div", { class: "inner" }, inside), el("div", { class: "end" }, end));
  document.body.append(dialog);
  dialog.showModal();
}
const closeBox = () => document.querySelector("dialog").close();

/** What to correct on this screen, with a link to each field. It takes the focus. */
function toCorrect(wrongs) {
  const link = ([id, text]) => el("li", {},
    el("a", { href: `#${id}`, onclick: (event) => { event.preventDefault(); byId(id).focus(); } }, text));
  return el("section", { class: "card alert", id: "told", tabindex: "-1", "aria-labelledby": "told-title" },
    el("h2", { id: "told-title" }, icon("bad", 22), t("to_correct", { n: wrongs.length })),
    el("ul", {}, wrongs.map(link)));
}

/** The page can't go on after one of these: the wizard has stopped, or never let it in. */
const ends = (problem) => said.has(`wizard.lost.${problem.code}`);

/** What a refusal says, a paragraph for each part. The second and the third
 * start in lower case, since they follow the terminal's labels. What the page
 * has no text for is in the wizard's English, and says so on another page. */
function parts(problem) {
  if (problem.code === "bug") return [rich("bug", { address: outside(problem.address, problem.address) })];
  if (ends(problem)) {
    const key = `lost.${problem.code}`;
    return [t(key), [`${t("why")} `, rich(`${key}.why`, { error: problem.why ?? "" })],
      [`${t("what_to_do")} `, rich(`${key}.next`, { command: command() })]];
  }
  const own = (text) => el("span", { lang: ENGLISH }, text);
  return [inEnglish(problem.message), [`${t("why")} `, own(problem.why)], [`${t("what_to_do")} `, own(problem.next)]];
}

/** What a refusal says when the page has its own words for it: a file or a folder that can't be used. */
function inOwnWords({ code, values }) {
  if (code === "folder") {
    return rich("refused.folder", { folder: values.folder, command: el("code", {}, t("refused.folder.command")) });
  }
  const shown = Object.entries(values).map(([name, value]) => [name, typeof value === "number" ? said.marks(String(value)) : value]);
  return t(`refused.${code}`, { right: "2023-01-02", ...Object.fromEntries(shown) });
}

/** What the server refused, at the top of the screen. */
function refused(problem) {
  const card = (...told) => el("section", { class: "card alert", id: "told", tabindex: "-1" }, told);
  if (!said.has(`wizard.refused.${problem.code}`)) {
    return card(parts(problem).map((part) => el("p", {}, part)), problem.details && el("pre", { lang: ENGLISH }, problem.details));
  }
  const { number } = problem.values;
  if (problem.code !== "dates" || !number) {
    return card(el("p", { class: "fact" }, icon("bad", 22), el("span", {}, lead(inOwnWords(problem)))));
  }
  return card(el("h2", {}, icon("bad", 22), t("data.two_things")),            // so that nobody finds the second only after the first
    el("ol", {}, [inOwnWords(problem), t("data.comma.later", { number })].map((one) => el("li", {}, lead(one)))));
}

// ----------------------------------------------------------------- the frame

function sideColumn() {
  const step = (id, i) => {
    const name = t(`step.${id}`);
    if (id === wizard.step) return el("li", { "aria-current": "step" }, el("span", { class: "number" }, String(i + 1)), " ", name);
    const sign = wizard.done[id];
    if (!sign) return el("li", {}, el("span", { class: "number" }, String(i + 1)), " ", name);
    return el("li", { class: `done ${sign}` }, button([el("span", { class: "number" }, icon(sign, 16)), name],
      { "aria-label": t(sign === "warn" ? "step.not_ready" : "step.done", { step: name }), onclick: () => open(id) }));
  };
  return [el("nav", { class: "card steps", "aria-label": t("steps") }, el("ol", {}, STEPS.map(step))), stuck("wide")];
}

/** Write the page again, as it stands: a new screen, another language or an
 * error. What had the focus keeps it, if it is still there, and the caret its place. */
function draw() {
  const { id, selectionStart: from, selectionEnd: to } = document.activeElement ?? {};
  write();
  if (!id || document.activeElement?.id === id) return;
  byId(id)?.focus({ preventScroll: true });
  if (typeof from === "number") byId(id)?.setSelectionRange(from, to);
}

function write() {
  const { known, step, lost, problem } = wizard;
  const paragraphs = (told) => told.map((part) => el("p", {}, part));
  const heading = (text) => el("h1", { id: "heading", tabindex: "-1" }, text);
  byId("top").hidden = byId("columns").hidden = false;
  byId("side").hidden = byId("bar").hidden = Boolean(lost || !known);
  if (lost) {
    const [title, ...told] = lost.code === "closed" ? [t("closed"), t("closed.stopped"), rich("closed.again", { command: command() })]
      : lost.code === "bug" ? [t("lost.broken"), ...parts(lost)] : parts(lost);
    fill(byId("main"), el("section", { class: "card alone" }, heading(title), paragraphs(told),
      lost.details && el("pre", { lang: ENGLISH }, lost.details)));
    return;
  }
  if (!known) {
    fill(byId("main"), el("p", { class: "alone", role: "status" }, t("connecting")));
    return;
  }
  const screen = SCREENS[step];
  fill(byId("side"), sideColumn());
  fill(byId("main"), el("form", { id: "screen", novalidate: true, onsubmit: (event) => { event.preventDefault(); act(screen.next); } },
    el("div", { class: "head" },
      el("p", { class: "of" }, t("step.of", { n: STEPS.indexOf(step) + 1, of: STEPS.length })),
      heading(screen.title ? screen.title() : t(`${step}.title`)), screen.intro()),
    problem && refused(problem), screen.body()),
  step !== STEPS.at(-1) && stuck("narrow"), languages[said.code].review && el("p", { class: "review" }, languages[said.code].review));
  fill(byId("bar"), screen.bar());
}

/** Go to a step. The focus goes to its heading, so that a screen reader starts there. */
function open(step) {
  Object.assign(wizard, { step, problem: null });
  kept.set("step", step);
  SCREENS[step].enter?.();
  draw();
  byId("screen").classList.add("arrives");
  window.scrollTo(0, 0);
  byId("heading").focus();
}

/** Mark a step as done. `undone`: the ones that have to be done again after it. */
function finished(step, sign = "tick", undone = []) {
  wizard.done[step] = sign;
  for (const later of undone) delete wizard.done[later];
  kept.set("done", JSON.stringify(wizard.done));
}

/** Say why the page can't go on, in place of the screen. */
function lose(problem) {
  wizard.lost = problem instanceof Refusal ? problem : new Refusal({ code: "broken", why: String(problem) });
  tell("");
  draw();
  byId("heading").focus();
}

/** Say what went wrong: at the top of the screen, or in its place when the page can't go on. */
function trouble(problem) {
  if (!(problem instanceof Refusal) || ends(problem)) return lose(problem);
  wizard.problem = problem;
  draw();
  byId("told").focus();
}

const jobs = {};         // what the server said last about each slow step
const following = {};

/** Start a slow step, or pick up the run that is going on, and ask how it
 * goes until it ends. Its screen hears every answer, while it is open. */
async function follow(name, again = false) {
  const mine = following[name] = {};
  const dropped = () => following[name] !== mine;          // somebody asked for it anew
  try {
    for (let start = again; ; start = false) {
      let told = await ask("job", { job: name, start });
      if (told.state === "none") told = await ask("job", { job: name, start: true });
      if (dropped()) return;
      jobs[name] = told;
      const screen = SCREENS[wizard.step];
      if (screen.jobs?.includes(name)) screen.hear(told, name);
      if (told.state !== "running") return;
      await new Promise((go) => setTimeout(go, 1000));
      if (dropped()) return;
    }
  } catch (problem) {
    if (!dropped()) trouble(problem);
  }
}

/** Run a slow step again, from its own screen. */
function again(name) {
  jobs[name] = null;
  wizard.problem = null;
  draw();
  byId("heading").focus();
  follow(name, true);
}

let busy = false;

/** Do what a button asks for, one at a time. What the server refuses is said
 * at the top of the screen, and nothing typed is lost. */
async function act(work) {
  if (busy) return;
  busy = true;
  wizard.problem = null;
  try {
    await work();
  } catch (problem) {
    trouble(problem);
  } finally {
    busy = false;
  }
}

/** Run `work` once no mouse button is down: what it adds to the page would
 * move a button away from under the click that is being made. */
let pressed = false;
for (const [type, down] of [["pointerdown", true], ["pointerup", false], ["pointercancel", false]]) {
  document.addEventListener(type, () => { pressed = down; }, true);
}
function afterClick(work) {
  if (!pressed) work();
  else document.addEventListener("pointerup", () => setTimeout(work), { once: true });
}

async function start() {
  try {
    languages = await (await fetch("/texts.json")).json();
    const menu = byId("language");
    menu.append(...Object.entries(languages).map(([code, { name }]) => el("option", { value: code, lang: code }, name)));
    byId("languages").prepend(icon("globe", 18));
    byId("languages").append(icon("down", 18));
    menu.addEventListener("change", () => {
      kept.set("language", menu.value);
      speak(menu.value);
      draw();
    });
    speak(firstLanguage(kept.get("language"), navigator.languages));
    draw();
    wizard.known = await connect();
    speak(firstLanguage(kept.get("language"), wizard.known.language, navigator.languages));
    wizard.done = JSON.parse(kept.get("done")) ?? {};
    let step = kept.get("step") ?? STEPS[0];
    if (kept.get("step") === null && wizard.known.setup && !wizard.known.file) {        // back after a fit: to the dashboards
      for (const before of ["about", "system", "data"]) finished(before);
      step = "dashboard";
    }
    open(step);
  } catch (problem) {
    lose(problem);
  }
}

/** What has the focus never hides under a bar. The lower one grows with the folder's path, to four lines or more on a phone. */
function clearOfTheBars() {
  const bars = [byId("top"), byId("bar")];
  const watch = new ResizeObserver(() => {
    const [top, bottom] = bars.map((bar) => bar.offsetHeight + 24);
    document.documentElement.style.scrollPadding = `${top}px 0 ${bottom}px`;
  });
  bars.forEach((bar) => watch.observe(bar));
}

document.addEventListener("DOMContentLoaded", clearOfTheBars);
document.addEventListener("DOMContentLoaded", start);
