// The top of the Bilan: what it is all worth, how it moved, what it is made of, account by account. The kit's page has no
// panel of this shape, so the panel « net » is an empty one this module fills, as import.js fills its own. The amounts are
// the engine's; the page only takes the difference of two of its points, and a share of their sum.
// The first start shows the same drawing, with invented figures, so its reader sees what the app gives.
import { LABELS } from "./pages.js";

const CLASSES = ["real_estate", "equity", "cash", "crypto", "stablecoin", "fund", "other"];
const euro = (v) => `${Math.round(v).toLocaleString("fr-FR")} €`;
const signed = (v) => `${v < 0 ? "−" : "+"} ${euro(Math.abs(v))}`;
const colour = (k) => `var(--ui-series-${CLASSES.indexOf(CLASSES.includes(k) ? k : "other") + 1})`;
const day = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });
const month = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString("fr-FR", { month: "short", year: "numeric" });

// What the drawing shows, from the engine's answers; no DOM, so it is tested.
export function overview(summary, history, accounts) {
  const points = ((history && history.points) || []).map((p) => ({ date: p.date, eur: p.net_worth_eur }));
  const last = points[points.length - 1];
  // The change since the last point that is a year old or more, else since the first one.
  let since = null;
  if (points.length > 1) {
    const yearAgo = `${Number(last.date.slice(0, 4)) - 1}${last.date.slice(4)}`;
    const from = points.filter((p) => p.date <= yearAgo).pop() || points[0];
    since = { date: from.date, eur: last.eur - from.eur };
  }
  const held = Object.entries(summary.by_asset_class || {}).filter(([, v]) => v > 0);
  const sum = held.reduce((a, [, v]) => a + v, 0);
  return {
    net: summary.net_worth_eur, gross: summary.gross_assets_eur, debts: summary.liabilities_eur, asOf: summary.as_of || null,
    lacking: (summary.unpriced || []).map((u) => u.name), points, since,
    classes: held.sort((a, b) => CLASSES.indexOf(a[0]) - CLASSES.indexOf(b[0])).map(([id, eur]) => ({ id, label: LABELS.asset_class[id] || id, eur, share: eur / sum })),
    accounts: ((accounts && accounts.accounts) || []).map((a) => ({ id: a.id, label: a.label, kind: LABELS.account_kind[a.kind] || a.kind, eur: a.value_eur, main: mainClass(a) })),
    // an account held through a company counts for the owner's part alone in the total
    partly: ((accounts && accounts.accounts) || []).reduce((n, a) => n + (a.value_eur || 0), 0) > summary.gross_assets_eur + 1,
  };
}

function mainClass(a) {
  const line = (a.lines || []).slice().sort((x, y) => (y.value_eur || 0) - (x.value_eur || 0))[0];
  return line ? line.asset_class : { real_estate: "real_estate", crypto_wallet: "crypto", bank: "cash" }[a.kind] || "equity";
}

function node(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function svg(tag, attrs) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
}

// The net worth's curve, from zero so that its slope is not exaggerated: its first and last days under it, the value under the pointer.
function curve(points) {
  const W = 640, H = 200;
  const fig = node("figure", "ov-curve");
  const values = points.map((p) => p.eur);
  const low = Math.min(0, ...values), high = Math.max(0, ...values);
  const span = (high - low || 1) * 1.08;
  const t = points.map((p) => Date.parse(p.date));
  const x = (i) => ((t[i] - t[0]) / (t[t.length - 1] - t[0] || 1)) * W;
  const y = (v) => H - ((v - low) / span) * H;
  const line = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p.eur).toFixed(1)}`).join("");
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", role: "img", "aria-label": `Patrimoine net : ${euro(values[0])} le ${day(points[0].date)}, ${euro(values[values.length - 1])} le ${day(points[points.length - 1].date)}` });
  s.append(svg("path", { d: `${line}L${W} ${H}L0 ${H}Z`, class: "ov-area" }), svg("path", { d: line, class: "ov-line", "vector-effect": "non-scaling-stroke" }));
  const plot = node("div", "ov-plot");
  const dot = node("span", "ov-dot");
  const tip = node("output", "ov-tip");
  const at = (i) => {
    dot.style.left = `${(x(i) / W) * 100}%`;
    dot.style.top = `${(y(points[i].eur) / H) * 100}%`;
    tip.textContent = `${month(points[i].date)} : ${euro(points[i].eur)}`;
  };
  const rest = () => at(points.length - 1);
  plot.addEventListener("pointermove", (ev) => {
    const box = plot.getBoundingClientRect();
    const px = ((ev.clientX - box.left) / box.width) * W;
    at(points.reduce((best, _, i) => (Math.abs(x(i) - px) < Math.abs(x(best) - px) ? i : best), 0));
  });
  plot.addEventListener("pointerleave", rest);
  plot.append(s, dot);
  const ends = node("figcaption", "ov-ends");
  ends.append(node("span", "", month(points[0].date)), tip, node("span", "", month(points[points.length - 1].date)));
  rest();
  fig.append(plot, ends);
  return fig;
}

// What it is made of: one bar, a part per class, each named under it with its amount and its share.
function parts(classes) {
  const box = node("div", "ov-parts");
  const bar = node("div", "ov-bar");
  bar.setAttribute("aria-hidden", "true");
  const list = node("ul", "ov-legend");
  for (const c of classes) {
    const part = node("span");
    part.style.flexGrow = String(c.share);
    part.style.background = colour(c.id);
    part.title = `${c.label} : ${euro(c.eur)}`;
    bar.append(part);
    const li = node("li");
    const key = node("span", "ov-key");
    key.style.background = colour(c.id);
    li.append(key, node("span", "ov-name", c.label), node("strong", "", euro(c.eur)), node("span", "mute", `${Math.round(c.share * 100)} %`));
    list.append(li);
  }
  box.append(node("h3", "", "Ce qui le compose"), bar, list);
  return box;
}

function accountList(accounts, partly) {
  const box = node("div", "ov-accounts");
  const list = node("ul");
  for (const a of accounts.slice().sort((x, y) => (y.eur || 0) - (x.eur || 0))) {
    const li = node("li");
    li.style.setProperty("--ov-tone", colour(a.main));
    const name = node("span", "ov-name");
    name.append(node("b", "", a.label), ...(a.kind === a.label ? [] : [node("span", "mute", a.kind)]));
    li.append(name, a.eur ? node("strong", "", euro(a.eur)) : node("span", "mute", "à remplir"));
    list.append(li);
  }
  box.append(node("h3", "", "Mes comptes"), list);
  if (partly) box.append(node("p", "ov-note mute", "Un compte détenu en partie est affiché ici en entier. Le total ne compte que votre part."));
  return box;
}

// Draws it in `host`. o.onFill: what « Remplir un compte » does, offered while nothing is entered.
export function drawOverview(host, d, o = {}) {
  const box = node("div", "ov");
  const head = node("div", "ov-head");
  const figure = node("div", "ov-figure");
  figure.append(node("p", "ov-label", d.lacking.length ? "Patrimoine net (incomplet)" : "Patrimoine net"), node("p", "ov-net", euro(d.net)));
  if (d.since) {
    const p = node("p", "ov-since");
    p.append(node("strong", "", signed(d.since.eur)), ` depuis le ${day(d.since.date)}`);
    figure.append(p);
  }
  const facts = node("dl", "ov-facts");
  for (const [k, v] of [["Ce que je possède", euro(d.gross)], ["Ce que je dois", euro(d.debts)], ...(d.asOf ? [["Arrêté au", day(d.asOf)]] : [])]) {
    const pair = node("div");
    pair.append(node("dt", "", k), node("dd", "", v));
    facts.append(pair);
  }
  figure.append(facts);
  if (d.lacking.length) figure.append(node("p", "mute", `Non compté, faute de cours ou de taux : ${d.lacking.join(", ")}.`));
  head.append(figure);
  if (d.points.length > 1) head.append(curve(d.points));
  else if (!d.classes.length && o.onFill) {
    const next = node("div", "ov-next");
    const go = node("button", "btn primary", "Remplir un compte");
    go.type = "button";
    go.addEventListener("click", o.onFill);
    next.append(node("p", "", "Vos comptes sont vides. Saisissez un solde ou importez un relevé : le total apparaît ici."), go);
    head.append(next);
  }
  box.append(head);
  if (d.classes.length || d.accounts.length) {
    const row = node("div", "ov-row");
    if (d.classes.length) row.append(parts(d.classes));
    if (d.accounts.length) row.append(accountList(d.accounts, d.partly));
    box.append(row);
  }
  host.replaceChildren(box);
}

// Invented figures, for the first start alone.
export const EXAMPLE = {
  net: 148200, gross: 231200, debts: 83000, asOf: null, lacking: [], since: { date: "2025-12-31", eur: 16900 },
  points: [118, 121, 120, 124, 129, 127, 131, 134, 133, 138, 142, 144, 148.2].map((k, i) => ({ date: new Date(Date.UTC(2025, 12 + i, 0)).toISOString().slice(0, 10), eur: k * 1000 })),
  classes: [["real_estate", 140000], ["equity", 62000], ["cash", 21200], ["crypto", 8000]].map(([id, eur]) => ({ id, label: LABELS.asset_class[id], eur, share: eur / 231200 })),
  accounts: [],
};

// The first start, around the kit's form: what the app gives on one side, the form on the other.
export function dressStart(page) {
  const form = page.querySelector('[data-panel="start"]');
  if (!form) return;
  const intro = node("section", "ov-welcome");
  const steps = node("ol");
  for (const t of ["Donnez un nom à un premier compte.", "Saisissez son solde, ou importez un relevé de votre banque.", "Ajoutez les autres quand vous voulez : le total suit."]) steps.append(node("li", "", t));
  const show = node("figure", "ov-example");
  const body = node("div");
  drawOverview(body, EXAMPLE);
  show.append(node("figcaption", "tag", "Exemple, avec des chiffres inventés"), body);
  intro.append(node("h2", "", "Tout ce que vous possédez, moins ce que vous devez."), steps);
  const grid = form.parentElement;
  grid.classList.add("ov-start");
  grid.prepend(intro);
  grid.append(show);
}
