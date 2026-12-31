// The setup wizard's page without a browser: opens an address of the running
// wizard, runs the page's own scripts against a small stand-in for the DOM,
// and says after each step what a reader sees.
//
//   node wizard_page.js ADDRESS '{"languages": ["fr-CA"], "blocks": ["clipboard"]}'
//
// Steps come on stdin and answers go to stdout, a line of JSON each. The
// first answer is the page as it opens; DO, below, has the steps. Time only
// passes when a step says so, so nothing changes between two steps. Anything
// that a browser wouldn't do or show, such as focusing a paragraph, naming
// two elements alike or describing a field by one that isn't there, is an
// error here.
"use strict";
const fs = require("fs");
const path = require("path");
const readline = require("readline");
const vm = require("vm");

const [address, settings = "{}"] = process.argv.slice(2);
const { languages = ["en-US"], blocks = [] } = JSON.parse(settings);
const { origin } = new URL(address);
const VOID = new Set(["meta", "link", "img", "input"]);
const INLINE = new Set(["span", "small", "b", "code", "a", "svg", "path", "img"]);
const FOCUSED = new Set(["input", "button", "select", "textarea", "a", "summary"]);
const FIELDS = new Set(["input", "select", "textarea"]);
const ENTITIES = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#x27;": "'" };       // as Python writes them
let tab;                 // the page open now

class Text {
  constructor(data) { this.data = String(data); this.parent = null; }
  remove() { this.parent?.children.splice(this.parent.children.indexOf(this), 1); this.parent = null; }
}

class Element {
  constructor(tag) {
    Object.assign(this, {
      tag: tag.toLowerCase(), attributes: {}, children: [], parent: null, listeners: {}, caret: 0, given: null, style: {},
    });
    for (const name of ["id", "lang", "dir"]) {
      Object.defineProperty(this, name, { get: () => this.attributes[name] ?? "", set: (v) => this.setAttribute(name, v) });
    }
    const toggle = (name, on) => {
      const now = new Set((this.attributes.class ?? "").split(" ").filter(Boolean));
      now[on ? "add" : "delete"](name);
      this.setAttribute("class", [...now].join(" "));
    };
    this.classList = { toggle, add: (name) => toggle(name, true) };
  }
  setAttribute(name, value) {
    this.attributes[name] = String(value);
    if (name === "value") this.value = String(value);
    if (name === "checked" || name === "selected") this[name] = true;
  }
  get offsetHeight() { return { top: 70, bar: 130 }[this.id]; }           // made up, since nothing is laid out here
  get dataset() { return { state: this.attributes["data-state"] }; }
  get hidden() { return "hidden" in this.attributes; }
  set hidden(yes) { if (yes) this.attributes.hidden = ""; else delete this.attributes.hidden; }
  get open() { return "open" in this.attributes; }
  get value() {
    if (this.tag === "textarea") return this.given ?? this.textContent;
    if (this.tag !== "select") return this.given ?? "";
    const options = [...this.all()].filter((e) => e.tag === "option");
    return (options.findLast((o) => o.selected) ?? options[0])?.attributes.value ?? "";
  }
  set value(v) {
    if (this.tag === "select") for (const o of this.all()) o.selected = o.attributes.value === v;
    else this.given = String(v);
  }
  get textContent() { return this.children.map((c) => c.data ?? c.textContent).join(""); }
  set textContent(text) {
    this.replaceChildren(text);
    if (this.id === "news" && text) tab.news.push(text);
  }
  get written() { return this.tag === "textarea" || this.attributes.type === "text"; }
  get selectionStart() { return this.written ? this.caret : null; }
  setSelectionRange(start) {
    if (!this.written) throw new Error(`#${this.id} has no caret`);
    this.caret = start;
  }
  insert(at, nodes) {
    for (const given of nodes) {
      const node = given instanceof Element || given instanceof Text ? given : new Text(given);
      node.remove();
      node.parent = this;
      this.children.splice(at++, 0, node);
    }
  }
  append(...nodes) { this.insert(this.children.length, nodes); }
  prepend(...nodes) { this.insert(0, nodes); }
  replaceChildren(...nodes) { [...this.children].forEach((c) => c.remove()); this.append(...nodes); }
  replaceWith(node) { const { parent } = this, at = parent.children.indexOf(this); this.remove(); parent.insert(at, [node]); }
  remove() {
    if (this.connected() && this.contains(tab.active)) tab.active = tab.body;
    Text.prototype.remove.call(this);
  }
  contains(node) { for (; node; node = node.parent) if (node === this) return true; return false; }
  connected() { return Boolean(tab?.root.contains(this)); }
  /** Whether a reader finds it: nothing around it is hidden or closed. */
  seen() {
    for (let e = this; e; e = e.parent) if (e.hidden || shut(e)) return false;
    return this.connected();
  }
  /** Whether it can be used: while a box is open, only what is in it can. */
  usable() { return this.seen() && (!tab.box || tab.box.contains(this)); }
  addEventListener(type, work) { (this.listeners[type] ??= []).push(work); }
  /** Tell whoever listens. The answer: whether the browser still does what it usually does. */
  tell(type) {
    let usual = true;
    for (const work of this.listeners[type] ?? []) work({ target: this, preventDefault() { usual = false; } });
    return usual;
  }
  focus() {
    if (!this.usable()) throw new Error(`the focus went to #${this.id}, which nobody can reach`);
    if (!FOCUSED.has(this.tag) && !("tabindex" in this.attributes)) throw new Error(`a <${this.tag}> can't take the focus`);
    const left = tab.active;
    if (left === this) return;
    tab.active = this;
    left.tell("blur");
  }
  click() {                        // opens the browser's own window for choosing a file: the step "file" answers it
    if (this.attributes.type !== "file") throw new Error("the page clicks only to choose a file");
    tab.chooser = this;
  }
  showModal() {
    if (!this.connected() || tab.box) throw new Error("this box can't be shown");
    [this.attributes.open, tab.box, this.from] = ["", this, tab.active];
    (this.find((e) => "autofocus" in e.attributes) ?? this.find((e) => FOCUSED.has(e.tag))).focus();
  }
  close() {
    delete this.attributes.open;
    [tab.box, tab.active] = [null, tab.body];
    if (this.from.connected()) this.from.focus();
    setTimeout(() => this.tell("close"));
  }
  * all() { yield this; for (const c of this.children) if (c instanceof Element) yield* c.all(); }
  find(test) { return [...this.all()].find(test); }
  querySelector(tag) { return this.find((e) => e !== this && e.tag === tag) ?? null; }
}

/** What a closed box holds, and a closed list under its title. */
const shut = (e) => (e.tag === "dialog" && !e.open) || (e.parent?.tag === "details" && !e.parent.open && e.tag !== "summary");

/** The page's own HTML, as a tree. */
function tree(html) {
  const root = new Element("#root"), open = [root];
  for (const [, comment, close, tag, attributes, text] of html.matchAll(/(<!--[^]*?-->|<!doctype[^>]*>)|<(\/?)(\w+)([^>]*)>|([^<]+)/gi)) {
    if (comment) continue;
    if (text) { open.at(-1).append(text.replace(/&[#\w]+;/g, (one) => ENTITIES[one] ?? one)); continue; }
    if (close) { open.pop(); continue; }
    const e = new Element(tag);
    for (const [, name, value] of attributes.matchAll(/([\w-]+)(?:="([^"]*)")?/g)) e.setAttribute(name, value ?? "");
    open.at(-1).append(e);
    if (!VOID.has(e.tag)) open.push(e);
  }
  return root;
}

/** The words a reader sees, a line for each block. What only a screen reader is told is `news`. */
function words(e) {
  const lines = [""];
  (function walk(node) {
    if (node instanceof Text) {
      lines[lines.length - 1] += node.parent.tag === "pre" ? node.data : node.data.replace(/[ \n]+/g, " ");
      return;
    }
    if (node.hidden || shut(node) || node.id === "news" || ["head", "script", "noscript", "select", "textarea"].includes(node.tag)) return;
    if (!INLINE.has(node.tag)) lines.push("");
    node.children.forEach(walk);
    if (!INLINE.has(node.tag)) lines.push("");
  })(e);
  return lines.map((line) => line.trim()).filter(Boolean);
}

const storage = new Map();
const sessionStorage = {
  getItem: (k) => storage.get(k) ?? null, setItem: (k, v) => storage.set(k, String(v)), removeItem: (k) => storage.delete(k),
};
let waiting = 0;                   // what the page has started and is still to hear of
const asked = [], sent = [];      // the addresses, and the size of each file

// The clock: what is due at once runs at once, the rest when a step lets time pass.
const clock = { now: 0, due: [] };
function timer(work, ms = 0) {
  if (!ms) {
    waiting++;
    return setTimeout(() => { waiting--; work(); });
  }
  const one = { at: clock.now + ms, work };
  clock.due.push(one);
  return one;
}
async function pass(ms) {
  clock.now += ms;
  for (let one; (one = clock.due.sort((a, b) => a.at - b.at)[0]) && one.at <= clock.now;) {
    clock.due.shift();
    one.work();
    await rest();
  }
}

async function open(url) {
  const { hash, pathname, search } = new URL(url);
  const root = tree(await (await fetch(origin + pathname + search)).text());
  const page = tab = {
    root, body: root.find((e) => e.tag === "body") ?? root, listeners: {}, box: null, chooser: null, next: null,
    news: [], opened: [], copied: [], selected: "",
  };
  page.active = page.body;
  clock.due = [];
  const location = {
    hash, pathname, search, get href() { return origin + this.pathname + this.search + this.hash; }, replace(to) { page.next = to; },
  };
  const document = {
    documentElement: root.find((e) => e.tag === "html") ?? root, body: page.body,
    title: root.find((e) => e.tag === "title")?.textContent ?? "",
    hidden: false, get activeElement() { return page.active; },
    createElement: (tag) => new Element(tag), createElementNS: (_, tag) => new Element(tag),
    getElementById: (id) => root.find((e) => e.id === id) ?? null,
    querySelector: (tag) => root.querySelector(tag),
    querySelectorAll: (which) => {
      const [, name, value] = /^\[(\w+)=(\w+)\]$/.exec(which);
      return [...root.all()].filter((e) => e.attributes[name] === value);
    },
    addEventListener: (type, work, how) => (page.listeners[type] ??= []).push([work, how?.once]),
  };
  page.tell = (type, about) => {
    const now = page.listeners[type] ?? [];
    page.listeners[type] = now.filter(([, once]) => !once);
    now.forEach(([work]) => work({ preventDefault() {}, ...about }));
  };
  const window = {
    scrollTo() {},
    open(to, where, how) {
      if (where !== "_blank" || how !== "noreferrer") throw new Error("this page could reach the setup");
      page.opened.push(String(to));
    },
    getSelection: () => ({ selectAllChildren(node) { page.selected = node.textContent; } }),
    get sessionStorage() {
      if (blocks.includes("storage")) throw new Error("this browser keeps nothing");
      return sessionStorage;
    },
  };
  const clipboard = {
    async writeText(text) {
      if (blocks.includes("clipboard")) throw new Error("this browser lets no page copy");
      page.copied.push(text);
    },
  };
  const context = vm.createContext({
    window, document, location, URL, URLSearchParams, structuredClone, console, setTimeout: timer,
    clearTimeout: (one) => { clock.due = clock.due.filter((other) => other !== one); },
    navigator: { languages, clipboard },
    ResizeObserver: class { constructor(work) { this.observe = work; } },
    history: { replaceState: (_, __, to) => Object.assign(location, { hash: "", pathname: to }) },
    fetch: async (to, options = {}) => {
      asked.push(to.replace(origin, ""));
      waiting++;
      try {
        // A browser adds the page's address to every POST.
        const own = options.method === "POST" ? { Origin: origin } : {};
        if (to.endsWith("/upload")) sent.push(options.body.size ?? options.body.length);
        const got = await fetch(new URL(to, origin), { ...options, headers: { ...options.headers, ...own } });
        return new Response(await got.arrayBuffer(), got);
      } finally {
        waiting--;
      }
    },
  });
  Object.assign(page, { document, location });
  for (const script of [...root.all()].filter((e) => e.tag === "script")) {
    vm.runInContext(await (await fetch(origin + script.attributes.src)).text(), context, { filename: script.attributes.src });
    if (window.MMMText) context.MMMText = window.MMMText;        // what a script hangs on window is a global
  }
  page.tell("DOMContentLoaded");
}

/** Until the page has nothing left to do before some time passes. */
async function rest() {
  for (let quiet = false; !quiet;) {
    quiet = !waiting;
    await new Promise((r) => setTimeout(r, 1));
    for (let i = 0; i < 5; i++) await new Promise(setImmediate);         // what follows a promise
    quiet &&= !waiting;
    if (tab.next) {
      await open(tab.next);
      quiet = false;
    }
  }
}

const byWords = (text) => {
  const e = tab.body.find((b) => ["button", "a", "summary"].includes(b.tag) && b.usable() && b.textContent.trim() === text);
  if (!e) throw new Error(`no button or link says ${JSON.stringify(text)}`);
  return e;
};
const byId = (id) => tab.document.getElementById(id);

/** A file as the page gets it. One that isn't there stands for one that another program holds. */
function asFile(name) {
  if (fs.existsSync(name)) return new File([fs.readFileSync(name)], path.basename(name));
  return {
    name: path.basename(name), size: 10,
    slice: () => ({ arrayBuffer: () => Promise.reject(new Error("another program has it open")) }),
  };
}

const DO = {
  type(id, text) {
    byId(id).focus();
    Object.assign(byId(id), { value: text, caret: text.length });
    byId(id).tell("input");
  },
  tick(value) {
    const box = tab.body.find((e) => e.tag === "input" && e.value === value && e.usable());
    if (box.attributes.type === "radio") for (const e of tab.body.all()) if (e.attributes.name === box.attributes.name) e.checked = false;
    box.focus();
    box.checked = box.attributes.type === "radio" || !box.checked;
    box.tell("change");
  },
  choose(id, value) {
    if (![...byId(id).all()].some((o) => o.attributes.value === value)) throw new Error(`#${id} doesn't offer ${JSON.stringify(value)}`);
    byId(id).focus();
    byId(id).value = value;
    byId(id).tell("change");
  },
  press(text) {                    // in a browser's order: the button goes down, the field is left, the button comes up
    const e = byWords(text), page = JSON.stringify(words(tab.body));
    tab.tell("pointerdown");
    e.focus();
    if (JSON.stringify(words(tab.body)) !== page) throw new Error("the page moved while a button was being pressed");
    tab.tell("pointerup");
    if (e.attributes.type === "submit") byId(e.attributes.form).tell("submit");
    else if (e.tag === "summary") {
      if (e.parent.open) delete e.parent.attributes.open;
      else e.parent.attributes.open = "";
      e.parent.tell("toggle");
    } else if (e.tell("click") && e.tag === "a") {
      if (e.attributes.target !== "_blank" || e.attributes.rel !== "noreferrer") throw new Error("this link leaves the setup");
      tab.opened.push(e.attributes.href);
    }
  },
  leave() { const left = tab.active; tab.active = tab.body; left.tell("blur"); },          // the field loses the focus
  enter() {
    let form = tab.active;
    while (form.tag !== "form") form = form.parent;
    form.tell("submit");
  },
  file(...names) {                 // what the browser's own window gives back
    if (!tab.chooser) throw new Error("the page hasn't asked for a file");
    const { chooser } = tab;
    tab.chooser = null;
    chooser.files = names.map(asFile);
    chooser.tell("change");
  },
  drop(...names) {
    const dataTransfer = { types: ["Files"], files: names.map(asFile) };
    for (const type of ["dragover", "drop"]) tab.tell(type, { dataTransfer });
  },
  escape() { tab.box.close(); },
  back() {                         // from another window, such as the terminal
    for (const hidden of [true, false]) {
      tab.document.hidden = hidden;
      tab.tell("visibilitychange");
    }
  },
  async wait(text) {               // for a slow step: until these words are on the page
    for (const until = Date.now() + 45_000; !words(tab.body).some((line) => line.includes(text));) {
      if (Date.now() > until) throw new Error(`${JSON.stringify(text)} never came: ${words(tab.body).join(" | ")}`);
      await pass(1000);
      await rest();
    }
  },
  later: () => pass(10_000),
  remember(name, value) { storage.set(`rapid-mmm-wizard-${name}`, value); },                // what the tab keeps
  reload: () => open(tab.location.href),
  async finish() {                 // somebody else stops the wizard
    const headers = { "Content-Type": "application/json", "X-Wizard-Token": storage.get("rapid-mmm-wizard-token"), Origin: origin };
    await fetch(`${origin}/api/finish`, { method: "POST", headers, body: "{}" });
    for (let up = true; up;) up = await fetch(origin).then(() => true, () => false);
  },
};

function seen() {
  const every = [...tab.body.all()], ids = every.map((e) => e.id).filter(Boolean);
  const all = every.filter((e) => e.seen()), fields = all.filter((e) => FIELDS.has(e.tag));
  const refersTo = (e, name) => (e.attributes[name] ?? "").split(" ").filter(Boolean);
  const twice = ids.find((id, i) => ids.indexOf(id) !== i);
  const lost = all.flatMap((e) => ["for", "aria-labelledby", "aria-describedby"].flatMap((name) => refersTo(e, name)))
    .find((id) => !ids.includes(id));
  if (twice || lost) throw new Error(twice ? `two elements are called ${twice}` : `nothing is called ${lost}`);
  const label = (e) => refersTo(e, "aria-labelledby").map((id) => byId(id).textContent).join(" ")
    || (all.find((l) => l.attributes.for === e.id) ?? (e.parent.tag === "label" ? e.parent : null))?.textContent || "";
  const values = (which) => Object.fromEntries(fields.filter(which).map((e) => [e.id, e.value]));
  return {
    title: tab.document.title, lang: tab.document.documentElement.lang, address: tab.location.pathname + tab.location.hash,
    heading: byId("heading")?.textContent ?? "", focus: tab.active === tab.body ? "" : tab.active.id || tab.active.textContent,
    words: words(tab.body), box: tab.box && words(tab.box), news: tab.news.splice(0),
    step: all.find((e) => e.attributes["aria-current"])?.textContent.replace(/^\d /, "") ?? "",
    done: Object.fromEntries(all.flatMap((e) => {
      const [, sign] = /^done (\w+)/.exec(e.attributes.class) ?? [];
      return sign ? [[e.textContent, sign]] : [];
    })),
    tones: all.flatMap((e) => /^card (?:verdict|group) (\w+)/.exec(e.attributes.class)?.[1] ?? []),
    buttons: all.filter((e) => e.tag === "button" && e.usable()).map((e) => e.textContent.trim()),
    links: Object.fromEntries(all.filter((e) => e.tag === "a").map((e) => [e.textContent, e.attributes.href])),
    fields: values((e) => e.written), chosen: values((e) => e.tag === "select"),
    ticked: fields.filter((e) => e.checked).map((e) => e.value),
    wrong: fields.filter((e) => e.attributes["aria-invalid"] === "true").map((e) => e.id),
    about: Object.fromEntries(fields.map((e) => [e.id, refersTo(e, "aria-describedby")])),
    labels: Object.fromEntries(fields.map((e) => [e.id, label(e)])),
    offers: Object.fromEntries(fields.filter((e) => e.tag === "select")
      .map((e) => [e.id, [...e.all()].slice(1).map((o) => o.textContent)])),
    spoken: all.flatMap((e) => e.attributes["aria-label"] ?? []),
    free: tab.document.documentElement.style.scrollPadding, copied: tab.copied.splice(0), selected: tab.selected, opened: tab.opened.splice(0),
    ids, kept: Object.fromEntries(storage), asked: asked.splice(0), sent: sent.splice(0),
  };
}

process.on("unhandledRejection", (e) => { console.error(e); process.exit(1); });
(async () => {
  const answer = async () => { await rest(); process.stdout.write(`${JSON.stringify(seen())}\n`); };
  await open(address);
  await answer();
  for await (const line of readline.createInterface({ input: process.stdin })) {
    const [what, ...how] = JSON.parse(line);
    await DO[what](...how);
    await answer();
  }
})();
