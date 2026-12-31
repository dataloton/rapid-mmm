// Screen 3: the data file, what each of its columns holds, and the two facts
// that no file says: whether the outcome is money, and the currency.
// wizard/data.py reads the file, `init` writes the setup. The checks here are
// `init`'s own, said at the field they are about.
"use strict";

SCREENS.data = (() => {
  const MB = 1024 * 1024;
  const ROLES = ["date", "outcome", "geo", "population", "channel", "control", "none"];
  const ONCE = ["date", "outcome", "geo", "population"];          // the roles that only one column can have
  const RESERVED = "population";                                  // Meridian's own name in data by region
  const MEANT = { date: "date", result: "outcome", region: "geo", population: "population" };      // these hints end with the role
  const CODE = /^[a-z]{3}$/i;
  const EXAMPLE = "SEK";

  let file = null;         // what the server read; {file: null} when nothing has been chosen
  let columns = [];        // its columns, each with the answer about it: its role and its channel's name
  let copying = null;      // the name of the file that is on its way
  let several = false;     // more than one file was dropped
  let notDecimal = false;  // the commas in the numbers aren't decimal commas
  let asked = false;       // "Save" was pressed: everything that is missing shows
  let opened = false;      // the list of what each role means
  const left = new Set();  // the fields answered or left so far: what is wrong with them shows
  let turn = 0;

  // The answers outlive a reload and a corrected file: a column with the same name keeps its role.
  const answers = JSON.parse(kept.get("answers")) ?? { columns: {}, kind: null, currency: "", code: "" };
  const keep = () => kept.set("answers", JSON.stringify(answers));

  const holding = (role) => columns.filter((column) => column.role === role);

  // ----------------------------------------------------------------- the file

  function receive(told) {
    file = told;
    columns = (told.columns ?? []).map((column, i) => ({
      ...column, suggested: column.role, role: column.role ?? "", at: `role-${i}`, called: `channel-${i}`,
      ...answers.columns[column.name] }));
  }

  /** The file the server has, if it has one. It is read anew when it has changed. */
  async function load() {
    const mine = ++turn;
    const before = JSON.stringify(file);
    try {
      const told = await ask("data");
      if (mine !== turn || JSON.stringify(told) === before) return;
      receive(told);
      if (wizard.step === "data") draw();
    } catch (problem) {
      if (mine !== turn) return;
      receive({ file: null });
      if (wizard.step === "data") trouble(problem);
    }
  }

  /** Have it copied. What the server would refuse for its size or its name isn't sent. */
  async function copy(chosen) {
    const { largest } = wizard.known;
    if (chosen.size > largest) {
      throw new Refusal({ code: "big", values: { file: chosen.name, size: Math.ceil(chosen.size / MB * 10) / 10, limit: largest / MB } });
    }
    const mayBeRead = /\.csv$/i.test(chosen.name);
    if (mayBeRead) {
      try {
        await chosen.slice(0, 1).arrayBuffer();
      } catch {
        throw new Refusal({ code: "locked", values: { file: chosen.name } });
      }
    }
    return send("upload", mayBeRead ? chosen : "",
      { "Content-Type": "application/octet-stream", "X-File-Name": encodeURIComponent(chosen.name) });
  }

  const take = (files) => act(async () => {
    several = files.length > 1;
    if (several) {
      draw();
      tell(t("data.several"));
      return;
    }
    turn += 1;
    copying = files[0].name;
    notDecimal = asked = false;
    left.clear();
    receive({ file: null });
    draw();
    tell(t("data.copying", { file: copying }));
    try {
      receive(await copy(files[0]));
    } finally {
      copying = null;
    }
    draw();
    byId("file")?.focus();
  });

  // The browser's own window for choosing a file. A workbook can be chosen too: the page then says how to save it as CSV.
  const chooser = el("input", { type: "file", accept: ".csv,.xlsx,.xls",
    onchange: () => {
      if (chooser.files.length) take([...chooser.files]);
      chooser.value = "";                                         // so that the same file can be chosen again
    } });
  const choose = () => chooser.click();

  // Dropped anywhere on this screen. On the others a file does nothing: the browser would open it in place of the page.
  const brings = (event) => [...(event.dataTransfer?.types ?? [])].includes("Files");
  const over = (is) => byId("drop")?.classList.toggle("over", is);
  document.addEventListener("dragover", (event) => {
    if (!brings(event)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = wizard.step === "data" ? "copy" : "none";
    over(true);
  });
  document.addEventListener("dragleave", (event) => { if (!event.relatedTarget) over(false); });
  document.addEventListener("drop", (event) => {
    if (!brings(event)) return;
    event.preventDefault();
    over(false);
    if (wizard.step === "data" && wizard.known && !wizard.lost) take([...event.dataTransfer.files]);
  });

  const oneFile = () => several && el("p", { class: "wrong" }, icon("bad", 18), el("span", {}, t("data.several")));

  const dropArea = () => el("section", { class: "drop", id: "drop" },
    el("span", { class: "sign" }, icon("up", 26)), el("p", { class: "strong" }, t("data.drop")),
    button(t("data.choose"), { class: "main", id: "choose", onclick: choose }), oneFile(),
    el("p", {}, t("data.what_file")), el("p", {}, outside(wizard.known.links.requirements, t("data.needs"))));

  /** The file's name, where it is, and what was changed in the copy that the engines read. */
  function fileCard() {
    const { changes, comma } = file;
    const made = comma ? [] : ["encoding", "separator", "names", "commas"].filter((change) => changes[change]);
    const says = (change) => t(`data.change.${change === "separator" ? changes.separator : change}`, changes);
    return el("section", { class: "card" },
      el("div", { class: "file" }, el("span", { class: "sign" }, icon("file", 24)),
        el("p", { class: "strong", id: "file", tabindex: "-1" }, t("data.file", { file: file.file, n: columns.length })),
        button(t("data.another"), { class: "small", id: "another", onclick: choose })),
      oneFile(),
      file.copied ? el("p", {}, t("data.copied", { folder: file.folder }))
        : made.length === 0 && el("p", {}, t("data.read_there", { folder: file.folder })),
      made.length > 0 && el("div", {}, el("p", {}, t("data.converted")),
        el("ul", { class: "changes" }, made.map((change) => el("li", {}, icon("tick", 18), says(change))))));
  }

  /** The one thing a file can leave open: what a comma in a number means. */
  function commaCard() {
    const yes = async () => {
      receive(await ask("data", { commas: true }));
      draw();
      byId("file").focus();
    };
    const no = () => {
      notDecimal = true;
      draw();
      tell(t("data.comma.then"));
    };
    return el("section", { class: "card", "aria-labelledby": "comma" },
      el("h2", { id: "comma" }, t("data.comma", { number: file.comma })), el("p", {}, t("data.comma.what")),
      el("div", { class: "row" },
        button(t("data.comma.yes", { number: file.comma.replace(",", ".") }), { class: "main", id: "yes", onclick: () => act(yes) }),
        button(t("data.comma.no"), { id: "no", onclick: no })),
      notDecimal && note("", el("p", {}, t("data.comma.then"))));
  }

  // ------------------------------------------------------------- what is wrong

  /** A channel's name to suggest instead: promo_media, or promo_media_2 where that is taken too (data_file.free_name). */
  function freeName(name) {
    const taken = new Set(columns.flatMap((column) => [column.name, column.channel]));
    let free = `${name}_media`;
    for (let n = 2; taken.has(free); n += 1) free = `${name}_media_${n}`;
    return free;
  }

  const kind = () => {
    const [outcome] = holding("outcome");
    return (answers.kind?.column === outcome?.name && answers.kind?.is) || outcome?.kind || null;
  };

  /** What is still wrong, in the page's order: the field and the words. What
   * is about the table as a whole has no field of its own. */
  function faults() {
    const wrong = [], channels = holding("channel"), controls = holding("control").map(({ name }) => name);
    for (const role of ["date", "outcome", "channel"]) {
      if (!holding(role).length) wrong.push({ at: columns[0].at, text: t(`data.wrong.${role}`), whole: true });
    }
    const named = new Map();
    for (const column of columns) {
      const { name, role, at, called } = column;
      const [first] = holding(role);
      if (!role) wrong.push({ at, text: t("data.wrong.role", { column: name }) });
      else if (ONCE.includes(role) && first !== column) wrong.push({ at, text: t("data.wrong.two", { role, one: first.name, two: name }) });
      else if (name === RESERVED && role !== "population" && holding("geo").length && !holding("population").length) {
        wrong.push({ at, text: t("data.wrong.population", { name }) });
      }
      if (role !== "channel") continue;
      const channel = column.channel.trim();
      if (!channel) wrong.push({ at: called, text: t("data.wrong.name") });
      else if (named.has(channel)) {
        wrong.push({ at: called, text: t("data.wrong.same", { one: named.get(channel), two: name, name: channel }) });
      } else if (controls.includes(channel)) {
        wrong.push({ at: called, text: t("data.wrong.taken", { name: channel, new: freeName(channel) }) });
      }
      if (!named.has(channel)) named.set(channel, name);
    }
    if (!kind()) wrong.push({ at: "kind-money", text: t("data.wrong.kind") });
    if (!answers.currency) wrong.push({ at: "currency", text: t("data.wrong.currency") });
    else if (answers.currency === "other" && !CODE.test(answers.code.trim())) {
      wrong.push({ at: "code", text: t("data.wrong.code", { example: EXAMPLE }) });
    }
    return wrong;
  }

  /** What shows at each field now: everything once "Save" was pressed, before that only where someone has been. */
  function shown() {
    const all = faults();
    asked &&= all.length > 0;
    return Object.fromEntries(all.filter(({ at, whole }) => !whole && (asked || left.has(at))).reverse().map(({ at, text }) => [at, text]));
  }

  /** The attributes and listeners of a text field: what is typed is kept at
   * once. A fault shows once the field is left, and goes as soon as it is right. */
  function typed(id, set) {
    const drawn = () => Boolean(byId(`${id}-wrong`));
    const isWrong = () => Boolean(shown()[id]);
    return {
      oninput: ({ target }) => {
        set(target.value);
        keep();
        if (drawn() && !isWrong()) draw();
      },
      onblur: () => afterClick(() => setTimeout(() => {          // first the next field gets the focus
        left.add(id);
        if (wizard.step === "data" && byId(id) && drawn() !== isWrong()) draw();
      })),
    };
  }

  // --------------------------------------------------------------- the columns

  /** What the page can say about a column under its role. */
  function hint({ name, role, suggested, from_name, hint: about }) {
    if (about === "competitor" && role === "channel") {
      return el("p", { class: "caution" }, icon("warn", 18), el("span", {}, t("data.hint.theirs", { column: name })));
    }
    if (role && role === suggested && about !== "competitor" && name) return from_name && t("data.suggested");
    if (role && role === MEANT[about]) return null;
    if (about === "unknown" && suggested) return null;             // the name did say something: the role that was suggested
    return t(`data.hint.${about}`);
  }

  function table(wrong) {
    const change = (column, now) => {
      Object.assign(column, now);
      answers.columns[column.name] = { role: column.role, channel: column.channel };
    };
    const roles = [["", t("data.role.choose")], ...ROLES.map((role) => [role, t(`data.role.${role}`)])];
    const described = (id, more) => [wrong[id] && `${id}-wrong`, more].filter(Boolean).join(" ") || null;
    const row = (column, i) => {
      const { name, examples, role, channel, at, called } = column;
      const told = hint(column);
      return el("tr", { role: "row" },
        el("th", { scope: "row", role: "rowheader", id: `column-${i}` }, name),
        el("td", { role: "cell", class: "examples" }, examples.map((value) => [el("span", {}, value), " "])),
        el("td", { role: "cell" },
          menu(at, name ? roles : roles.slice(-1), role, {        // init can't name a column that has no name
            "aria-labelledby": `column-${i} column-role`, "aria-invalid": wrong[at] ? "true" : null,
            "aria-describedby": described(at, told && `${at}-help`),
            onchange: ({ target }) => {
              change(column, { role: target.value });
              keep();
              left.add(at);
              draw();
            } }),
          wrongAt(at, wrong[at]), told && el("div", { class: "help", id: `${at}-help` }, told)),
        role !== "channel" ? el("td", { role: "cell", class: "empty" }) : el("td", { role: "cell" },
          el("span", { class: "narrow-label", "aria-hidden": "true" }, t("data.col.channel")),
          el("input", { type: "text", id: called, value: channel, maxlength: 100, autocomplete: "off", spellcheck: "false",
            "aria-labelledby": `column-${i} column-channel`, "aria-invalid": wrong[called] ? "true" : null,
            "aria-describedby": described(called),
            ...typed(called, (value) => change(column, { channel: value })) }),
          wrongAt(called, wrong[called])));
    };
    return el("section", { class: "card", "aria-labelledby": "columns-title" },
      el("h2", { id: "columns-title" }, t("data.columns")), el("p", {}, t("data.columns.what")),
      el("details", { open: opened, ontoggle: ({ target }) => { opened = target.open; } },
        el("summary", { id: "means" }, icon("closed", 16), t("data.means")),
        el("dl", { class: "means" }, ROLES.map((role) => [el("dt", {}, t(`data.role.${role}`)), el("dd", {}, t(`data.means.${role}`))]))),
      el("table", { class: "cols", role: "table", "aria-labelledby": "columns-title" },
        el("thead", { role: "rowgroup" }, el("tr", { role: "row" }, ["column", "examples", "role", "channel"].map((col) => el("th",
          { scope: "col", role: "columnheader", id: `column-${col}` }, t(`data.col.${col}`))))),
        el("tbody", { role: "rowgroup" }, columns.map(row))),
      holding("geo").length > 0 && !holding("population").length && !columns.some(({ name }) => name === RESERVED)
        && note("", el("p", {}, t("data.no_population"))));
  }

  // ------------------------------------------------------------- the questions

  function questions(wrong) {
    const [outcome] = holding("outcome");
    const answered = ({ target }) => {
      answers.kind = { column: outcome?.name, is: target.value };
      keep();
      left.add("kind-money");
      draw();
    };
    const names = new Intl.DisplayNames([said.code], { type: "currency" });
    const currencies = wizard.known.currencies.map((code) => [code, `${names.of(code)} (${code})`])
      .sort(([, one], [, two]) => one.localeCompare(two, said.code));
    const language = new Intl.DisplayNames([said.code], { type: "language" }).of(said.code);
    return el("section", { class: "card" },
      el("fieldset", { "aria-describedby": wrong["kind-money"] ? "kind-money-wrong" : null },
        el("legend", {}, el("h2", {}, t("data.kind"))),
        el("div", { class: "choices" },
          ["money", "count"].map((one) => choice("radio", "kind", one, t(`data.kind.${one}`), kind() === one, answered))),
        wrongAt("kind-money", wrong["kind-money"]),
        outcome && !outcome.kind && el("p", { class: "help" }, t("data.kind.unsaid", { column: outcome.name })),
        kind() === "count" && note("", el("p", {}, t("data.kind.no_report")))),
      el("div", { class: "field some" }, el("label", { for: "currency" }, t("data.currency")),
        el("p", { class: "help", id: "currency-help" }, t("data.currency.what")),
        menu("currency", [["", t("data.currency.choose")], ...currencies, ["other", t("data.currency.other")]], answers.currency, {
          "aria-invalid": wrong.currency ? "true" : null,
          "aria-describedby": wrong.currency ? "currency-wrong currency-help" : "currency-help",
          onchange: ({ target }) => {
            answers.currency = target.value;
            keep();
            left.add("currency");
            draw();
          } }),
        wrongAt("currency", wrong.currency)),
      answers.currency === "other" && el("div", { class: "field some" },
        el("label", { for: "code" }, t("data.currency.code", { example: EXAMPLE })),
        el("input", { type: "text", id: "code", value: answers.code, maxlength: 10, autocomplete: "off", autocapitalize: "characters",
          spellcheck: "false", "aria-invalid": wrong.code ? "true" : null, "aria-describedby": wrong.code ? "code-wrong" : null,
          ...typed("code", (value) => { answers.code = value; }) }),
        wrongAt("code", wrong.code)),
      el("p", { class: "help" }, t("data.language", { language })));
  }

  // ----------------------------------------------------------------- the save

  const ready = () => file?.file && !file.comma && !copying;

  async function save(replace) {
    const one = (role) => holding(role)[0]?.name ?? null;
    const setup = {
      roles: { date: one("date"), outcome: one("outcome"), geo: one("geo"), population: one("population"),
        channels: Object.fromEntries(holding("channel").map(({ name, channel }) => [name, channel.trim()])),
        controls: holding("control").map(({ name }) => name) },
      kind: kind(), currency: answers.currency === "other" ? answers.code.trim() : answers.currency, language: said.code, replace };
    try {
      await ask("configs", setup);
    } catch (problem) {
      if (problem.code !== "exists") throw problem;
      box([el("p", { class: "strong", id: "box-title" }, t("data.exists")), el("p", {}, t("data.exists.files")),
        el("ul", { class: "files" }, problem.values.files.map((name) => el("li", {}, name)))],
      [button(t("data.go_back"), { autofocus: true, onclick: closeBox }),
        button(t("data.replace"), { class: "danger", onclick: () => { closeBox(); act(() => save(true)); } })]);
      return;
    }
    jobs.check = null;
    finished("data", "tick", ["check"]);                        // the check was of the setup before
    open("check");
  }

  return {
    choose,
    enter() {
      several = false;
      load();
    },
    intro: () => [],
    body() {
      const waiting = (...told) => el("section", { class: "card going" }, el("span", { class: "spinner" }), told);
      if (copying) return waiting(el("p", { class: "strong" }, t("data.copying", { file: copying })));
      if (!file) return waiting();
      if (!file.file) return dropArea();
      if (file.comma) return [fileCard(), commaCard()];
      const wrong = shown();
      return [asked && toCorrect(faults().map(({ at, text }) => [at, text])), fileCard(), table(wrong), questions(wrong)];
    },
    bar: () => [back("system"),
      ready() && [el("p", { class: "where" }, t("data.folder", { folder: wizard.known.folder })), onward(t("data.save"))]],
    /** Save the same answers for the file as it is now, corrected where it
     * was read, and check it. What they no longer fit is asked here. */
    async again() {
      receive(await ask("data"));
      asked = ready() && faults().length > 0;
      if (ready() && !asked) return save(false);
      open("data");
      if (asked) byId("told").focus();
    },
    async next() {
      if (!ready()) return;
      const told = await ask("data");                             // a file read where it is may have been corrected since
      if (JSON.stringify(told) !== JSON.stringify(file)) receive(told);
      if (!ready()) return draw();
      asked = faults().length > 0;
      if (!asked) return save(false);
      draw();
      byId("told").focus();
    },
  };
})();
