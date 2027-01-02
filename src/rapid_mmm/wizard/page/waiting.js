// The tab a dashboard opens in, until the wizard has built it: it asks each
// second how that is going, then loads the page.
"use strict";

function show(id) {
  for (const part of document.querySelector("main").children) part.hidden = part.id !== id;
}

async function wait() {
  let job = { state: "running" };
  while (job.state === "running") {
    await new Promise((go) => setTimeout(go, 1000));
    try {
      job = await (await fetch(location.href, { headers: { "X-Wizard-Waits": "yes" } })).json();
    } catch {
      show("stopped");
      return;
    }
  }
  if (job.state === "done") {
    location.replace(location.href);           // reload() would keep this page's place, and open the dashboard a little scrolled
    return;
  }
  document.getElementById("why").textContent = job.why;
  show("failed");
}

wait();
