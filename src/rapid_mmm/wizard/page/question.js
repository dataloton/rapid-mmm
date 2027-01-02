// The question box. It writes a post for the project's discussions and opens
// GitHub's own form with it: nothing is sent from here, and nothing is public
// until the reader presses GitHub's button. The lines it adds are in English,
// like the post's readers, and never name a file, a column or a person.
"use strict";

const askTheCommunity = (() => {
  const LONGEST = 4000;    // an address that GitHub still takes, also by way of its sign-in page
  const LONGEST_TITLE = 200;
  const typed = { question: "", details: "" };       // kept while the page is open
  const removed = new Set();

  function added() {
    const { version, python, system } = wizard.known;
    const step = new MMMText.Language(ENGLISH, languages[ENGLISH]).t(`wizard.step.${wizard.step}`);
    const lines = { step: `Step: ${step}`, version: `Rapid MMM ${version}`, python: `Python ${python}`, system };
    return Object.entries(lines).filter(([name]) => !removed.has(name));
  }

  function question(wrong) {
    return field("ask-question", {
      label: t("ask.question"), wrong: wrong && t("ask.empty"), value: typed.question, maxlength: LONGEST_TITLE, autofocus: true,
      oninput: ({ target }) => {
        typed.question = target.value;
        if (wrong && target.value.trim()) show(false, target.selectionStart);
      },
    });
  }

  /** Show or clear the error at the question, with the caret where it was. */
  function show(wrong, caret = 0) {
    byId("ask-question-field").replaceWith(question(wrong));
    byId("ask-question").focus();
    byId("ask-question").setSelectionRange(caret, caret);
  }

  const details = () => el("div", { class: "field" }, el("label", { for: "ask-details" }, t("ask.details")),
    el("textarea", { id: "ask-details", rows: 4, "aria-describedby": "ask-details-help",
      oninput: ({ target }) => { typed.details = target.value; } },
      typed.details),
    el("p", { class: "help", id: "ask-details-help" }, t("ask.details_help")));

  function lines() {
    const remove = (name) => {
      removed.add(name);
      byId("ask-added").replaceWith(lines());
      (byId("ask-added").querySelector("button") ?? byId("ask-details")).focus();
    };
    return el("div", { id: "ask-added" }, added().length > 0 && [el("p", { class: "help" }, t("ask.added")),
      el("ul", { class: "lines" }, added().map(([name, line]) => el("li", {}, el("span", { id: `ask-${name}`, lang: ENGLISH }, line),
        button(t("ask.remove"), { class: "quiet small", "aria-describedby": `ask-${name}`, onclick: () => remove(name) }))))]);
  }

  async function go() {
    const title = typed.question.trim();
    if (!title) {
      show(true);
      return;
    }
    const text = [typed.details.trim(), added().map(([, line]) => line).join("\n")].filter(Boolean).join("\n\n");
    const form = new URL(wizard.known.links.question);
    form.searchParams.set("title", title);
    const whole = new URL(form);
    whole.searchParams.set("body", text);
    const fits = whole.href.length <= LONGEST;
    if (!fits) {
      try {
        await navigator.clipboard.writeText(text);
        fill(byId("ask-copied"), t("ask.copied"));
      } catch { /* the text stays here, to be copied by hand */ }
    }
    window.open(fits ? whole : form, "_blank", "noreferrer");
    if (fits) closeBox();
  }

  return () => box([
    note("warn", el("p", {}, t("ask.public"))),
    el("form", { id: "ask-form", novalidate: true, onsubmit: (event) => { event.preventDefault(); go(); } }, question(false), details()),
    lines()],
  [el("p", { class: "help" }, t("ask.note")), el("p", { class: "strong", id: "ask-copied", role: "status" }),
    button(t("ask.cancel"), { onclick: closeBox }),
    el("button", { type: "submit", form: "ask-form", class: "main" }, icon("out", 18), t("ask.go"))],
  t("ask.title"));
})();
