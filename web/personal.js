// The « Réserve, retraite, impôts » tab (its panels and the rows they draw), part of the pages' document (web/pages.js).
// Plain data, no DOM: Node's test runner tests it through pages.js. No figure is computed here: every amount is the engine's.

// What the tax return calls for (the engine's checks): the forms of 2026, never what someone should do
const TAX_CHECK = {
  "bank-statement": ["Relevés des banques et courtiers", "L'imprimé fiscal unique (IFU) de chaque établissement fait foi : comparez-le aux totaux ci-dessus. Un dividende se déclare brut, avant prélèvement. Les intérêts d'un livret A ne se déclarent pas."],
  "securities-sold": ["Titres vendus dans l'année", "Gain net en case 3VG, perte nette en case 3VH. Formulaire 2074 si l'établissement n'a pas tout calculé."],
  "pea-withdrawal": ["Retrait ou clôture d'un PEA", "Seulement s'il y en a eu dans l'année : le montant à reprendre est sur l'IFU."],
  "crypto-sold": ["Cryptos vendues contre des euros, ou dépensées", "Formulaire 2086, puis case 3AN (gain) ou 3BN (perte) : la plus-value de chaque vente est calculée plus bas, une fois saisie. Exonéré si toutes les ventes de l'année font 305 € au plus. Un échange entre cryptos ne compte pas."],
  "accounts-abroad": ["Comptes ouverts, utilisés ou clos à l'étranger", "Un formulaire 3916-3916 bis par compte, plateforme crypto comprise, même sans aucune vente. Patrimoine ne sait pas lesquels sont à l'étranger."],
  rents: ["Loyers reçus en nom propre", "Revenus fonciers pour un logement vide ; un logement meublé suit un autre régime."],
};

const euros = (v) => `${v.toLocaleString("fr-FR", { maximumFractionDigits: 0 })} €`;
const fr = (v) => v.toLocaleString("fr-FR", { maximumFractionDigits: 1 });
const day = (iso) => iso.split("-").reverse().join("/");

export const personalShape = {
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
  // Impôts: what to look for, account by account.
  taxChecks(doc) {
    return doc.tax_return.checks.map((c) => {
      const [sujet, quoi] = TAX_CHECK[c.id] || [c.id, ""];
      return { sujet, quoi, comptes: c.accounts.join(", ") };
    });
  },
};

// The tab's panels from the engine's answer to `personal` (null when it could not be read), which fills the two forms.
// Computed on the owner's figures: neither a number of months nor a date is advised.
export function personalPanels(mine) {
  const panels = {};
  const kept = mine ? Object.fromEntries(Object.entries(mine.entered).filter(([, v]) => v !== null)) : {};
  const filled = (pairs) => Object.fromEntries(pairs.filter(([, v]) => v !== undefined));
  const N = { key: "n", title: "N°" };
  const FACTS = [N, { key: "sujet", title: "Quoi" }, { key: "valeur", title: "Valeur" }];
  const sourced = (part) => (mine ? ` Source : ${mine[part].source}, lue le ${day(mine[part].checked)}.` : "");
  panels.reserve = {
    title: "Épargne de précaution", rows: { verb: "perso-reserve" }, columns: FACTS, wide: false,
    help: "Les liquidités de vos comptes bancaires personnels au dernier instantané, ou à défaut vos saisies du jour, ni PEA, ni titres, ni cryptos.",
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
    columns: [{ key: "type", title: "Type" }, { key: "eur", title: "Total", num: true, unit: "€", digits: 2 }, { key: "case", title: "Case" }],
    empty: "Aucun revenu saisi pour cette année à votre nom (onglet Revenus et objectifs).",
    help: "Seulement ce que vous avez reçu en nom propre : une société fait sa propre déclaration, et le salaire n'est pas ici.",
  };
  panels.taxChecks = {
    title: "Déclaration : à vérifier", rows: { verb: "perso-declaration" }, wide: true,
    columns: [N, { key: "sujet", title: "Sujet" }, { key: "quoi", title: "Ce que demande la déclaration" }, { key: "comptes", title: "Comptes concernés" }],
    empty: "Aucun compte à votre nom.",
    help: `Une liste à relire, rien n'est envoyé : vous déclarez vous-même sur impots.gouv.fr. À revoir à la parution des formulaires de l'année.${sourced("tax_return")}`,
  };
  return panels;
}
