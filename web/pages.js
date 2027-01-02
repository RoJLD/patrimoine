// Patrimoine's pages (wi-patrimoine-pages; spec-patrimoine-app-v1 §2, §4): one hubui.page/v1 document (the hub
// kit's declarative page, ui/page.js) with five tabs, Bilan, Comptes, Immobilier, Revenus et objectifs, Réserve, retraite, impôts, and the
// runtime its panels call (rt.call(verb, args)). Each of the runtime's verbs reads or writes the app's API
// (/api/<engine verb>) and reshapes the engine's answer into the rows a panel draws: labels in French, a weight as a
// percentage, a long table for a chart. No figure is computed here: every amount is the engine's.
// A plain ES module with no DOM, so Node's test runner tests it (tests/web/pages.spec.ts) and the page imports it.

export const LABELS = {
  asset_class: { crypto: "Crypto", equity: "Actions", cash: "Liquidités", real_estate: "Immobilier", other: "Autre" },
  liquidity: { liquid: "Liquide", illiquid: "Illiquide" },
  account_kind: { cto: "CTO", pea: "PEA", crypto_wallet: "Portefeuille crypto", bank: "Banque", real_estate: "Immobilier", loan: "Prêt" },
  income_kind: { dividend: "Dividendes", rent: "Loyers", interest: "Intérêts", other: "Autres" },
  // where a price is read: the reference's own start (venue, and the city for Euronext)
  source: {
    binance: "Crypto (Binance)", "euronext:PAR": "Paris (Euronext)", "euronext:AMS": "Amsterdam (Euronext)",
    "euronext:BRU": "Bruxelles (Euronext)", "euronext:LIS": "Lisbonne (Euronext)",
    stooq: "États-Unis (Stooq)", none: "Aucune (prix saisi)",
  },
  collect: { own: "Patrimoine", delegated: "Aqueduc, sinon Patrimoine" },
  // why the ETL's file is not used (the engine's words, the hub kit's feeds)
  collect_why: {
    "no-root": "aucun dossier commun déclaré (HUB_DATA)", missing: "l'ETL n'a rien déposé", stale: "le fichier de l'ETL est trop ancien",
    ahead: "le fichier de l'ETL est daté du futur", "newer-format": "le fichier de l'ETL est d'un format plus récent", invalid: "le fichier de l'ETL est illisible",
  },
  from: { snapshot: "instantané", "group.yaml": "positions du groupe, prix du jour" },
  // what the tax return calls for (the engine's checks): the forms of 2026, never what someone should do
  tax_check: {
    "bank-statement": ["Relevés des banques et courtiers", "L'imprimé fiscal unique (IFU) de chaque établissement fait foi : comparez-le aux totaux ci-dessus. Un dividende se déclare brut, avant prélèvement. Les intérêts d'un livret A ne se déclarent pas."],
    "securities-sold": ["Titres vendus dans l'année", "Gain net en case 3VG, perte nette en case 3VH. Formulaire 2074 si l'établissement n'a pas tout calculé."],
    "pea-withdrawal": ["Retrait ou clôture d'un PEA", "Seulement s'il y en a eu dans l'année : le montant à reprendre est sur l'IFU."],
    "crypto-sold": ["Cryptos vendues contre des euros, ou dépensées", "Formulaire 2086, puis case 3AN (gain) ou 3BN (perte). Exonéré si toutes les ventes de l'année font 305 € au plus. Un échange entre cryptos ne compte pas."],
    "accounts-abroad": ["Comptes ouverts, utilisés ou clos à l'étranger", "Un formulaire 3916-3916 bis par compte, plateforme crypto comprise, même sans aucune vente. Patrimoine ne sait pas lesquels sont à l'étranger."],
    rents: ["Loyers reçus en nom propre", "Revenus fonciers pour un logement vide ; un logement meublé suit un autre régime."],
  },
};

// The accounts the forms add (a loan has a form of its own).
const ACCOUNT_KINDS = ["bank", "pea", "cto", "crypto_wallet", "real_estate"];
const INCOME_KINDS = ["dividend", "rent", "interest", "other"];
const EUR = { num: true, unit: "€", digits: 0 };
const euros = (v) => `${v.toLocaleString("fr-FR", { maximumFractionDigits: 0 })} €`;
const fr = (v) => v.toLocaleString("fr-FR", { maximumFractionDigits: 1 });
const day = (iso) => iso.split("-").reverse().join("/");
const PCT = { num: true, unit: "%", digits: 1 };

function label(map, key) {
  return map[key] === undefined ? String(key) : map[key];
}

function pct(weight) {
  return typeof weight === "number" ? Math.round(weight * 1000) / 10 : null;
}

// ---------------------------------------------------------------- the rows each panel draws (engine JSON in, rows out)

export const shape = {
  // Bilan: the net worth, the assets and the liabilities at the latest snapshot, the curve as the stat's trend.
  stats(summary, history) {
    const trend = (history.points || []).map((p) => p.net_worth_eur);
    const lacking = (summary.unpriced || []).map((u) => u.name);
    const part = (text) => (lacking.length ? `${text} (incomplet)` : text);
    return [
      { label: part("Patrimoine net"), value: summary.net_worth_eur, unit: "€", trend, trendLabel: "Patrimoine net, instantané par instantané" },
      { label: part("Actifs bruts"), value: summary.gross_assets_eur, unit: "€" },
      { label: part("Passifs"), value: summary.liabilities_eur, unit: "€", good: "down" },
      { label: "Arrêté au", value: summary.as_of || "—", unit: label(LABELS.from, summary.from) },
      ...(lacking.length ? [{ label: "Non compté, faute de cours ou de taux", value: lacking.join(", ") }] : []),
    ];
  },
  // The curve: one row per snapshot and series (net, assets, liabilities), never re-priced.
  history(history) {
    const rows = [];
    for (const p of history.points || []) {
      rows.push({ date: p.date, serie: "Net", eur: p.net_worth_eur });
      rows.push({ date: p.date, serie: "Actifs", eur: p.gross_assets_eur });
      rows.push({ date: p.date, serie: "Passifs", eur: p.liabilities_eur });
    }
    return rows;
  },
  // Each price and rate the figures rest on, with its source and its day. « Absent » sorts first: it is not counted.
  prices(summary) {
    return [
      ...(summary.unpriced || []).map((u) => ({ quoi: u.name, etat: "Absent", source: u.reason, date: null, taux: null })),
      ...Object.entries(summary.rates || {}).map(([cur, r]) => ({ quoi: `1 ${cur} en euros`, etat: "Taux", source: r.source, date: r.date || "non datée", taux: r.rate })),
      ...Object.entries(summary.provenance || {}).map(([k, p]) => ({ quoi: k, etat: "Cours", source: p.source, date: p.date, taux: null })),
    ];
  },
  byClass(summary) {
    return Object.entries(summary.by_asset_class || {}).map(([k, v]) => ({ classe: label(LABELS.asset_class, k), eur: v }));
  },
  // The split on three axes, one table with a filter by axis: the engine's amounts and weights.
  split(allocation, summary) {
    const w = allocation.weights || {};
    const rows = [];
    const axes = [
      ["Classe d'actif", summary.by_asset_class, w.by_asset_class, LABELS.asset_class],
      ["Devise", summary.by_currency, w.by_currency, {}],
      ["Liquidité", summary.by_liquidity, w.by_liquidity, LABELS.liquidity],
    ];
    for (const [axis, amounts, weights, names] of axes) {
      for (const [k, v] of Object.entries(amounts || {})) rows.push({ axe: axis, poste: label(names, k), eur: v, part: pct((weights || {})[k]) });
    }
    return rows;
  },
  entities(summary) {
    return (summary.by_entity || []).map((e) => ({ entite: e.name, eur: e.net_eur }));
  },
  drift(allocation) {
    return (allocation.drift || []).map((d) => ({
      classe: label(LABELS.asset_class, d.asset_class),
      actuel: pct(d.actual_weight),
      cible: pct(d.target_weight),
      ecart_pp: d.drift_pp,
      ecart_eur: d.gap_eur,
    }));
  },
  // The latent tax: its total, then each rate and what it bears on, what was assumed, and the lines it leaves out.
  tax(doc) {
    const total = { quoi: "Total", gain: null, taux: null, impot: doc.latent_tax_eur, note: `Patrimoine net après cet impôt : ${Math.round(doc.after_tax_net_worth_eur).toLocaleString("fr-FR")} €` };
    const rows = (doc.lines || []).filter((l) => l.rate > 0).map((l) => ({
      quoi: l.account ? `PEA : ${l.label}` : `${label(LABELS.asset_class, l.asset_class)}${l.regime === "IS" ? " (société)" : ""}`,
      gain: l.gain_eur, taux: Math.round(l.rate * 1000) / 10, impot: l.tax_eur,
      note: [l.basis ? l.basis.text : "taux que vous avez fixé", ...l.notes].join(" ; "),
    }));
    const unknown = (doc.unknown_cost_basis || []).map((name) => ({ quoi: name, gain: null, taux: null, impot: null, note: "prix de revient non saisi : non compté" }));
    return rows.length || unknown.length ? [total, ...rows, ...unknown] : [];
  },
  // Comptes: one row per account, then one per line, at the latest snapshot's frozen prices.
  accounts(doc) {
    return (doc.accounts || []).map((a) => ({
      entite: a.entity_name,
      compte: a.label,
      type: label(LABELS.account_kind, a.kind),
      lignes: a.lines.length,
      eur: a.value_eur,
    }));
  },
  lines(doc) {
    const rows = [];
    for (const a of doc.accounts || []) {
      for (const l of a.lines) {
        rows.push({
          compte: a.label,
          instrument: l.instrument,
          quantite: l.quantity,
          classe: label(LABELS.asset_class, l.asset_class),
          prix: l.price,
          devise: l.currency,
          source: l.price_source,
          date_prix: l.price_date,
          eur: l.value_eur,
          revient: l.cost_basis === undefined ? null : l.cost_basis,
        });
      }
    }
    return rows;
  },
  // Who collects the prices, and what the ETL holds: said even when Patrimoine took over, or its silence goes unseen.
  collect(doc) {
    const rows = [{ sujet: "Collecte", etat: label(LABELS.collect, doc.mode) }];
    if (doc.mode === "delegated") {
      const etl = doc.etl || {};
      rows.push({ sujet: "Fichier d'Aqueduc", etat: etl.used ? `écrit le ${String(etl.written_at).slice(0, 10)} à ${String(etl.written_at).slice(11, 16)} UTC` : label(LABELS.collect_why, etl.why) });
      rows.push({ sujet: "Cours pris à Aqueduc", etat: (doc.by_etl || []).join(", ") || "aucun" });
    }
    rows.push({ sujet: "Cours pris par Patrimoine", etat: (doc.by_app || []).join(", ") || "aucun" });
    return rows;
  },
  // Each instrument's price source, the ones without any first (« Aucune »).
  sources(doc) {
    return (doc.instruments || []).map((i) => {
      const [venue, symbol] = i.ref ? i.ref.split(":") : ["none", ""];
      const [city, isin] = venue === "euronext" ? symbol.split(".") : ["", symbol];
      return { source: label(LABELS.source, city ? `${venue}:${city}` : venue), instrument: i.name, classe: i.asset_class ? label(LABELS.asset_class, i.asset_class) : "plus détenu", code: isin };
    });
  },
  // Immobilier: the real-estate lines (a property's value with its date), then the loans.
  properties(doc) {
    const rows = [];
    for (const a of doc.accounts || []) {
      for (const l of a.lines) {
        if (l.asset_class !== "real_estate") continue;
        rows.push({ bien: l.instrument, compte: a.label, entite: a.entity_name, eur: l.value_eur, date_prix: l.price_date, source: l.price_source });
      }
    }
    return rows;
  },
  loans(doc, names) {
    return (doc.loans || []).map((l) => ({
      pret: l.label,
      entite: label(names || {}, l.entity_id),
      capital: l.principal,
      taux: Math.round(l.annual_rate * 100000) / 1000,
      mois: l.months,
      mensualite: l.payment,
      payees: l.payments_made,
      restant: l.remaining,
      fin: l.end,
    }));
  },
  // The principal left after each payment, one series per loan: the schedule the engine computed.
  loanCurve(doc) {
    const rows = [];
    for (const l of doc.loans || []) {
      rows.push({ date: l.start, pret: l.label, restant: l.principal });
      for (const s of l.schedule || []) rows.push({ date: s.date, pret: l.label, restant: s.remaining });
    }
    return rows;
  },
  // Revenus: by month and kind (the chart), and one row per month (the table), attributable to the root.
  incomeBars(doc) {
    const rows = [];
    for (const m of doc.months || []) {
      for (const k of INCOME_KINDS) if (m.by_kind[k] !== undefined) rows.push({ mois: m.month, type: LABELS.income_kind[k], eur: m.by_kind[k] });
    }
    return rows;
  },
  incomeMonths(doc) {
    return (doc.months || []).map((m) => {
      const row = { mois: m.month, total: m.total_eur };
      for (const k of INCOME_KINDS) row[k] = m.by_kind[k] === undefined ? null : m.by_kind[k];
      return row;
    });
  },
  // Every income record as entered, newest first (the page names one to remove).
  incomeRecords(doc, names) {
    return (doc.records || []).map((r) => ({
      date: r.date,
      entite: label(names || {}, r.entity_id),
      type: label(LABELS.income_kind, r.kind),
      montant: r.amount,
      devise: r.currency || "EUR",
      libelle: r.label || "",
    })).reverse();
  },
  // What the budget app says of each month, newest first; nothing when it is not there.
  savings(doc) {
    const s = doc.savings;
    if (!s) return [];
    if (s.problem) return [{ mois: s.problem === "newer-format" ? "Fichier de Budget d'un format plus récent que cette app" : "Fichier de Budget illisible" }];
    const mean = s.averaged.length ? [{ mois: `Moyenne de ${s.averaged.length} mois`, depenses: s.average_expenses_eur, epargne: s.average_net_eur }] : [];
    return [...mean, ...s.months.map((m) => ({ mois: m.complete ? m.month : `${m.month} (incomplet)`, entrees: m.income, depenses: m.expenses, epargne: m.net }))];
  },
  goals(doc) {
    return (doc.goals || []).map((g) => ({
      objectif: doc.complete === false ? `${g.label} (bilan incomplet)` : g.label,
      cible: g.target_net_worth_eur,
      echeance: g.by,
      net: g.net_worth_eur,
      ecart: g.gap_eur,
      mois: g.months_left,
      atteint: g.reached,
      par_mois: g.monthly_amount_eur,
      epargne: doc.savings ? doc.savings.average_net_eur : null,
      taux_mensuel: g.monthly_rate === null || g.monthly_rate === undefined ? null : Math.round(g.monthly_rate * 100000) / 1000,
    }));
  },
  // Réserve: the cash at hand in months of expenses, and the gap to the number of months the owner chose.
  reserve(doc) {
    const r = doc.reserve;
    const rows = [{ sujet: "Comptes comptés", valeur: r.accounts.join(", ") || "aucun compte bancaire à votre nom" }];
    rows.push({ sujet: "Liquidités sur ces comptes", valeur: r.cash_eur === null ? "à saisir dans l'onglet Comptes" : `${euros(r.cash_eur)} au ${day(r.as_of)}` });
    rows.push({ sujet: "Dépenses d'un mois", valeur: r.monthly_expenses_eur === null ? "à saisir ci-dessous" : euros(r.monthly_expenses_eur) });
    if (r.months_covered !== null) rows.push({ sujet: "Mois couverts", valeur: fr(r.months_covered) });
    if (r.target_eur !== null) rows.push({ sujet: "Votre cible", valeur: `${fr(r.target_months)} mois, soit ${euros(r.target_eur)}` });
    if (r.gap_eur !== null) rows.push({ sujet: "Écart à la cible", valeur: r.gap_eur > 0 ? `il manque ${euros(r.gap_eur)}` : `atteinte, ${euros(-r.gap_eur)} au-delà` });
    return rows;
  },
  // Retraite: the legal age, the quarters asked and left. Dates by today's rules, never an amount.
  retirement(doc) {
    const r = doc.retirement;
    if (!r.known) return [{ sujet: "Âge légal", valeur: r.reason === "no-birth-date" ? "saisissez votre date de naissance ci-dessous" : "génération non couverte ici (né avant septembre 1961)" }];
    const age = `${r.legal_age.years} ans${r.legal_age.months ? ` et ${r.legal_age.months} mois` : ""}`;
    const rows = [
      { sujet: "Âge légal", valeur: `${age}, le ${day(r.legal_on)}` },
      { sujet: "Taux plein sans condition de trimestres", valeur: `${r.full_rate_age} ans, le ${day(r.full_rate_on)}` },
      { sujet: "Trimestres demandés", valeur: String(r.quarters_asked) },
    ];
    if (r.quarters === null) rows.push({ sujet: "Trimestres validés", valeur: "à saisir ci-dessous" });
    else rows.push({ sujet: "Trimestres validés", valeur: `${r.quarters} au ${day(r.quarters_on)}, il en reste ${r.quarters_left}` },
      { sujet: "À l'âge légal, avec quatre trimestres par an", valeur: `${r.quarters_at_legal} trimestres` });
    return rows;
  },
  // Impôts: the income entered for the year with its box, then what to look for, account by account.
  taxIncome(doc) {
    return doc.tax_return.income.map((i) => ({ type: label(LABELS.income_kind, i.kind), eur: i.total_eur, case: i.box || "selon le cas" }));
  },
  taxChecks(doc) {
    return doc.tax_return.checks.map((c) => {
      const [sujet, quoi] = LABELS.tax_check[c.id] || [c.id, ""];
      return { sujet, quoi, comptes: c.accounts.join(", ") };
    });
  },
};

// ---------------------------------------------------------------- the bodies each form posts (form data in, engine body out)

function money(v) {
  return typeof v === "number" ? v : Number(String(v).replace(",", "."));
}

function orNull(v, read = (x) => x) {
  return v === undefined || v === null || v === "" ? null : read(v);
}

export const body = {
  // An account's line, merged into the snapshot of its date (its own, else the latest before it): the other lines
  // keep their frozen prices. No price: the engine prices it (the manual prices, else the mapped live source).
  accountLine(d) {
    const line = { account_id: d.account_id, instrument: String(d.instrument).trim(), quantity: money(d.quantity), asset_class: d.asset_class };
    if (d.price !== undefined && d.price !== null && d.price !== "") line.price = money(d.price);
    if (d.currency) line.currency = String(d.currency).toUpperCase();
    if (d.cost !== undefined && d.cost !== null && d.cost !== "") line.cost_basis = money(d.cost);
    return { ...(d.date ? { date: d.date } : {}), merge: true, lines: [line] };
  },
  // An account: its owner's name for the first one, its entity's id for the next ones. The engine gives the ids.
  account(d) {
    const out = { label: String(d.label).trim(), kind: d.kind };
    if (d.owner !== undefined) out.owner = String(d.owner).trim();
    if (d.entity_id) out.entity_id = d.entity_id;
    if (d.currency) out.currency = String(d.currency).toUpperCase();
    return out;
  },
  // A PEA's opening day and what was paid in: an empty field keeps what is there.
  pea(d) {
    const out = { id: d.id };
    if (d.opened) out.opened = d.opened;
    if (d.contributions !== undefined && d.contributions !== null && d.contributions !== "") out.contributions = money(d.contributions);
    return out;
  },
  // A property's value on a date: a real-estate line of quantity 1 priced at that value.
  propertyValue(d) {
    const line = { account_id: d.account_id, instrument: String(d.instrument).trim(), quantity: 1, asset_class: "real_estate", price: money(d.value) };
    if (d.currency) line.currency = String(d.currency).toUpperCase();
    return { ...(d.date ? { date: d.date } : {}), merge: true, lines: [line] };
  },
  // A loan: its rate entered in percent, stored as a fraction (3.5 % is 0.035).
  loan(d) {
    const out = {
      id: String(d.id).trim(), entity_id: d.entity_id, label: String(d.label).trim(), principal: money(d.principal),
      annual_rate: Math.round(money(d.rate_pct) * 1000) / 100000, months: d.months, start: d.start,
    };
    if (d.currency) out.currency = String(d.currency).toUpperCase();
    return out;
  },
  income(d) {
    const out = { date: d.date, entity_id: d.entity_id, kind: d.kind, amount: money(d.amount) };
    if (d.currency) out.currency = String(d.currency).toUpperCase();
    if (d.label) out.label = String(d.label).trim();
    return out;
  },
  // The lines kept from a file (web/import.js), merged into a day's snapshot as the ones typed by hand are.
  importLines(d) {
    return { date: d.date, merge: true, lines: d.lines };
  },
  goal(d) {
    return { id: String(d.id).trim(), label: String(d.label).trim(), target_net_worth_eur: money(d.target), by: d.by };
  },
  collect(d) {
    return { mode: d.mode };
  },
  // The form is filled with what is kept, so a field left empty is one the owner emptied: null clears it.
  reserve(d) {
    return { monthly_expenses_eur: orNull(d.expenses, money), reserve_months: orNull(d.months, money) };
  },
  retirement(d) {
    return { birth_date: orNull(d.birth_date), quarters: orNull(d.quarters, money), quarters_on: orNull(d.quarters_on) };
  },
  // An instrument's source: the engine checks the code and completes it (BTC is asked as BTC/EUR).
  source(d) {
    if (d.source === "none") return { instrument: d.instrument, venue: null };
    const [venue, city] = d.source.split(":");
    const code = String(d.code || "").trim();
    const out = { instrument: d.instrument, venue, symbol: city ? `${city}.${code}` : venue === "stooq" && code && !code.includes(".") ? `${code}.US` : code };
    if (d.currency) out.currency = String(d.currency).toUpperCase();
    return out;
  },
  // A removal: the record itself (an income record has no id: the form's choice carries it as JSON), or an id.
  incomeRecord(d) {
    return JSON.parse(String(d.record));
  },
  byId(d) {
    return { id: String(d.id) };
  },
};

// What a write says once done: the prices a silent source left as they were, else a plain word.
export function doneText(verb, out) {
  if (verb.endsWith("-remove")) return "✓ Supprimé.";
  if (verb === "source-set") {
    if (!out.ref) return `✓ Enregistré : le prix de ${out.instrument} se saisit à la main.`;
    if (out.price === null) return `Enregistré, mais ${out.instrument} n'a pas de cours pour l'instant (${out.reason}). Vérifiez le code, ou réessayez plus tard.`;
    return `✓ ${out.instrument} : ${out.price.toLocaleString("fr-FR", { maximumFractionDigits: 6 })} ${out.currency} (${out.price_source}, ${out.price_date}). Pour l'appliquer au bilan : « Actualiser aux cours du jour ».`;
  }
  if (verb !== "prices-refresh") return "✓ Enregistré.";
  const kept = ((out && out.kept) || []).map((k) => k.name).join(", ");
  return kept ? `✓ Actualisé, sauf ${kept} : sans réponse de leur source, ces lignes gardent leur dernier cours et sa date.` : "✓ Actualisé.";
}

// What a removal asks before it runs (o.confirm, the page's window.confirm): the owner says yes, or nothing is sent.
const CONFIRM = {
  "income-remove": (d) => {
    const r = JSON.parse(String(d.record));
    return `Supprimer le revenu du ${r.date} (${label(LABELS.income_kind, r.kind)}, ${r.amount} ${r.currency || "EUR"}) ? Cette suppression est définitive.`;
  },
  "goal-remove": (d) => `Supprimer l'objectif « ${d.id} » ? Cette suppression est définitive.`,
  "loan-remove": (d) => `Supprimer le prêt « ${d.id} » ? Son capital restant dû ne sera plus compté dans les instantanés qui ne l'ont pas figé. Cette suppression est définitive.`,
};

// ---------------------------------------------------------------- the runtime: the page's verbs on the app's API

// The kit sorts a table by a column: a list read in its own order carries its number.
const numbered = (rows) => rows.map((r, i) => ({ n: i + 1, ...r }));

// What each read verb asks the API for, and how it reshapes the answers.
const READS = {
  "bilan-stats": [["summary", "history"], (s, h) => shape.stats(s, h)],
  "bilan-history": [["history"], (h) => shape.history(h)],
  "bilan-prices": [["summary"], (s) => shape.prices(s)],
  "bilan-classes": [["summary"], (s) => shape.byClass(s)],
  "bilan-split": [["allocation", "summary"], (a, s) => shape.split(a, s)],
  "bilan-entities": [["summary"], (s) => shape.entities(s)],
  "bilan-drift": [["allocation"], (a) => shape.drift(a)],
  "bilan-tax": [["tax"], (d) => shape.tax(d)],
  "comptes-accounts": [["accounts"], (d) => shape.accounts(d)],
  "comptes-lines": [["accounts"], (d) => shape.lines(d)],
  "comptes-sources": [["collect"], (d) => shape.sources(d)],
  "comptes-collect": [["collect"], (d) => shape.collect(d)],
  "immo-properties": [["accounts"], (d) => shape.properties(d)],
  "immo-loans": [["loans", "accounts"], (l, a) => shape.loans(l, Object.fromEntries((a.entities || []).map((e) => [e.id, e.name])))],
  "immo-curve": [["loans?schedule=1"], (l) => shape.loanCurve(l)],
  "revenus-bars": [["income"], (d) => shape.incomeBars(d)],
  "revenus-months": [["income"], (d) => shape.incomeMonths(d)],
  "revenus-records": [["income", "accounts"], (d, a) => shape.incomeRecords(d, Object.fromEntries((a.entities || []).map((e) => [e.id, e.name])))],
  "objectifs-list": [["goals"], (d) => shape.goals(d)],
  "perso-reserve": [["personal"], (d) => numbered(shape.reserve(d))],
  "perso-retraite": [["personal"], (d) => numbered(shape.retirement(d))],
  "perso-revenus": [["personal"], (d) => shape.taxIncome(d)],
  "perso-declaration": [["personal"], (d) => numbered(shape.taxChecks(d))],
  "objectifs-savings": [["goals"], (d) => shape.savings(d)],
};

// What each write verb posts: the engine's verb and the body built from the form's data.
const WRITES = {
  "account-line": ["snapshot-add", body.accountLine],
  "import-save": ["snapshot-add", body.importLines],
  "account-add": ["account-add", body.account],
  "account-start": ["account-add", body.account],
  "pea-set": ["account-set", body.pea],
  "prices-refresh": ["snapshot-refresh", () => ({})],
  "property-value": ["snapshot-add", body.propertyValue],
  "loan-set": ["loan-set", body.loan],
  "income-add": ["income-add", body.income],
  "goal-set": ["goal-set", body.goal],
  "collect-set": ["collect-set", body.collect],
  "source-set": ["source-set", body.source],
  "reserve-set": ["personal-set", body.reserve],
  "retirement-set": ["personal-set", body.retirement],
  "income-remove": ["income-remove", body.incomeRecord],
  "goal-remove": ["goal-remove", body.byId],
  "loan-remove": ["loan-remove", body.byId],
};

// What reads a body and writes nothing: the page is not built again after it.
const CHECKS = ["import-read"];

export const VERBS = { reads: Object.keys(READS), writes: Object.keys(WRITES) };

async function answer(res) {
  const doc = await res.json().catch(() => null);
  if (!res.ok) throw new Error((doc && doc.message) || `${res.status} ${res.statusText || ""}`.trim());
  return doc;
}

// rt.call(verb, args) → {ok: true, out} or {ok: false, err}: the shape the kit's page reads. o.fetch is the fetch to
// use (the page's, a test's); o.base the API's prefix (/api/); o.onWrite(verb, out) runs after a write succeeds;
// o.confirm(message) is asked before a removal (false: nothing is sent).
// The panels of a page read the same engine verbs (summary four times): each path is asked once and its answer shared
// until a write or rt.forget(), so a page load starts one engine process per verb, not one per panel.
export function runtime(o = {}) {
  const f = o.fetch || globalThis.fetch.bind(globalThis);
  const base = o.base || "/api/";
  const seen = new Map();
  const read = (p) => {
    if (!seen.has(p)) {
      const got = f(base + p, { headers: { accept: "application/json" } }).then(answer);
      got.catch(() => seen.delete(p));
      seen.set(p, got);
    }
    return seen.get(p);
  };
  const rt = {
    onWrite: o.onWrite || null,
    // An engine verb's JSON as it is (the page's boot reads accounts this way), shared like a panel's.
    doc: read,
    forget() {
      seen.clear();
    },
    async call(verb, args = {}) {
      try {
        if (READS[verb]) {
          const [paths, fn] = READS[verb];
          const docs = await Promise.all(paths.map(read));
          return { ok: true, out: fn(...docs) };
        }
        if (WRITES[verb] || CHECKS.includes(verb)) {
          const [engineVerb, build] = WRITES[verb] || [verb, (d) => d];
          if (CONFIRM[verb] && o.confirm && !(await o.confirm(CONFIRM[verb](args)))) return { ok: false, err: "Annulé : rien n'a été supprimé." };
          const res = await f(base + engineVerb, {
            method: "POST",
            headers: { "content-type": "application/json", accept: "application/json" },
            body: JSON.stringify(build(args)),
          });
          const out = await answer(res);
          if (!WRITES[verb]) return { ok: true, out };
          seen.clear();
          if (rt.onWrite) await rt.onWrite(verb, out);
          return { ok: true, out };
        }
        return { ok: false, err: `verbe inconnu : ${verb}` };
      } catch (e) {
        return { ok: false, err: e && e.message ? e.message : String(e) };
      }
    },
  };
  return rt;
}

// ---------------------------------------------------------------- the page document

function enumOf(list, key, text) {
  const values = list.map((x) => x[key]);
  const labels = Object.fromEntries(list.map((x) => [String(x[key]), text(x)]));
  return { values, labels };
}

function control(name, options) {
  return { type: "Control", scope: `#/properties/${name}`, ...(options ? { options } : {}) };
}

const CURRENCY = { type: "string", title: "Devise", pattern: "^[A-Za-z]{3}$", default: "EUR", description: "Code à trois lettres (EUR, USD…)." };

export const IMPORT_PANEL = "importFile";

const ABOUT = "Votre patrimoine consolidé, ses comptes, son immobilier, ses revenus et vos objectifs. Calcul indicatif à partir de vos données : pas un conseil, aucun ordre.";

function accountForm(title, who, whoField, whoLabels, verb, submitLabel, more) {
  return {
    kind: "form", title, submit: { verb }, submitLabel,
    schema: {
      type: "object",
      required: [who, "label", "kind"],
      properties: {
        [who]: whoField,
        label: { type: "string", title: "Nom du compte", minLength: 1, maxLength: 80, pattern: ".*\\S.*" },
        kind: { enum: ACCOUNT_KINDS, title: "Type" },
        currency: CURRENCY,
      },
    },
    ui: { type: "VerticalLayout", elements: [
      { type: "HorizontalLayout", elements: [control(who, whoLabels ? { labels: whoLabels } : undefined), control("label")] },
      { type: "HorizontalLayout", elements: [control("kind", { labels: LABELS.account_kind }), control("currency")] },
    ] },
    value: { currency: "EUR" },
    ...more,
  };
}

// The first start, nothing entered yet: one form, the owner and a first account, then the four tabs.
function startSpec() {
  return {
    v: 1,
    title: "Patrimoine",
    about: ABOUT,
    panels: {
      start: accountForm("Votre premier compte", "owner", { type: "string", title: "Votre nom", minLength: 1, maxLength: 80, pattern: ".*\\S.*" }, null, "account-start", "Commencer", {
        help: "Vous ajouterez ensuite vos autres comptes et leurs montants dans l'onglet Comptes. Tout reste sur cet ordinateur. Si vous aviez déjà des données, ne commencez pas ici : l'app lit un autre dossier (PATRIMOINE_DATA).",
      }),
    },
    tabs: [{ id: "bilan", label: "Commencer", question: "Par quel compte commencer ?", panels: ["start"] }],
    status: { health: "/api/health" },
  };
}

// The page from the engine's answers the forms choose from: docs.accounts (the entities and accounts), docs.income
// (its records), docs.goals and docs.loans (their ids), docs.collect (the setting), docs.personal (what its forms are filled with), each null when it could not be read. `problem` is the
// engine's failure when the accounts could not be read: the page then says so and keeps its panels. The page is
// built again after each write (web/app.js), so these choices follow what was added or removed.
export function pageSpec(docs, o = {}) {
  const today = o.today || new Date().toISOString().slice(0, 10);
  const accounts = docs && docs.accounts ? docs.accounts : null;
  if (accounts && accounts.from === null) return startSpec();
  const records = docs && docs.income && Array.isArray(docs.income.records) ? docs.income.records : [];
  const goalIds = docs && docs.goals && Array.isArray(docs.goals.goals) ? docs.goals.goals : [];
  const loanIds = docs && docs.loans && Array.isArray(docs.loans.loans) ? docs.loans.loans : [];
  const acc = accounts && Array.isArray(accounts.accounts) ? accounts.accounts : [];
  const ents = accounts && Array.isArray(accounts.entities) ? accounts.entities : [];
  const classes = accounts && Array.isArray(accounts.asset_classes) ? accounts.asset_classes : Object.keys(LABELS.asset_class);
  const allAcc = enumOf(acc, "id", (a) => `${a.label} (${a.entity_name})`);
  const immoAcc = enumOf(acc.filter((a) => a.kind === "real_estate"), "id", (a) => `${a.label} (${a.entity_name})`);
  const entities = enumOf(ents, "id", (e) => e.name);
  const accountField = (e) => (e.values.length ? { enum: e.values, title: "Compte" } : { type: "string", title: "Compte (id)" });
  const entityField = entities.values.length ? { enum: entities.values, title: "Entité" } : { type: "string", title: "Entité (id)" };
  const entityName = Object.fromEntries(ents.map((e) => [e.id, e.name]));
  // An income record's choice: the record itself as JSON (what income-remove names), labelled as the owner reads it.
  const recordChoices = records.slice().reverse().map((r) => ({
    key: JSON.stringify(r),
    text: `${r.date} · ${label(entityName, r.entity_id)} · ${label(LABELS.income_kind, r.kind)} · ${r.amount} ${r.currency || "EUR"}${r.label ? ` · ${r.label}` : ""}`,
  }));
  const recordEnum = enumOf(recordChoices, "key", (c) => c.text);
  const goalEnum = enumOf(goalIds, "id", (g) => `${g.label} (${g.id})`);
  const loanEnum = enumOf(loanIds, "id", (l) => `${l.label} (${l.id})`);
  // A removal form: one choice, and the browser's confirmation before anything is sent (the runtime's o.confirm).
  const removal = (title, field, e, verb, help) => ({
    kind: "form", title, submit: { verb }, submitLabel: "Supprimer…", wide: false,
    schema: { type: "object", required: [field], properties: { [field]: e.values.length ? { enum: e.values, title: "À supprimer" } : { type: "string", title: "À supprimer (aucun pour l'instant)", maxLength: 0 } } },
    ui: { type: "VerticalLayout", elements: [control(field, { labels: e.labels })] },
    help,
  });

  const panels = {
    // ---- Bilan
    net: {
      kind: "stat", title: "Patrimoine", rows: { verb: "bilan-stats" },
      help: "Au dernier instantané, à ses prix figés ; la tendance suit les instantanés. Actualiser enregistre l'instantané du jour, avec les cours du moment.",
      ...(acc.some((a) => a.lines && a.lines.length) ? { actions: [{ verb: "prices-refresh", label: "Actualiser aux cours du jour" }] } : {}),
    },
    curve: {
      kind: "chart", title: "Évolution", preset: "line", rows: { verb: "bilan-history" },
      options: { x: "date", y: "eur", series: "serie", yTitle: "€" }, label: "Patrimoine net, actifs et passifs par instantané",
      help: "Un point par instantané, valorisé à ses propres prix : la courbe ne bouge pas quand les cours du jour bougent.",
    },
    classes: {
      kind: "chart", title: "Par classe d'actif", preset: "bars", rows: { verb: "bilan-classes" },
      options: { x: "classe", y: "eur", valueTitle: "€" }, label: "Actifs par classe d'actif, en euros", wide: false,
    },
    prices: {
      title: "Cours et taux utilisés", rows: { verb: "bilan-prices" }, search: true,
      columns: [{ key: "etat", title: "État" }, { key: "quoi", title: "Quoi" }, { key: "source", title: "Source ou raison" }, { key: "date", title: "Date" }, { key: "taux", title: "Taux", num: true, digits: 4 }],
      filters: { etat: ["Absent", "Cours", "Taux"] }, empty: "Aucune ligne pour l'instant.",
      help: "Une ligne « Absent » n'a pas de cours ou pas de taux de change : elle manque au patrimoine net, aux actifs, à la répartition et aux objectifs.",
    },
    entities: { title: "Par entité", rows: { verb: "bilan-entities" }, columns: [{ key: "entite", title: "Entité" }, { key: "eur", title: "Net", ...EUR }], sorts: ["eur", "entite"], wide: false },
    split: {
      title: "Répartition", rows: { verb: "bilan-split" },
      columns: [{ key: "axe", title: "Axe" }, { key: "poste", title: "Poste" }, { key: "eur", title: "Montant", ...EUR }, { key: "part", title: "Part", ...PCT }],
      filters: { axe: ["Classe d'actif", "Devise", "Liquidité"] }, sorts: ["axe", "eur"],
    },
    drift: {
      title: "Écart à votre cible", rows: { verb: "bilan-drift" },
      columns: [{ key: "classe", title: "Classe" }, { key: "actuel", title: "Actuel", ...PCT }, { key: "cible", title: "Cible", ...PCT },
        { key: "ecart_pp", title: "Écart (points)", num: true, digits: 1 }, { key: "ecart_eur", title: "Écart à la cible", ...EUR }],
      empty: "Aucune cible déclarée (target.yaml dans le dossier de données).",
      help: "L'écart entre votre répartition et la cible que vous avez déclarée (en euros : positif sous la cible, négatif au-dessus) : un constat, pas un conseil ni un ordre.",
    },
    tax: {
      title: "Impôt latent indicatif", rows: { verb: "bilan-tax" },
      columns: [{ key: "quoi", title: "Quoi" }, { key: "gain", title: "Plus-value", ...EUR }, { key: "taux", title: "Taux", ...PCT }, { key: "impot", title: "Impôt", ...EUR }, { key: "note", title: "D'où vient ce chiffre" }],
      empty: "Aucune plus-value à estimer : il faut le prix de revient de vos lignes.",
      help: "Un ordre de grandeur de l'impôt si tout était vendu aujourd'hui. Il n'est pas retiré du patrimoine net affiché plus haut. Ni une déclaration, ni un conseil.",
    },
    // ---- Comptes
    accounts: {
      title: "Comptes", rows: { verb: "comptes-accounts" },
      columns: [{ key: "entite", title: "Entité" }, { key: "compte", title: "Compte" }, { key: "type", title: "Type" }, { key: "lignes", title: "Lignes", num: true, digits: 0 }, { key: "eur", title: "Valeur (100 %)", ...EUR }],
      sorts: ["entite", "compte", "eur"], help: "Valeur de chaque compte au dernier instantané, à 100 % (sans le pourcentage de détention).",
    },
    lines: {
      title: "Lignes", rows: { verb: "comptes-lines" }, search: true,
      columns: [{ key: "compte", title: "Compte" }, { key: "instrument", title: "Instrument" }, { key: "quantite", title: "Quantité", num: true, digits: 4 },
        { key: "classe", title: "Classe" }, { key: "prix", title: "Prix", num: true, digits: 2 }, { key: "devise", title: "Devise" },
        { key: "source", title: "Source" }, { key: "date_prix", title: "Date du prix" }, { key: "eur", title: "Valeur", ...EUR }, { key: "revient", title: "Prix de revient", ...EUR }],
      sorts: ["compte", "instrument", "eur", "date_prix"],
      help: "Chaque ligne garde le prix, la source et la date de sa saisie.",
    },
    entry: {
      kind: "form", title: "Saisir une ligne de compte", submit: { verb: "account-line" }, submitLabel: "Enregistrer", wide: true,
      schema: {
        type: "object",
        required: ["date", "account_id", "instrument", "quantity", "asset_class"],
        properties: {
          date: { type: "string", format: "date", title: "Date de l'instantané" },
          account_id: accountField(allAcc),
          instrument: { type: "string", title: "Instrument", maxLength: 64, description: "Son code (CW8, BTC…) ; EUR pour un solde en euros." },
          quantity: { type: "number", title: "Quantité ou solde", description: "0 retire la ligne de l'instantané." },
          asset_class: { enum: classes, title: "Classe d'actif" },
          price: { type: "number", title: "Prix unitaire", minimum: 0, description: "Vide : le cours de sa source, une fois choisie (« Choisir la source d'un cours »). Au premier ajout, donnez-le." },
          currency: CURRENCY,
          cost: { type: "number", title: "Prix de revient total (€)", minimum: 0, description: "Ce que toute la ligne a coûté. Vide : gardé tel quel, ou réduit d'autant après une vente. À redonner si vous en avez acheté de plus." },
        },
      },
      ui: { type: "VerticalLayout", elements: [
        { type: "HorizontalLayout", elements: [control("date"), control("account_id", { labels: allAcc.labels })] },
        { type: "HorizontalLayout", elements: [control("instrument"), control("asset_class", { labels: LABELS.asset_class })] },
        { type: "HorizontalLayout", elements: [control("quantity"), control("price"), control("currency")] },
        control("cost"),
      ] },
      value: { date: today, currency: "EUR", ...(acc.length === 1 ? { account_id: acc[0].id } : {}) },
      help: "La ligne remplace celle du même compte et du même instrument dans l'instantané de cette date (créé depuis le dernier s'il n'existe pas) ; les autres lignes gardent leur prix figé.",
    },
    // ---- Immobilier
    properties: {
      title: "Biens", rows: { verb: "immo-properties" },
      columns: [{ key: "bien", title: "Bien" }, { key: "compte", title: "Compte" }, { key: "entite", title: "Entité" }, { key: "eur", title: "Valeur", ...EUR }, { key: "date_prix", title: "Estimé le" }, { key: "source", title: "Source" }],
      empty: "Aucun bien dans le dernier instantané : saisissez sa valeur ci-dessous.",
    },
    loans: {
      title: "Prêts", rows: { verb: "immo-loans" },
      columns: [{ key: "pret", title: "Prêt" }, { key: "entite", title: "Entité" }, { key: "capital", title: "Capital", ...EUR },
        { key: "taux", title: "Taux", num: true, unit: "%", digits: 3 }, { key: "mois", title: "Durée (mois)", num: true, digits: 0 },
        { key: "mensualite", title: "Mensualité", num: true, unit: "€", digits: 2 }, { key: "payees", title: "Échéances payées", num: true, digits: 0 },
        { key: "restant", title: "Capital restant dû", ...EUR }, { key: "fin", title: "Fin" }],
      empty: "Aucun prêt : ajoutez-en un ci-dessous.",
      help: "Échéancier à mensualité constante, indicatif (ni assurance, ni frais, ni remboursement anticipé). Le capital restant dû devient le passif de chaque instantané.",
    },
    loanCurve: {
      kind: "chart", title: "Capital restant dû", preset: "line", rows: { verb: "immo-curve" },
      options: { x: "date", y: "restant", series: "pret", yTitle: "€" }, label: "Capital restant dû de chaque prêt, échéance par échéance",
    },
    propertyValue: {
      kind: "form", title: "Estimer un bien", submit: { verb: "property-value" }, submitLabel: "Enregistrer la valeur", wide: false,
      schema: {
        type: "object",
        required: ["date", "account_id", "instrument", "value"],
        properties: {
          date: { type: "string", format: "date", title: "Date de l'estimation" },
          account_id: accountField(immoAcc),
          instrument: { type: "string", title: "Bien (son code)", maxLength: 64 },
          value: { type: "number", title: "Valeur", minimum: 0 },
          currency: CURRENCY,
        },
      },
      ui: { type: "VerticalLayout", elements: [control("date"), control("account_id", { labels: immoAcc.labels }), control("instrument"), { type: "HorizontalLayout", elements: [control("value"), control("currency")] }] },
      value: { date: today, currency: "EUR" },
      help: "Enregistrée comme une ligne du compte immobilier (quantité 1) dans l'instantané de cette date.",
    },
    loanEntry: {
      kind: "form", title: "Ajouter ou modifier un prêt", submit: { verb: "loan-set" }, submitLabel: "Enregistrer le prêt", wide: false,
      schema: {
        type: "object",
        required: ["id", "entity_id", "label", "principal", "rate_pct", "months", "start"],
        properties: {
          id: { type: "string", title: "Identifiant", pattern: "^[A-Za-z0-9_][A-Za-z0-9_.-]*$", maxLength: 64, description: "Le même identifiant remplace le prêt existant." },
          entity_id: entityField,
          label: { type: "string", title: "Libellé", maxLength: 80 },
          principal: { type: "number", title: "Capital emprunté", minimum: 0 },
          rate_pct: { type: "number", title: "Taux annuel (%)", minimum: 0, maximum: 99 },
          months: { type: "integer", title: "Durée (mois)", minimum: 1, maximum: 600 },
          start: { type: "string", format: "date", title: "Départ", description: "La première échéance tombe un mois après." },
          currency: CURRENCY,
        },
      },
      ui: { type: "VerticalLayout", elements: [
        { type: "HorizontalLayout", elements: [control("id"), control("entity_id", { labels: entities.labels })] },
        control("label"),
        { type: "HorizontalLayout", elements: [control("principal"), control("rate_pct"), control("months")] },
        { type: "HorizontalLayout", elements: [control("start"), control("currency")] },
      ] },
      value: { start: today, currency: "EUR" },
    },
    // ---- Revenus et objectifs
    incomeBars: {
      kind: "chart", title: "Revenus par mois", preset: "bars", rows: { verb: "revenus-bars" },
      options: { x: "mois", y: "eur", series: "type", vertical: true, sort: false, valueTitle: "€" }, label: "Revenus reçus par mois et par type, en euros",
      help: "Part qui revient à l'entité racine, selon les pourcentages de détention.",
    },
    incomeMonths: {
      title: "Revenus reçus", rows: { verb: "revenus-months" },
      columns: [{ key: "mois", title: "Mois" }, { key: "total", title: "Total", ...EUR }, { key: "dividend", title: "Dividendes", ...EUR },
        { key: "rent", title: "Loyers", ...EUR }, { key: "interest", title: "Intérêts", ...EUR }, { key: "other", title: "Autres", ...EUR }],
      sorts: ["mois"], empty: "Aucun revenu saisi.",
    },
    incomeEntry: {
      kind: "form", title: "Saisir un revenu", submit: { verb: "income-add" }, submitLabel: "Ajouter", wide: true,
      schema: {
        type: "object",
        required: ["date", "entity_id", "kind", "amount"],
        properties: {
          date: { type: "string", format: "date", title: "Reçu le" },
          entity_id: entityField,
          kind: { enum: INCOME_KINDS, title: "Type" },
          amount: { type: "number", title: "Montant", description: "Négatif pour corriger une saisie." },
          currency: CURRENCY,
          label: { type: "string", title: "Libellé", maxLength: 80 },
        },
      },
      ui: { type: "VerticalLayout", elements: [
        { type: "HorizontalLayout", elements: [control("date"), control("entity_id", { labels: entities.labels })] },
        { type: "HorizontalLayout", elements: [control("kind", { labels: LABELS.income_kind }), control("amount"), control("currency")] },
        control("label"),
      ] },
      value: { date: today, currency: "EUR" },
    },
    goals: {
      title: "Objectifs", rows: { verb: "objectifs-list" },
      columns: [{ key: "objectif", title: "Objectif" }, { key: "cible", title: "Cible", ...EUR }, { key: "echeance", title: "Échéance" },
        { key: "net", title: "Net actuel", ...EUR }, { key: "ecart", title: "Écart", ...EUR }, { key: "mois", title: "Mois restants", num: true, digits: 0 },
        { key: "atteint", title: "Atteint" }, { key: "par_mois", title: "Par mois", ...EUR }, { key: "epargne", title: "Épargne constatée", ...EUR }, { key: "taux_mensuel", title: "Croissance mensuelle", num: true, unit: "%", digits: 2 }],
      empty: "Aucun objectif : fixez-en un ci-dessous.",
      help: "Arithmétique sur vos chiffres : l'écart, et la somme ou la croissance mensuelle constante qui le comblerait. Pas une prévision, pas un conseil.",
    },
    savings: {
      title: "Épargne constatée, selon Budget", rows: { verb: "objectifs-savings" },
      columns: [{ key: "mois", title: "Mois" }, { key: "entrees", title: "Entrées", ...EUR }, { key: "depenses", title: "Dépenses", ...EUR }, { key: "epargne", title: "Épargne", ...EUR }],
      empty: "L'app Budget n'a encore rien transmis.",
      help: "Budget donne les totaux de chaque mois, sans les virements entre vos comptes. La moyenne porte sur les six derniers mois complets ; « Par mois », dans les objectifs, s'y compare. Les gains et les pertes des placements n'y sont pas.",
    },
    goalEntry: {
      kind: "form", title: "Fixer un objectif", submit: { verb: "goal-set" }, submitLabel: "Enregistrer l'objectif", wide: false,
      schema: {
        type: "object",
        required: ["id", "label", "target", "by"],
        properties: {
          id: { type: "string", title: "Identifiant", pattern: "^[A-Za-z0-9_][A-Za-z0-9_.-]*$", maxLength: 64, description: "Le même identifiant remplace l'objectif existant." },
          label: { type: "string", title: "Libellé", maxLength: 80 },
          target: { type: "number", title: "Patrimoine net visé (€)", minimum: 1 },
          by: { type: "string", format: "date", title: "Pour le" },
        },
      },
    },
  };

  // ---- what was entered, and its removal
  panels.incomeRecords = {
    title: "Revenus saisis", rows: { verb: "revenus-records" }, search: true,
    columns: [{ key: "date", title: "Reçu le" }, { key: "entite", title: "Entité" }, { key: "type", title: "Type" },
      { key: "montant", title: "Montant", num: true, digits: 2 }, { key: "devise", title: "Devise" }, { key: "libelle", title: "Libellé" }],
    sorts: ["date", "montant"], empty: "Aucun revenu saisi.",
  };
  panels.incomeRemove = removal("Supprimer un revenu", "record", recordEnum, "income-remove",
    "Retire la saisie choisie de income.yaml ; les autres restent telles quelles.");
  panels.loanRemove = removal("Supprimer un prêt", "id", loanEnum, "loan-remove",
    "Retire le prêt de loans.yaml. Les instantanés qui ont figé ce passif le gardent ; les autres ne le comptent plus.");
  panels.goalRemove = removal("Supprimer un objectif", "id", goalEnum, "goal-remove", "Retire l'objectif de goals.yaml.");

  // ---- Réserve, retraite, impôts: computed on the owner's figures; neither a number of months nor a date is advised
  const mine = docs && docs.personal ? docs.personal : null;
  const kept = mine ? Object.fromEntries(Object.entries(mine.entered).filter(([, v]) => v !== null)) : {};
  const filled = (pairs) => Object.fromEntries(pairs.filter(([, v]) => v !== undefined));
  const N = { key: "n", title: "N°" };
  const FACTS = [N, { key: "sujet", title: "Quoi" }, { key: "valeur", title: "Valeur" }];
  const sourced = (part) => (mine ? ` Source : ${mine[part].source}, lue le ${day(mine[part].checked)}.` : "");
  panels.reserve = {
    title: "Épargne de précaution", rows: { verb: "perso-reserve" }, columns: FACTS, wide: false,
    help: "Les liquidités de vos comptes bancaires personnels au dernier instantané, ni PEA, ni titres, ni cryptos.",
  };
  panels.reserveEntry = {
    kind: "form", title: "Mes dépenses et ma cible", submit: { verb: "reserve-set" }, submitLabel: "Enregistrer la réserve", wide: false,
    schema: {
      type: "object",
      properties: {
        expenses: { type: "number", title: "Dépenses d'un mois (€)", minimum: 1 },
        months: { type: "number", title: "Mois à couvrir", minimum: 0.5, maximum: 60, description: "Votre choix : l'app n'en propose pas." },
      },
    },
    value: filled([["expenses", kept.monthly_expenses_eur], ["months", kept.reserve_months]]),
  };
  panels.retirement = {
    title: "Retraite", rows: { verb: "perso-retraite" }, columns: FACTS, wide: false,
    help: `Cas général, aux règles d'aujourd'hui, qui peuvent changer ; ni carrière longue, ni régime spécial, ni montant.${sourced("retirement")}`,
  };
  panels.retirementEntry = {
    kind: "form", title: "Ma carrière", submit: { verb: "retirement-set" }, submitLabel: "Enregistrer la carrière", wide: false,
    schema: {
      type: "object",
      properties: {
        birth_date: { type: "string", format: "date", title: "Date de naissance" },
        quarters: { type: "integer", title: "Trimestres validés", minimum: 0, maximum: 300, description: "Sur votre relevé de carrière, info-retraite.fr." },
        quarters_on: { type: "string", format: "date", title: "Relevé du" },
      },
    },
    value: filled([["birth_date", kept.birth_date], ["quarters", kept.quarters], ["quarters_on", kept.quarters_on]]),
  };
  const year = mine ? ` ${mine.tax_return.year}` : "";
  panels.taxIncome = {
    title: `Déclaration : revenus${year} saisis`, rows: { verb: "perso-revenus" }, wide: false,
    columns: [{ key: "type", title: "Type" }, { key: "eur", title: "Total", ...EUR, digits: 2 }, { key: "case", title: "Case" }],
    empty: "Aucun revenu saisi pour cette année à votre nom (onglet Revenus et objectifs).",
    help: "Seulement ce que vous avez reçu en nom propre : une société fait sa propre déclaration, et le salaire n'est pas ici.",
  };
  panels.taxChecks = {
    title: "Déclaration : à vérifier", rows: { verb: "perso-declaration" }, wide: true,
    columns: [N, { key: "sujet", title: "Sujet" }, { key: "quoi", title: "Ce que demande la déclaration" }, { key: "comptes", title: "Comptes concernés" }],
    empty: "Aucun compte à votre nom.",
    help: `Une liste à relire, rien n'est envoyé : vous déclarez vous-même sur impots.gouv.fr. À revoir à la parution des formulaires de l'année.${sourced("tax_return")}`,
  };

  panels.accountEntry = accountForm("Ajouter un compte", "entity_id", entityField, entities.labels, "account-add", "Ajouter le compte", {
    wide: false,
    help: "Pour saisir ce qu'il contient, choisissez-le ensuite dans « Saisir une ligne de compte ».",
  });

  const peas = acc.filter((a) => a.kind === "pea");
  if (peas.length) {
    const peaEnum = enumOf(peas, "id", (a) => `${a.label} (${a.entity_name})`);
    const only = peas.length === 1 ? peas[0] : null;
    panels.peaEntry = {
      kind: "form", title: "Préciser un PEA", submit: { verb: "pea-set" }, submitLabel: "Enregistrer", wide: false,
      schema: { type: "object", required: ["id"], properties: {
        id: { enum: peaEnum.values, title: "PEA" },
        opened: { type: "string", format: "date", title: "Ouvert le", description: "Le jour du premier versement." },
        contributions: { type: "number", title: "Total versé (€)", minimum: 0.01, description: "Vos versements depuis l'ouverture, pas la valeur du plan." },
      } },
      ui: { type: "VerticalLayout", elements: [control("id", { labels: peaEnum.labels }), { type: "HorizontalLayout", elements: [control("opened"), control("contributions")] }] },
      value: only ? { id: only.id, ...(only.opened ? { opened: only.opened } : {}), ...(only.contributions ? { contributions: only.contributions } : {}) } : {},
      help: "Pour l'impôt latent du Bilan : après cinq ans, un PEA ne paie plus que les prélèvements sociaux. Sans ces deux chiffres, l'estimation est plus grossière.",
    };
  }

  const instruments = docs && docs.collect && Array.isArray(docs.collect.instruments) ? docs.collect.instruments : [];
  if (instruments.length) {
    panels.sources = {
      title: "Source de chaque cours", rows: { verb: "comptes-sources" },
      columns: [{ key: "source", title: "Source" }, { key: "instrument", title: "Instrument" }, { key: "classe", title: "Classe" }, { key: "code", title: "Code" }],
      help: "Un instrument sans source garde le prix que vous saisissez.",
    };
    panels.sourceEntry = {
      kind: "form", title: "Choisir la source d'un cours", submit: { verb: "source-set" }, submitLabel: "Enregistrer et vérifier", wide: true,
      schema: {
        type: "object",
        required: ["instrument", "source"],
        properties: {
          instrument: { enum: instruments.map((i) => i.name), title: "Instrument" },
          source: { enum: Object.keys(LABELS.source), title: "Source" },
          code: { type: "string", title: "Code", maxLength: 32, description: "Bourse européenne : l'ISIN, 12 caractères (FR…). Crypto : BTC, ou rien si c'est le nom de la ligne. États-Unis : AAPL (seulement si Aqueduc collecte les cours)." },
          currency: { ...CURRENCY, title: "Devise de cotation", default: undefined, description: "Seulement si le titre ne cote pas en euros à Paris, Amsterdam, Bruxelles ou Lisbonne." },
        },
      },
      ui: { type: "VerticalLayout", elements: [
        { type: "HorizontalLayout", elements: [control("instrument"), control("source", { labels: LABELS.source })] },
        { type: "HorizontalLayout", elements: [control("code"), control("currency")] },
      ] },
      help: "Le cours trouvé s'affiche aussitôt : comparez-le à celui que vous connaissez. Le premier d'une bourse peut prendre plus d'une minute.",
    };
  }

  panels.collect = {
    title: "Collecte des cours", rows: { verb: "comptes-collect" }, columns: [{ key: "sujet", title: "Quoi" }, { key: "etat", title: "État" }], wide: false,
    help: "Pour les instruments qui ont une source. Les autres gardent leur prix manuel.",
  };
  panels.collectEntry = {
    kind: "form", title: "Qui collecte les cours ?", submit: { verb: "collect-set" }, submitLabel: "Enregistrer le choix", wide: false,
    schema: { type: "object", required: ["mode"], properties: { mode: { enum: ["own", "delegated"], title: "Collecte" } } },
    ui: { type: "VerticalLayout", elements: [control("mode", { labels: LABELS.collect })] },
    value: { mode: docs && docs.collect ? docs.collect.mode : "own" },
    help: "Aqueduc reçoit seulement les symboles à suivre, jamais une quantité ni un montant. S'il ne répond pas, Patrimoine reprend sa propre collecte.",
  };

  // Its content is web/import.js's: the kit's forms have no file field.
  const canImport = acc.some((a) => a.kind !== "real_estate" && a.kind !== "loan");
  if (canImport) {
    panels[IMPORT_PANEL] = {
      kind: "markdown", title: "Importer un relevé", wide: true, text: "",
      help: "Un fichier OFX ou CSV, téléchargé depuis le site de votre banque ou de votre courtier. Vous relisez chaque ligne avant de l'enregistrer. Le fichier reste sur cet ordinateur et n'est pas gardé.",
    };
  }

  const bilan = ["net", "curve", "classes", "entities", "split", "drift", "tax", "prices"];
  if (o.problem) {
    panels.setup = {
      kind: "markdown", title: "Le moteur ne répond pas",
      text: `Lecture des comptes impossible : **${String(o.problem).replace(/[*_`[\]]/g, " ")}**\n\nLe dossier de données (\`PATRIMOINE_DATA\`, sinon \`<BRAIN_HOME>/app-data/patrimoine\`) doit contenir \`group.yaml\` : les entités, les comptes et les positions.`,
    };
    bilan.unshift("setup");
  }

  return {
    v: 1,
    title: "Patrimoine",
    about: ABOUT,
    panels,
    tabs: [
      { id: "bilan", label: "Bilan", question: "Que vaut mon patrimoine, et comment a-t-il évolué ?", panels: bilan },
      { id: "comptes", label: "Comptes", question: "Que contient chaque compte, et quoi mettre à jour ?", panels: ["entry", ...(canImport ? [IMPORT_PANEL] : []), "accounts", "accountEntry", ...(peas.length ? ["peaEntry"] : []), "lines", ...(instruments.length ? ["sources", "sourceEntry"] : []), "collect", "collectEntry"] },
      { id: "immobilier", label: "Immobilier", question: "Que valent mes biens, et que reste-t-il à rembourser ?", panels: ["properties", "loans", "loanCurve", "propertyValue", "loanEntry", "loanRemove"] },
      { id: "revenus", label: "Revenus et objectifs", question: "Que m'ont rapporté mes actifs, et où en sont mes objectifs ?", panels: ["incomeBars", "incomeMonths", "incomeEntry", "incomeRecords", "incomeRemove", "goals", "savings", "goalEntry", "goalRemove"] },
      { id: "perso", label: "Réserve, retraite, impôts", question: "Ai-je de quoi tenir, quand puis-je partir, et que dois-je déclarer ?", panels: ["reserve", "reserveEntry", "retirement", "retirementEntry", "taxIncome", "taxChecks"] },
    ],
    status: { health: "/api/health" },
  };
}

export const TABS = ["bilan", "comptes", "immobilier", "revenus", "perso"];
