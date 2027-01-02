// The four pages (web/pages.js) on Node's own test runner, no dependency: GitHub's CI runs it
// (`node --test "tests/web/*.spec.ts"`). A stand-in fetch answers as the app's API does; the page document is checked
// for its tabs, its panels' verbs and its forms; the runtime for what it asks and posts and the rows it gives back.
// The kit's renderer reading the same document runs where the kit is laid (tests/pages.test.ts).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";

// web/ is the browser's plain JavaScript, out of tsconfig's include (as the kit's own web/app.js): imported by its URL,
// so the type check stays on src/ and tests/, and eslint checks web/.
const { body, doneText, LABELS, pageSpec, runtime, shape, TABS, VERBS } = await import(new URL("../../web/pages.js", import.meta.url).href);

describe("the page's scripts", () => {
  it("loads the kit's forms and tables after hubui.js and before the page (a file of their own since kit 0.34.0)", () => {
    const html = readFileSync(new URL("../../web/index.html", import.meta.url), "utf8");
    const at = (src: string) => html.indexOf(`src="${src}"`);
    assert.ok(at("/ui/hubui.js") >= 0);
    assert.ok(at("/ui/hubui-forms.js") > at("/ui/hubui.js"));
    assert.ok(at("/app.js") > at("/ui/hubui-forms.js"));
  });
});

const SUMMARY = {
  verb: "summary", as_of: "2026-06-30", from: "snapshot", net_worth_eur: 151000, gross_assets_eur: 241000, liabilities_eur: 90000,
  by_entity: [{ id: "alex", name: "Alex", net_eur: 151000 }],
  by_asset_class: { cash: 20000, real_estate: 180000 }, by_liquidity: { liquid: 61000, illiquid: 180000 }, by_currency: { EUR: 241000 },
};
const HISTORY = { verb: "history", points: [
  { date: "2026-05-31", net_worth_eur: 150000, gross_assets_eur: 240000, liabilities_eur: 90000 },
  { date: "2026-06-30", net_worth_eur: 151000, gross_assets_eur: 241000, liabilities_eur: 90000 },
] };
const ALLOCATION = { verb: "allocation", weights: { by_asset_class: { cash: 0.083, real_estate: 0.747 }, by_currency: { EUR: 1 }, by_liquidity: { liquid: 0.253 } },
  drift: [{ asset_class: "cash", actual_weight: 0.083, target_weight: 0.1, drift_pp: -1.7, gap_eur: 4100 }] };
const ACCOUNTS = {
  verb: "accounts", as_of: "2026-06-30", from: "snapshot", root_id: "alex",
  entities: [{ id: "alex", name: "Alex", kind: "personne_physique" }, { id: "sci", name: "SCI", kind: "sci" }],
  accounts: [
    { id: "alex_bank", label: "Cash", kind: "bank", entity_id: "alex", entity_name: "Alex", currency: "EUR", value_eur: 20000,
      lines: [{ account_id: "alex_bank", instrument: "EUR", quantity: 20000, asset_class: "cash", price: 1, currency: "EUR", price_source: "manuel", price_date: "2026-06-30", value_eur: 20000 }] },
    { id: "sci_immo", label: "Appartement", kind: "real_estate", entity_id: "sci", entity_name: "SCI", currency: "EUR", value_eur: 300000,
      lines: [{ account_id: "sci_immo", instrument: "APPT_A", quantity: 1, asset_class: "real_estate", price: 300000, currency: "EUR", price_source: "manuel", price_date: "2026-03-31", value_eur: 300000 }] },
  ],
  asset_classes: ["crypto", "stablecoin", "equity", "cash", "real_estate", "fund", "other"],
};
const LOANS = { verb: "loans", loans: [{ id: "l1", entity_id: "sci", label: "Prêt", currency: "EUR", principal: 1200, annual_rate: 0.035, months: 12,
  start: "2026-01-01", end: "2027-01-01", payment: 101.9, payments_made: 5, remaining: 707.3,
  schedule: [{ n: 1, date: "2026-02-01", remaining: 1101.6 }, { n: 2, date: "2026-03-01", remaining: 1002.9 }] }] };
const INCOME = { verb: "income", months: [{ month: "2026-03", total_eur: 645, by_kind: { rent: 600, dividend: 45 }, by_entity: { sci: 1000, alex: 45 } }],
  records: [{ date: "2026-03-05", entity_id: "sci", kind: "rent", amount: 1000, currency: "EUR", label: "Loyer" }, { date: "2026-03-20", entity_id: "alex", kind: "dividend", amount: 45, currency: "EUR" }] };
const GOALS = { verb: "goals", goals: [{ id: "g1", label: "Cible", target_net_worth_eur: 200000, by: "2027-06-30", net_worth_eur: 151000, gap_eur: 49000,
  months_left: 12, reached: false, monthly_amount_eur: 4083.33, monthly_rate: 0.023777 }] };

const COLLECT = { verb: "collect", mode: "delegated", mapped: 2, by_etl: ["AAPL"], by_app: ["BTC"],
  instruments: [{ name: "AAPL", asset_class: "equity", ref: null }, { name: "BTC", asset_class: "crypto", ref: "binance:BTC/EUR" }, { name: "OLD", asset_class: null, ref: "euronext:PAR.FR0000000001" }], etl: { used: true, why: null, written_at: "2026-06-30T20:00:00Z" } };

const PERSONAL = { verb: "personal", root_id: "alex",
  entered: { monthly_expenses_eur: 2000, reserve_months: 12, birth_date: "1990-05-10", quarters: 40, quarters_on: null },
  reserve: { as_of: "2026-06-30", accounts: ["Cash"], cash_eur: 20000, monthly_expenses_eur: 2000, months_covered: 10, target_months: 12, target_eur: 24000, gap_eur: 4000 },
  retirement: { known: true, reason: null, source: "S", checked: "2027-01-02", legal_age: { years: 64, months: 0 }, legal_on: "2054-05-10", quarters_asked: 172,
    full_rate_age: 67, full_rate_on: "2057-05-10", quarters: 40, quarters_on: "2026-12-31", quarters_left: 132, quarters_at_legal: 149 },
  tax_return: { year: 2026, source: "T", checked: "2027-01-02", income: [{ kind: "dividend", total_eur: 45, box: "2DC" }, { kind: "other", total_eur: 5, box: null }],
    checks: ["bank-statement", "securities-sold", "pea-withdrawal", "crypto-sold", "accounts-abroad", "rents"].map((id) => ({ id, accounts: ["Cash"] })) } };
const EXPOSURE = { verb: "exposure", complete: true, unpriced: [], market: { eur: 41000, of_gross: 0.170124, of_net: 0.271523 },
  by_class: { equity: 11000, crypto: 30000, fund: 0, cash: 20000, real_estate: 180000 },
  top_lines: [{ instrument: "APPT_A", asset_class: "real_estate", eur: 180000, of_gross: 0.746888 }],
  stress: [{ id: "equity", label: "Actions −40 %", change_eur: -4400, change_of_net: -0.029139, net_worth_after_eur: 146600, by_class: { equity: -4400 }, unshocked: ["real_estate", "crypto"] },
    { id: "all", label: "Tout à la fois", change_eur: -62900, change_of_net: -0.416556, net_worth_after_eur: 88100, by_class: {}, unshocked: [] }],
  volatility: null, vols_missing: ["equity"], limits: [{ kind: "class_max", label: "real_estate", limit: 0.5, actual: 0.746888, breached: true }] };

const CRYPTO = { verb: "crypto-sales", root_id: "alex", source: "F", checked: "2027-01-02",
  sales: [{ id: "sale_2026_03_01", date: "2026-03-01", label: "", portfolio_eur: 1200, price_eur: 450, fees_eur: 0, net_eur: 450, paid_eur: 1000, used_eur: 0, cost_left_eur: 1000, cost_share_eur: 375, gain_eur: 75, no_purchase: false }],
  years: [{ year: 2026, sales: 1, total_eur: 450, gain_eur: 75, exempt: false, box: "3AN" }, { year: 2025, sales: 1, total_eur: 300, gain_eur: 20, exempt: true, box: null }],
  operations: [{ id: "sale_2026_03_01", entity_id: "alex", date: "2026-03-01", kind: "sale", amount_eur: 450, fees_eur: 0, portfolio_eur: 1200, label: "" },
    { id: "purchase_2026_01_01", entity_id: "alex", date: "2026-01-01", kind: "purchase", amount_eur: 1000, fees_eur: 0, portfolio_eur: null, label: "plateforme" }] };

const TAX = { verb: "tax", as_of: "2026-06-30", latent_tax_eur: 111.6, after_tax_net_worth_eur: 1888.4, unknown_cost_basis: ["BTC"], lines: [
  { label: "Mon PEA", account: "alex_pea", asset_class: "equity", regime: "IR", gain_eur: 600, rate: 0.186, tax_eur: 111.6, notes: ["ouvert avant 2018"], basis: { text: "18,6 %" } },
  { label: "cash", account: null, asset_class: "cash", regime: "IR", gain_eur: 0, rate: 0, tax_eur: 0, notes: [], basis: null }] };

const API: Record<string, unknown> = {
  tax: TAX,
  summary: SUMMARY, history: HISTORY, allocation: ALLOCATION, exposure: EXPOSURE, accounts: ACCOUNTS, loans: LOANS, "loans?schedule=1": LOANS, income: INCOME, goals: GOALS, collect: COLLECT, personal: PERSONAL, "crypto-sales": CRYPTO,
};

interface Call { url: string; method: string; body?: unknown }

function api(fail: Record<string, [number, string]> = {}) {
  const calls: Call[] = [];
  const fetch = (url: string, init: { method?: string; body?: string } = {}) => {
    const path = url.replace(/^\/api\//, "");
    calls.push({ url, method: init.method ?? "GET", ...(init.body ? { body: JSON.parse(init.body) } : {}) });
    const failed = fail[path];
    if (failed) return Promise.resolve(new Response(JSON.stringify({ error: "engine-failed", message: failed[1] }), { status: failed[0] }));
    const doc = init.method === "POST" ? { verb: path, ok: true } : API[path];
    if (doc === undefined) return Promise.resolve(new Response("{}", { status: 404 }));
    return Promise.resolve(new Response(JSON.stringify(doc), { status: 200, headers: { "content-type": "application/json" } }));
  };
  return { fetch, calls };
}

describe("the risk tab", () => {
  it("shows the exposure, the shocks and the limits, and says which volatility is missing", async () => {
    const rt = runtime({ fetch: api().fetch });
    const rows = async (verb: string) => (await rt.call(verb)).out;
    const stats = await rows("risque-stats");
    assert.deepEqual(stats.map((s: { value: unknown }) => s.value), [41000, 17, -62900, "—"]);
    assert.equal(stats[2].label, "Pire choc : Tout à la fois");
    assert.equal(stats[3].unit, "à déclarer : Actions");
    assert.deepEqual((await rows("risque-classes"))[2], { classe: "Fonds", eur: 0, dette: null, risque: null });
    assert.deepEqual((await rows("risque-chocs"))[0], { choc: "Actions −40 %", eur: -4400, part: -2.9, apres: 146600, sans: "Immobilier, Crypto" });
    assert.deepEqual(await rows("risque-lignes"), [{ rang: 1, instrument: "APPT_A", classe: "Immobilier", eur: 180000, part: 74.7 }]);
    assert.deepEqual(await rows("risque-limites"), [{ etat: "Dépassée", limite: "Immobilier, au plus", seuil: 50, actuel: 74.7 }]);
  });

  it("marks incomplete figures, and gives each class its share of the risk once it is known", () => {
    const vol = { eur: 9000, contributions: { crypto: 0.8, equity: 0.2 } };
    const stats = shape.riskStats({ ...EXPOSURE, complete: false, volatility: vol, vols_missing: [] });
    assert.ok(stats.every((s: { label: string }) => s.label.endsWith("(incomplet)")));
    assert.equal(shape.riskClasses({ ...EXPOSURE, volatility: vol })[1].risque, 80);
    assert.equal(shape.riskClasses({ ...EXPOSURE, debt_by_class: { crypto: 12000 } })[1].dette, 12000);
  });
});

describe("the page document", () => {
  const DOCS = { accounts: ACCOUNTS, income: INCOME, goals: GOALS, loans: LOANS, collect: COLLECT };
  const spec = pageSpec(DOCS, { today: "2026-07-01" });

  it("has the seven tabs, each panel declared once and in a tab", () => {
    const tabs: { id: string; label: string; panels: string[] }[] = spec.tabs;
    assert.deepEqual(tabs.map((t) => t.id), TABS);
    assert.deepEqual(tabs.map((t) => t.label), ["Bilan", "Risque", "DeFi", "Comptes", "Immobilier", "Revenus et objectifs", "Réserve, retraite, impôts"]);
    const placed = tabs.flatMap((t) => t.panels);
    assert.deepEqual([...placed].sort(), Object.keys(spec.panels).sort());
    assert.equal(new Set(placed).size, placed.length);
    assert.match(spec.about, /pas un conseil, aucun ordre/);
  });

  it("names only the runtime's verbs: reads for the panels, writes for the forms", () => {
    for (const [name, p] of Object.entries(spec.panels) as [string, { kind?: string; rows?: { verb: string }; submit?: { verb: string } }][]) {
      if (p.kind === "form") assert.ok(VERBS.writes.includes(p.submit?.verb ?? ""), name);
      else if (p.kind !== "markdown") assert.ok(VERBS.reads.includes(p.rows?.verb ?? ""), name);
    }
    assert.deepEqual([...VERBS.writes].sort(), ["account-add", "account-line", "account-start", "collect-set", "crypto-purchase", "crypto-remove", "crypto-sale", "defi-now", "defi-remove", "defi-settings", "defi-wallet", "goal-remove", "goal-set", "import-save", "income-add", "income-remove", "loan-remove", "loan-set", "pea-set", "prices-refresh", "property-value", "reserve-set", "retirement-set", "source-set"]);
  });

  it("offers the group's accounts and entities in the forms, real-estate accounts for a property", () => {
    const p = spec.panels as Record<string, { schema: { properties: Record<string, { enum?: string[] }> }; value?: Record<string, string> }>;
    assert.deepEqual(p.entry?.schema.properties.account_id?.enum, ["alex_bank", "sci_immo"]);
    assert.deepEqual(p.propertyValue?.schema.properties.account_id?.enum, ["sci_immo"]);
    assert.deepEqual(p.loanEntry?.schema.properties.entity_id?.enum, ["alex", "sci"]);
    assert.deepEqual(p.incomeEntry?.schema.properties.kind?.enum, ["dividend", "rent", "interest", "other"]);
    assert.equal(p.entry?.value?.date, "2026-07-01");
  });

  it("asks a PEA's opening and payments only when there is one, with what is known", () => {
    assert.equal(spec.panels.peaEntry, undefined);
    const pea = { ...ACCOUNTS.accounts[0], id: "alex_pea", label: "PEA", kind: "pea", opened: "2019-03-01", contributions: null };
    const p = pageSpec({ accounts: { ...ACCOUNTS, accounts: [...ACCOUNTS.accounts, pea] } });
    assert.deepEqual(p.panels.peaEntry?.value, { id: "alex_pea", opened: "2019-03-01" });
    assert.ok(p.tabs.find((t: { id: string }) => t.id === "comptes")?.panels.includes("peaEntry"));
    assert.deepEqual(body.pea({ id: "alex_pea", contributions: "1400,5" }), { id: "alex_pea", contributions: 1400.5 });
    assert.deepEqual(body.pea({ id: "alex_pea", opened: "2019-03-01" }), { id: "alex_pea", opened: "2019-03-01" });
  });

  it("shows the latent tax: its total, each rate with what was assumed, and the lines left out", () => {
    const rows = shape.tax(TAX);
    assert.deepEqual(rows.map((r: { quoi: string }) => r.quoi), ["Total", "PEA : Mon PEA", "BTC"]);
    assert.deepEqual([rows[1]?.taux, rows[1]?.impot, rows[1]?.note], [18.6, 111.6, "18,6 % ; ouvert avant 2018"]);
    assert.deepEqual(shape.tax({ lines: [], unknown_cost_basis: [] }), []);
  });

  it("offers today's prices once a line is there, and says which ones a silent source left", async () => {
    const net = (d: unknown) => (pageSpec({ accounts: d }).panels as unknown as Record<string, { actions?: { verb: string }[] }>).net?.actions;
    assert.deepEqual(net(ACCOUNTS)?.map((a) => a.verb), ["prices-refresh"]);
    assert.equal(net({ ...ACCOUNTS, accounts: ACCOUNTS.accounts.map((a) => ({ ...a, lines: [] })) }), undefined);
    const { fetch, calls } = api();
    assert.ok((await runtime({ fetch }).call("prices-refresh")).ok);
    assert.deepEqual(calls[0], { url: "/api/snapshot-refresh", method: "POST", body: {} });
    assert.equal(doneText("prices-refresh", { kept: [] }), "✓ Actualisé.");
    assert.match(doneText("prices-refresh", { kept: [{ name: "BTC" }, { name: "ACME" }] }), /sauf BTC, ACME/);
    assert.equal(doneText("goal-remove"), "✓ Supprimé.");
  });

  it("lets the owner choose an instrument's price source, and says the price found", () => {
    const p = spec.panels as Record<string, { schema: { properties: Record<string, { enum?: string[] }> } }>;
    assert.deepEqual(p.sourceEntry?.schema.properties.instrument?.enum, ["AAPL", "BTC", "OLD"]);
    assert.equal(pageSpec({ accounts: ACCOUNTS }).panels.sourceEntry, undefined);
    assert.deepEqual(shape.sources(COLLECT).map((r: { source: string; code: string; classe: string }) => [r.source, r.code, r.classe]), [
      ["Aucune (prix saisi)", "", "Actions"], ["Crypto (Binance)", "BTC/EUR", "Crypto"], ["Paris (Euronext)", "FR0000000001", "plus détenu"]]);
    assert.deepEqual(body.source({ instrument: "CW8", source: "euronext:PAR", code: " FR0000000001 " }), { instrument: "CW8", venue: "euronext", symbol: "PAR.FR0000000001" });
    assert.deepEqual(body.source({ instrument: "BTC", source: "binance" }), { instrument: "BTC", venue: "binance", symbol: "" });
    assert.deepEqual(body.source({ instrument: "AAPL", source: "stooq", code: "AAPL", currency: "usd" }), { instrument: "AAPL", venue: "stooq", symbol: "AAPL.US", currency: "USD" });
    assert.deepEqual(body.source({ instrument: "BTC", source: "none", code: "x" }), { instrument: "BTC", venue: null });
    const found = { instrument: "BTC", ref: "binance:BTC/EUR", price: 50000.5, currency: "EUR", price_source: "Binance", price_date: "2026-06-30", reason: null };
    assert.match(doneText("source-set", found), /^✓ BTC : 50\s000,5 EUR \(Binance, 2026-06-30\)/);
    assert.match(doneText("source-set", { ...found, price: null, reason: "down" }), /pas de cours pour l'instant \(down\)/);
    assert.match(doneText("source-set", { instrument: "BTC", ref: null }), /à la main/);
  });

  it("offers each income record, goal and loan to remove, the record carried as JSON", () => {
    const p = spec.panels as Record<string, { schema: { properties: Record<string, { enum?: string[]; type?: string }> }; ui: { elements: { options: { labels: Record<string, string> } }[] } }>;
    const records = p.incomeRemove?.schema.properties.record?.enum ?? [];
    assert.deepEqual(records.map((r) => JSON.parse(r).date), ["2026-03-20", "2026-03-05"]);
    assert.equal(p.incomeRemove?.ui.elements[0]?.options.labels[records[1] ?? ""], "2026-03-05 · SCI · Loyers · 1000 EUR · Loyer");
    assert.deepEqual(p.goalRemove?.schema.properties.id?.enum, ["g1"]);
    assert.deepEqual(p.loanRemove?.schema.properties.id?.enum, ["l1"]);
    const empty = pageSpec({ accounts: ACCOUNTS }).panels as typeof p;
    assert.equal(empty.goalRemove?.schema.properties.id?.type, "string");
  });

  it("starts with one form when nothing was entered yet, then posts the owner and the first account", async () => {
    const start = pageSpec({ accounts: { verb: "accounts", from: null, entities: [], accounts: [] } });
    assert.deepEqual(start.tabs.map((t: { id: string }) => t.id), ["bilan"]);
    assert.deepEqual(Object.keys(start.panels), ["start"]);
    const { fetch, calls } = api();
    const sent = await runtime({ fetch }).call(start.panels.start.submit.verb, { owner: " Zoé ", label: "Livret ", kind: "bank", currency: "eur" });
    assert.ok(sent.ok);
    assert.deepEqual(calls[0], { url: "/api/account-add", method: "POST", body: { owner: "Zoé", label: "Livret", kind: "bank", currency: "EUR" } });
    assert.deepEqual(body.account({ entity_id: "alex", label: "PEA", kind: "pea" }), { entity_id: "alex", label: "PEA", kind: "pea" });
  });

  it("says when the engine could not be read, and keeps its panels", () => {
    const broken = pageSpec(null, { problem: "missing file group.yaml" });
    assert.equal(broken.tabs[0]?.panels[0], "setup");
    assert.match((broken.panels as Record<string, { text: string }>).setup?.text ?? "", /missing file group\.yaml/);
    const p = broken.panels as Record<string, { schema: { properties: Record<string, { type?: string }> } }>;
    assert.equal(p.entry?.schema.properties.account_id?.type, "string");
  });
});

describe("the runtime's reads", () => {
  it("says that the figures are incomplete, and names each line left out before the prices used", () => {
    const partial = { ...SUMMARY, complete: false, unpriced: [{ name: "BTC", reason: "binance:BTC/EUR: no answer" }],
      rates: { USD: { rate: 0.8, source: "BCE", date: "2026-06-29" }, SEK: { rate: 0.1, source: "fx.yaml", date: null } }, provenance: { CW8: { source: "Euronext", date: "2026-06-29" } } };
    assert.deepEqual(shape.stats(partial, HISTORY).slice(0, 3).map((s: { label: string }) => s.label), ["Patrimoine net (incomplet)", "Actifs bruts (incomplet)", "Passifs (incomplet)"]);
    assert.equal(shape.stats(partial, HISTORY)[4].value, "BTC");
    assert.equal(shape.stats(SUMMARY, HISTORY).length, 4);
    assert.equal(shape.stats(SUMMARY, HISTORY)[0].label, "Patrimoine net");
    assert.deepEqual(shape.prices(partial).map((r: { quoi: string; etat: string; date: string | null }) => [r.quoi, r.etat, r.date]),
      [["BTC", "Absent", null], ["1 USD en euros", "Taux", "2026-06-29"], ["1 SEK en euros", "Taux", "non datée"], ["CW8", "Cours", "2026-06-29"]]);
    assert.deepEqual(shape.prices(SUMMARY), []);
    assert.match(shape.goals({ ...GOALS, complete: false })[0].objectif, /bilan incomplet/);
    const savings = { problem: null, averaged: ["2026-11"], average_net_eur: 400, average_expenses_eur: 1600,
      months: [{ month: "2026-12", income: 10, expenses: 5, net: 5, complete: false }, { month: "2026-11", income: 2000, expenses: 1600, net: 400, complete: true }] };
    assert.equal(shape.goals({ ...GOALS, savings })[0].epargne, 400);
    assert.deepEqual(shape.savings({ savings }).map((r: { mois: string; epargne: number }) => [r.mois, r.epargne]), [["Moyenne de 1 mois", 400], ["2026-12 (incomplet)", 5], ["2026-11", 400]]);
    assert.deepEqual(shape.savings({ savings: null }), []);
    assert.match(shape.savings({ savings: { problem: "invalid" } })[0].mois, /illisible/);
  });

  it("give each panel its rows from the API's answers, one request per engine verb", async () => {
    const { fetch, calls } = api();
    const rt = runtime({ fetch });
    const stats = await rt.call("bilan-stats");
    assert.ok(stats.ok);
    assert.equal(stats.out[0].value, 151000);
    assert.deepEqual(stats.out[0].trend, [150000, 151000]);
    assert.equal(stats.out[3].unit, "instantané");
    const classes = await rt.call("bilan-classes");
    assert.deepEqual(classes.out, [{ classe: "Liquidités", eur: 20000 }, { classe: "Immobilier", eur: 180000 }]);
    // summary and history were asked once, shared by the two panels
    assert.deepEqual(calls.map((c) => c.url), ["/api/summary", "/api/history"]);
  });

  it("shape every view", async () => {
    const rt = runtime({ fetch: api().fetch });
    const out = async (verb: string) => {
      const r = await rt.call(verb);
      assert.ok(r.ok, `${verb}: ${r.err}`);
      return r.out;
    };
    assert.equal((await out("bilan-history")).length, 6);
    assert.deepEqual((await out("bilan-split"))[0], { axe: "Classe d'actif", poste: "Liquidités", eur: 20000, part: 8.3 });
    assert.deepEqual(await out("bilan-entities"), [{ entite: "Alex", eur: 151000 }]);
    assert.deepEqual(await out("bilan-drift"), [{ classe: "Liquidités", actuel: 8.3, cible: 10, ecart_pp: -1.7, ecart_eur: 4100 }]);
    assert.deepEqual((await out("comptes-accounts"))[1], { entite: "SCI", compte: "Appartement", type: "Immobilier", lignes: 1, eur: 300000 });
    assert.equal((await out("comptes-lines")).length, 2);
    assert.deepEqual(await out("immo-properties"), [{ bien: "APPT_A", compte: "Appartement", entite: "SCI", eur: 300000, date_prix: "2026-03-31", source: "manuel" }]);
    const loans = await out("immo-loans");
    assert.equal(loans[0].entite, "SCI");
    assert.equal(loans[0].taux, 3.5);
    assert.deepEqual((await out("immo-curve")).map((r: { restant: number }) => r.restant), [1200, 1101.6, 1002.9]);
    assert.deepEqual(await out("revenus-bars"), [{ mois: "2026-03", type: "Dividendes", eur: 45 }, { mois: "2026-03", type: "Loyers", eur: 600 }]);
    assert.deepEqual(await out("revenus-months"), [{ mois: "2026-03", total: 645, dividend: 45, rent: 600, interest: null, other: null }]);
    const goals = await out("objectifs-list");
    assert.equal(goals[0].taux_mensuel, 2.378);
    assert.equal(goals[0].atteint, false);
  });

  it("say the engine's failure, and ask again once it failed", async () => {
    const { fetch, calls } = api({ summary: [502, "patrimoine api summary: missing file group.yaml"] });
    const rt = runtime({ fetch });
    assert.deepEqual(await rt.call("bilan-entities"), { ok: false, err: "patrimoine api summary: missing file group.yaml" });
    await rt.call("bilan-entities");
    assert.equal(calls.filter((c) => c.url === "/api/summary").length, 2);
    assert.deepEqual(await rt.call("trade"), { ok: false, err: "verbe inconnu : trade" });
  });
});

describe("the reserve, the retirement and the tax return", () => {
  const rt = runtime({ fetch: api().fetch });
  const out = async (verb: string) => (await rt.call(verb)).out as { sujet: string; valeur: string; quoi: string }[];

  it("say the engine's figures in words, and what is still to enter", async () => {
    const reserve = await out("perso-reserve");
    assert.equal(reserve.find((r) => r.sujet === "Mois couverts")?.valeur, "10");
    assert.match(reserve.at(-1)?.valeur ?? "", /^il manque 4\s000 €$/);
    const blank = { ...PERSONAL.reserve, cash_eur: null, as_of: null, monthly_expenses_eur: null, months_covered: null, target_eur: null, gap_eur: null };
    assert.equal(shape.reserve({ reserve: blank }).length, 3);
    assert.match(shape.reserve({ reserve: { ...PERSONAL.reserve, gap_eur: -500 } }).at(-1).valeur, /^atteinte, 500 € au-delà$/);
    const retirement = await out("perso-retraite");
    assert.equal(retirement[0]?.valeur, "64 ans, le 10/05/2054");
    assert.equal(retirement.at(-1)?.valeur, "149 trimestres");
    assert.match(shape.retirement({ retirement: { known: false, reason: "no-birth-date" } })[0].valeur, /date de naissance/);
  });

  it("name each income's box and explain every check the engine gives", async () => {
    assert.deepEqual(await out("perso-revenus"), [{ type: "Dividendes", eur: 45, case: "2DC" }, { type: "Autres", eur: 5, case: "selon le cas" }]);
    const checks = await out("perso-declaration");
    assert.equal(checks.length, 6);
    assert.ok(checks.every((c) => c.quoi.length > 20));
  });

  it("fill the forms with what is kept, and clear a field left empty", () => {
    const p = pageSpec({ accounts: ACCOUNTS, personal: PERSONAL }).panels as Record<string, { value?: Record<string, unknown> }>;
    assert.deepEqual(p.reserveEntry?.value, { expenses: 2000, months: 12 });
    assert.deepEqual(p.retirementEntry?.value, { birth_date: "1990-05-10", quarters: 40 });
    assert.deepEqual(body.reserve({ expenses: "1800,5", months: "" }), { monthly_expenses_eur: 1800.5, reserve_months: null });
    assert.deepEqual(body.retirement({ birth_date: "1990-05-10" }), { birth_date: "1990-05-10", quarters: null, quarters_on: null });
  });
});

describe("the crypto sales", () => {
  it("show each sale by the form's lines and each year with its box", async () => {
    const rt = runtime({ fetch: api().fetch });
    const sales = (await rt.call("perso-cryptos-ventes")).out as Record<string, unknown>[];
    assert.deepEqual(sales, [{ date: "2026-03-01", portefeuille: 1200, prix: 450, frais: 0, paye: 1000, deja: 0, gain: 75, note: "" }]);
    const years = (await rt.call("perso-cryptos-annees")).out as { case: string }[];
    assert.equal(years[0]?.case, "3AN");
    assert.match(years[1]?.case ?? "", /foyer/);
    assert.match(shape.cryptoSales({ sales: [{ ...CRYPTO.sales[0], no_purchase: true }] })[0].note, /Aucun achat/);
  });

  it("post a purchase and a sale to the same engine verb, and name what can be removed", () => {
    assert.deepEqual(body.cryptoPurchase({ date: "2026-01-01", amount: "1000,5" }), { kind: "purchase", date: "2026-01-01", amount_eur: 1000.5 });
    assert.deepEqual(body.cryptoSale({ date: "2026-03-01", price: 450, portfolio: 1200, label: "x" }),
      { kind: "sale", date: "2026-03-01", amount_eur: 450, fees_eur: 0, portfolio_eur: 1200, label: "x" });
    const p = pageSpec({ accounts: ACCOUNTS, crypto: CRYPTO }).panels as Record<string, { schema?: { properties: Record<string, { enum?: string[] }> } }>;
    assert.deepEqual(p.cryptoRemove?.schema?.properties.id?.enum, ["sale_2026_03_01", "purchase_2026_01_01"]);
  });
});

describe("the runtime's writes", () => {
  it("post each form's body to its engine verb, then forget what was read and tell the page", async () => {
    const { fetch, calls } = api();
    const writes: string[] = [];
    const rt = runtime({ fetch, onWrite: (verb: string) => void writes.push(verb) });
    await rt.call("bilan-entities");
    const r = await rt.call("account-line", { date: "2026-06-30", account_id: "alex_bank", instrument: " EUR ", quantity: 5000, asset_class: "cash", price: 1, currency: "eur" });
    assert.ok(r.ok);
    assert.deepEqual(calls[1], { url: "/api/snapshot-add", method: "POST", body: { date: "2026-06-30", merge: true,
      lines: [{ account_id: "alex_bank", instrument: "EUR", quantity: 5000, asset_class: "cash", price: 1, currency: "EUR" }] } });
    assert.deepEqual(writes, ["account-line"]);
    await rt.call("bilan-entities");
    assert.equal(calls.filter((c) => c.url === "/api/summary").length, 2);
  });

  it("build the engine's bodies: a property at quantity 1, a rate in percent as a fraction", () => {
    assert.deepEqual(body.propertyValue({ date: "2026-06-30", account_id: "sci_immo", instrument: "APPT_A", value: 310000 }),
      { date: "2026-06-30", merge: true, lines: [{ account_id: "sci_immo", instrument: "APPT_A", quantity: 1, asset_class: "real_estate", price: 310000 }] });
    assert.equal(body.loan({ id: "l1", entity_id: "sci", label: "Prêt", principal: 1200, rate_pct: 3.5, months: 12, start: "2026-01-01" }).annual_rate, 0.035);
    assert.deepEqual(body.income({ date: "2026-03-05", entity_id: "sci", kind: "rent", amount: "1000,5", label: " Loyer " }),
      { date: "2026-03-05", entity_id: "sci", kind: "rent", amount: 1000.5, label: "Loyer" });
    assert.deepEqual(body.goal({ id: "g1", label: "Cible", target: 200000, by: "2027-06-30" }), { id: "g1", label: "Cible", target_net_worth_eur: 200000, by: "2027-06-30" });
    assert.equal(body.accountLine({ account_id: "a", instrument: "X", quantity: 0, asset_class: "equity" }).lines[0]?.price, undefined);
    // no cost typed: not sent, so the engine keeps the line's own
    assert.ok(!("cost_basis" in (body.accountLine({ account_id: "a", instrument: "X", quantity: 1, asset_class: "equity" }).lines[0] ?? {})));
    assert.equal(body.accountLine({ account_id: "a", instrument: "X", quantity: 1, asset_class: "equity", cost: "820,5" }).lines[0]?.cost_basis, 820.5);
  });

  it("ask before a removal, send nothing when the owner says no, and post what was chosen when yes", async () => {
    const { fetch, calls } = api();
    const asked: string[] = [];
    let answer = false;
    const rt = runtime({ fetch, confirm: (m: string) => (asked.push(m), answer) });
    const record = JSON.stringify(INCOME.records[0]);
    assert.deepEqual(await rt.call("income-remove", { record }), { ok: false, err: "Annulé : rien n'a été supprimé." });
    assert.equal(calls.length, 0);
    assert.match(asked[0] ?? "", /^Supprimer le revenu du 2026-03-05 \(Loyers, 1000 EUR\)/);
    answer = true;
    assert.ok((await rt.call("income-remove", { record })).ok);
    assert.deepEqual(calls[0], { url: "/api/income-remove", method: "POST", body: INCOME.records[0] });
    await rt.call("loan-remove", { id: "l1" });
    await rt.call("goal-remove", { id: "g1" });
    assert.deepEqual(calls.slice(1).map((c) => [c.url, c.body]), [["/api/loan-remove", { id: "l1" }], ["/api/goal-remove", { id: "g1" }]]);
    assert.match(asked[2] ?? "", /prêt « l1 »/);
    // a write that removes nothing asks nothing
    await rt.call("goal-set", { id: "g2", label: "x", target: 1, by: "2030-01-01" });
    assert.equal(asked.length, 4);
  });

  it("list the income records entered, newest first", async () => {
    const r = await runtime({ fetch: api().fetch }).call("revenus-records");
    assert.deepEqual(r.out, [
      { date: "2026-03-20", entite: "Alex", type: "Dividendes", montant: 45, devise: "EUR", libelle: "" },
      { date: "2026-03-05", entite: "SCI", type: "Loyers", montant: 1000, devise: "EUR", libelle: "Loyer" },
    ]);
  });

  it("say who collects the prices, and why Patrimoine took over", async () => {
    const { fetch, calls } = api();
    const rt = runtime({ fetch });
    assert.deepEqual((await rt.call("comptes-collect")).out, [
      { sujet: "Collecte", etat: "Aqueduc, sinon Patrimoine" }, { sujet: "Fichier d'Aqueduc", etat: "écrit le 2026-06-30 à 20:00 UTC" },
      { sujet: "Cours pris à Aqueduc", etat: "AAPL" }, { sujet: "Cours pris par Patrimoine", etat: "BTC" },
    ]);
    const silent = shape.collect({ mode: "delegated", by_etl: [], by_app: ["AAPL"], etl: { used: false, why: "stale" } });
    assert.equal(silent[1].etat, "le fichier de l'ETL est trop ancien");
    assert.deepEqual(shape.collect({ mode: "own", by_etl: [], by_app: [] }).map((r: { etat: string }) => r.etat), ["Patrimoine", "aucun"]);
    await rt.call("collect-set", { mode: "own" });
    assert.deepEqual(calls.at(-1), { url: "/api/collect-set", method: "POST", body: { mode: "own" } });
    const form = (docs: unknown) => (pageSpec(docs).panels as Record<string, { value: { mode: string } }>).collectEntry?.value.mode;
    assert.deepEqual([form({ collect: COLLECT }), form(null)], ["delegated", "own"]);
  });

  it("say a refused write in the form's own words", async () => {
    const rt = runtime({ fetch: api({ "goal-set": [502, "patrimoine api goal-set: by: Input should be a valid date"] }).fetch });
    assert.deepEqual(await rt.call("goal-set", { id: "g", label: "x", target: 1, by: "x" }), { ok: false, err: "patrimoine api goal-set: by: Input should be a valid date" });
  });

  it("knows the French labels of the engine's codes", () => {
    assert.equal(LABELS.asset_class.real_estate, "Immobilier");
    assert.deepEqual(shape.loans({ loans: [] }, {}), []);
  });
});
