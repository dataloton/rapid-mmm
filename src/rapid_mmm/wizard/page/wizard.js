// The page's side of the door (docs/design/setup_wizard.md, section 1).
//
// The key in the address is swapped, once, for a session token. The token
// stays in this tab's sessionStorage, so a reload works, and goes in a header
// on every request. Everything is written with textContent, never as HTML.
"use strict";

const KEPT = "rapid-mmm-wizard-token";
const byId = (id) => document.getElementById(id);

// Some browser settings block storage. The page then works until it is reloaded.
const storage = (() => {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
})();
let token = null;

/** What the wizard refused, in its three parts. A bug also has the details
 * that its report asks for. */
class Refusal extends Error {
  constructor({ what, why, next_step, details, log }) {
    super(what);
    this.why = why;
    this.next = next_step;
    this.details = details ? `Details: ${details}${log ? `\nFull details: ${log}` : ""}` : "";
  }
}

async function ask(action, body = {}) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers["X-Wizard-Token"] = token;
  let answer;
  try {
    answer = await fetch(`/api/${action}`, { method: "POST", headers, body: JSON.stringify(body) });
  } catch {
    throw new Refusal({
      what: "The wizard isn't running.",
      why: "the command in the terminal has stopped.",
      next_step: "run rapid-mmm wizard again; your answers are saved.",
    });
  }
  const told = await answer.json();
  if (!answer.ok) throw new Refusal(told.error);
  return told;
}

async function connect() {
  const key = new URLSearchParams(location.hash.slice(1)).get("key");
  history.replaceState(null, "", location.pathname);       // first: out of the address bar
  token = storage?.getItem(KEPT) ?? null;
  if (key) {
    try {
      token = (await ask("session", { key })).token;
      storage?.setItem(KEPT, token);
    } catch (refusal) {
      if (!token) throw refusal;                           // this tab used the key itself, earlier
    }
  }
  return ask("state");
}

function say(heading, text, next, details = "") {
  byId("heading").textContent = heading;
  byId("text").textContent = text;
  byId("next").textContent = next;
  byId("details").textContent = details;
  byId("details").hidden = !details;
  byId("heading").focus();
}

/** The three parts, with the terminal's labels: the second and third are
 * written to follow them, so they start in lower case. A bug's are whole
 * sentences, with no label. */
function refused(problem) {
  const parts = problem instanceof Refusal ? problem : new Refusal({
    what: "This page stopped working.",
    why: String(problem),
    next_step: "run rapid-mmm wizard again; your answers are saved.",
  });
  byId("finish").hidden = true;
  if (parts.details) say(parts.message, parts.why, parts.next, parts.details);
  else say(parts.message, `Why: ${parts.why}`, `What to do: ${parts.next}`);
}

function connected(state) {
  say("Setup is ready", `Models folder: ${state.folder}`, state.file ? `Data file: ${state.file}` : "");
  byId("finish").hidden = false;
}

byId("finish").addEventListener("click", async () => {
  try {
    await ask("finish");
    storage?.removeItem(KEPT);
    byId("finish").hidden = true;
    say("You can close this page", "The wizard has stopped.", "To open it again, run rapid-mmm wizard.");
  } catch (problem) {
    refused(problem);
  }
});

connect().then(connected, refused);
