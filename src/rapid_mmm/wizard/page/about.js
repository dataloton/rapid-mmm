// Screen 1: who uses Rapid MMM. Every answer is optional, and "Skip for now"
// saves nothing. wizard/profile.py keeps them, and has the same rule for an
// email address.
"use strict";

SCREENS.about = (() => {
  const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  const APPS = { claude: "Claude", chatgpt: "ChatGPT", gemini: "Gemini / Antigravity", copilot: "Microsoft Copilot", cursor: "Cursor" };
  const LONGEST = 200;

  let answers = null;      // what is in the fields now
  let isWrong = false;     // the email was left in a form that no address has
  let asked = false;       // "Check this computer" was pressed with it
  let deleted = false;

  const saved = () => Object.values(wizard.known.profile).some((answer) => answer.length);
  const uses = () => answers.ai_apps.some((app) => app !== "none");
  const emailWrong = () => answers.email.trim() !== "" && !EMAIL.test(answers.email.trim());

  function emailField() {
    return field("email", {
      label: t("about.email"), help: t("about.email_help"), wrong: isWrong && t("about.email_wrong"), value: answers.email,
      inputmode: "email", autocomplete: "email", autocapitalize: "off", spellcheck: "false", maxlength: LONGEST,
      oninput: ({ target }) => {
        answers.email = target.value;
        if (isWrong && !emailWrong()) mark(false);         // right again: say so at once
      },
      onblur: () => afterClick(() => mark(emailWrong())),  // wrong: only once it has been left
    });
  }

  /** Show or clear the error at the field, with the caret where it was. */
  function mark(wrong) {
    if (wrong === isWrong || wizard.step !== "about") return;
    isWrong = wrong;
    const old = byId("email");
    const typing = document.activeElement === old && old.selectionStart;
    byId("email-field").replaceWith(emailField());
    if (!wrong && asked) {
      asked = false;
      byId("told")?.remove();
    }
    if (typing !== false) {
      byId("email").focus();
      byId("email").setSelectionRange(typing, typing);
    }
  }

  function apps() {
    const names = { ...APPS, other: t("about.app.other"), none: t("about.app.none") };
    const change = ({ target }) => {
      const others = answers.ai_apps.filter((app) => app !== target.value && (app === "none") === (target.value === "none"));
      answers.ai_apps = target.checked ? [...others, target.value] : answers.ai_apps.filter((app) => app !== target.value);
      for (const box of document.querySelectorAll("[name=apps]")) box.checked = answers.ai_apps.includes(box.value);
      if (!uses()) answers.ai_use = "";
      byId("use").replaceWith(use());
    };
    return Object.entries(names).map(([app, name]) => choice("checkbox", "apps", app, name, answers.ai_apps.includes(app), change));
  }

  function use() {
    const change = ({ target }) => {
      answers.ai_use = target.value;
      byId("web-only").hidden = answers.ai_use !== "web";
    };
    return el("fieldset", { id: "use", hidden: !uses() }, el("legend", { class: "small" }, t("about.use")),
      el("div", { class: "choices" }, ["desktop", "web", "both"].map((way) => choice(
        "radio", "use", way, t(`about.use.${way}`), answers.ai_use === way, change))),
      el("div", { role: "status" }, el("p", { class: "note", id: "web-only", hidden: answers.ai_use !== "web" },
        icon("info"), el("span", {}, t("about.web_only")))));
  }

  async function forget() {
    wizard.known.profile = (await ask("profile", { delete: true })).profile;
    answers = structuredClone(wizard.known.profile);
    isWrong = asked = false;
    deleted = true;
    draw();
    byId("deleted").focus();
  }

  return {
    enter() {
      answers ??= structuredClone(wizard.known.profile);
      deleted = false;
    },
    intro: () => [el("p", {}, t("about.what")), el("p", { class: "strong" }, t("about.optional"))],
    body: () => [
      asked && isWrong && toCorrect([["email", t("about.email_wrong")]]),
      el("section", { class: "card", "aria-labelledby": "you" }, el("h2", { id: "you" }, t("about.you")),
        el("div", { class: "pair" },
          field("name", {
            label: t("about.name"), help: t("about.name_help"), value: answers.name, autocomplete: "name", maxlength: LONGEST,
            oninput: ({ target }) => { answers.name = target.value; },
          }),
          emailField()),
        saved() && el("div", {}, button(t("about.delete"), { class: "danger", onclick: () => act(forget) })),
        deleted && el("p", { class: "done-note", id: "deleted", tabindex: "-1" }, icon("ok"), t("about.deleted"))),
      el("section", { class: "card" },
        el("fieldset", { "aria-describedby": "apps-help" }, el("legend", {}, el("h2", {}, t("about.apps"))),
          el("p", { class: "help", id: "apps-help" }, t("about.apps_help")),
          el("div", { class: "choices" }, apps())),
        use()),
    ],
    bar: () => [button(t("about.skip"), { onclick: () => { finished("about"); open("system"); } }),
      el("button", { type: "submit", form: "screen", class: "main" }, t("about.next"))],
    async next() {
      isWrong = asked = emailWrong();
      if (isWrong) {
        draw();
        byId("told").focus();
        return;
      }
      wizard.known.profile = (await ask("profile", { profile: answers })).profile;
      answers = structuredClone(wizard.known.profile);
      finished("about");
      open("system");
    },
  };
})();
