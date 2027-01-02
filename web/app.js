// Patrimoine's page: the tabs of web/pages.js drawn by the hub kit's declarative page (ui/page.js, hubui.page),
// their panels reading and writing the app's API through the runtime pages.js gives. It also registers the service
// worker (/sw.js, the kit's PWA piece: the shell offline, the install by the browser) and offers the app's
// notifications (the kit's push helper, /kit/push.js, the hub's ADR-038) when the browser and the server can.
import { mountImport } from "/import.js";
import { dressStart, drawOverview, overview } from "/overview.js";
import { doneText, IMPORT_PANEL, pageSpec, runtime, TABS } from "/pages.js";

const host = document.getElementById("app");

let handle = null;
let started = false;

// The question of an exchange with another app is asked where its data is: the accounts given, the savings read. Never before the
// first account, nor over the other tabs.
function showAsk() {
  const box = document.getElementById("links-ask-box");
  if (!box) return;
  box.hidden = !(started && handle && ["comptes", "revenus"].includes(handle.tab));
  box.dataset.tab = handle ? handle.tab : "";
}

// The top of the Bilan (web/overview.js), in the panel the page leaves empty for it.
async function drawTop(rt) {
  const box = host.querySelector('[data-panel="net"] .ui-page-body');
  if (!box) return;
  box.setAttribute("aria-busy", "true");
  try {
    const [summary, history, accounts] = await Promise.all(["summary", "history", "accounts"].map(rt.doc));
    const d = overview(summary, history, accounts);
    drawOverview(box, d, { onFill: () => go("comptes") });
    // nothing entered yet: no empty tables under the invitation to fill an account
    const top = box.closest("[data-panel]");
    if (!d.classes.length && !d.debts) for (const panel of top.parentElement.children) panel.hidden = panel !== top;
  } catch (e) {
    box.textContent = `Le total n'a pas pu être lu : ${e && e.message ? e.message : e}`;
  }
  box.removeAttribute("aria-busy");
}

// What the forms choose from, besides the accounts. The goals only for their names (offline): whatever time the prices take.
const CHOICES = ["income", "goals?offline=1", "loans", "collect", "personal", "crypto-sales", "defi"];
// The tabs without a form: shown before those answers are there.
const FORMLESS = ["bilan", "risque"];

// What waits for the choices: the page drawn without them, built again with them (settle). Null once it is.
let waiting = null;
// The runtimes whose choices were read once: their page is then drawn whole, from what they keep.
const answered = new WeakSet();
const known = (rt) => answered.has(rt);

// Builds the page again with its choices: at once on a tab with forms, unless its reader began to fill one, else when they
// change tab, so the figures they read never blink.
function settle(moving) {
  if (!waiting || !waiting.ready) return;
  if (FORMLESS.includes(handle.tab) || (!moving && host.querySelector("[data-typed]"))) return;
  const { rt } = waiting;
  waiting = null;
  void draw(rt, handle.tab);
}

function go(id) {
  handle.show(id);
  settle(true);
}

// The page from the engine's answers its forms choose from, read through the runtime, so the panels reading the same verbs
// share the answers. Each answer is a run of the engine: first the three the total needs, then the others, while the page is
// already there on a tab without a form. Without an account the page is the first start, and the others are never asked.
// `done` ({verb, out}): the write just made, whose outcome is written again beside its form or its button once the page is
// built again (the old one, and its message, are gone).
async function draw(rt, tab, done) {
  const read = (path) => rt.doc(path).catch((e) => ({ failed: e && e.message ? e.message : String(e) }));
  const mine = {};
  waiting = mine;
  for (const path of ["summary", "history"]) void read(path);
  const accounts = await read("accounts");
  if (waiting !== mine) return;
  const empty = !!accounts && accounts.from === null;
  let rest = [];
  if (!empty) {
    const all = Promise.all(CHOICES.map(read));
    if (!done && !known(rt) && FORMLESS.includes(tab || "bilan")) {
      Object.assign(mine, { rt, ready: false });
      void all.then(() => {
        mine.ready = true;
        answered.add(rt);
        if (waiting === mine) settle(false);
      });
    } else {
      rest = await all;
      if (waiting !== mine) return;
      answered.add(rt);
      waiting = null;
    }
  } else waiting = null;
  const [income, goals, loans, collect, personal, crypto, defi] = rest;
  const ok = (d) => (d && !d.failed ? d : null);
  const problem = accounts && accounts.failed ? accounts.failed : null;
  const y = globalThis.scrollY;
  const spec = pageSpec({ accounts: ok(accounts), income: ok(income), goals: ok(goals), loans: ok(loans), collect: ok(collect), personal: ok(personal), crypto: ok(crypto), defi: ok(defi) }, { problem });
  handle = hubui.page(host, spec, { rt, tab });
  started = !!(ok(accounts) && ok(accounts).accounts.length);
  showAsk();
  host.removeAttribute("aria-busy");
  dressStart(host);
  void drawTop(rt);
  const importHost = spec.panels[IMPORT_PANEL] ? host.querySelector(`[data-panel="${IMPORT_PANEL}"] .ui-page-body`) : null;
  const importer = importHost ? mountImport(importHost, rt, accounts) : null;
  if (y) handle.ready.then(() => globalThis.scrollTo(0, y));
  if (done && done.verb === "import-save") {
    if (importer) importer.say(doneText(done.verb, done.out));
  } else if (done) {
    const name = Object.keys(spec.panels).find((n) => {
      const p = spec.panels[n];
      return (p.submit && p.submit.verb === done.verb) || (p.actions || []).some((a) => a.verb === done.verb);
    });
    const status = name ? host.querySelector(`[data-panel="${name}"] .ui-page-form-status, [data-panel="${name}"] .ui-page-actions .ui-feedback`) : null;
    if (status) status.textContent = doneText(done.verb, done.out);
  }
  if (handle.notes.length) console.warn("patrimoine: page notes", handle.notes);
}

async function boot() {
  // After a write, the page is built again from the engine's answers (the runtime forgot what it had read): the
  // figures and the forms' choices are the engine's, never patched here. A removal asks first.
  const rt = runtime({
    // the first account made: on to the tab where its content is entered
    onWrite: (verb, out) => draw(rt, verb === "account-start" ? "comptes" : handle ? handle.tab : undefined, { verb, out }),
    confirm: (message) => globalThis.confirm(message),
  });
  const wanted = location.hash.slice(1);
  await draw(rt, TABS.includes(wanted) ? wanted : undefined);
  // The tab in the address, so a reload or a link opens it.
  host.addEventListener("click", (ev) => {
    const tab = ev.target && ev.target.closest ? ev.target.closest("[role=tab][data-tab]") : null;
    if (tab) globalThis.history.replaceState(null, "", `#${tab.getAttribute("data-tab")}`);
    if (tab) settle(true);
    if (tab) setTimeout(showAsk);
  });
  host.addEventListener("input", (ev) => {
    const form = ev.target && ev.target.closest ? ev.target.closest("form") : null;
    if (form) form.setAttribute("data-typed", "");
  });
  globalThis.addEventListener("hashchange", () => {
    const id = location.hash.slice(1);
    if (TABS.includes(id) && handle) go(id);
    showAsk();
  });
  // The owner's answers on the exchanges with their other apps (the kit's links piece): the questions left, and the setting that
  // cuts one. The page is built again after an answer on what it reads. Without the module nothing is asked, so nothing is exchanged.
  import("/kit/links.js")
    .then(async ({ mountLinks }) => {
      const onAnswer = (link) => {
        if (link.to !== "patrimoine") return;
        rt.forget();
        void draw(rt, handle ? handle.tab : undefined);
      };
      await mountLinks("#links-ask", { asked: true, onAnswer });
      const all = await mountLinks("#links", { onAnswer });
      document.getElementById("links-box").hidden = all.el.hidden;
    })
    .catch(() => undefined);
}

boot().catch((e) => {
  host.textContent = `La page n'a pas pu se construire : ${e && e.message ? e.message : e}`;
});

// The browser installs the app and opens it offline (the hub's ADR-028); a refusal (a browser without it) changes nothing.
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => undefined);

// The notifications: shown only where they can work (a secure page, a service worker, the server's key). The
// permission is asked from the click alone. Loaded apart, so the page works when the module is missing.
import("/kit/push.js")
  .then(async (push) => {
    if (!push.pushSupported()) return;
    const state = await push.pushState();
    if (!state.publicKey) return;
    const $ = (id) => document.getElementById(id);
    const show = async (note) => {
      const on = !!(await push.currentSubscription());
      $("push-state").textContent = note || (on ? "actives sur cet appareil" : push.permission() === "denied" ? "refusées dans ce navigateur" : "désactivées");
      $("push-on").hidden = on;
      $("push-off").hidden = !on;
      $("push-test").hidden = !on || !state.sending;
    };
    // Each button follows the kit's convention (hubui.act, kit/template/ui/hubui.js): busy from the click until the
    // browser and the server answer, the outcome written in place in the state line (role=status), ✓ or ✕ before it.
    const act = (id, fn, ok) => hubui.act($(id), fn, { status: $("push-state"), ok: () => show(ok), error: (e) => show(e.message) });
    act("push-on", () => push.subscribe({ label: navigator.platform || "" }));
    act("push-off", () => push.unsubscribe());
    act("push-test", () => push.sendTest(), "actives ; notification de test envoyée");
    await show();
    // It enters as everything the kit shows does (ui/motion.js, the hub's ADR-072), never a cold pop.
    if (window.hubui && window.hubui.enter) window.hubui.enter($("push"));
    else $("push").hidden = false;
  })
  .catch(() => undefined);

// A version that is out (the kit's ADR-2026-12-26-kit-update-notice): a band at the top, its news, « Mettre à jour et relancer ».
// The kit's server looks for it; nothing shows when the hub opens the app.
import("/kit/update.js").then(({ mountUpdate }) => mountUpdate({ app: "Patrimoine" })).catch(() => undefined);
