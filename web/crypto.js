// The crypto sales of the « Réserve, retraite, impôts » tab (panels, rows and the bodies its forms post), part of the
// pages' document (web/pages.js). Plain data, no DOM. No figure is computed here: every amount is the engine's (crypto-sales).

const KIND = { purchase: "Achat", sale: "Vente" };
const day = (iso) => iso.split("-").reverse().join("/");
const number = (v) => (typeof v === "number" ? v : Number(String(v).replace(",", ".")));
const EUR = { num: true, unit: "€", digits: 2 };

export const cryptoShape = {
  cryptoSales(doc) {
    return doc.sales.map((s) => ({
      date: s.date, portefeuille: s.portfolio_eur, prix: s.price_eur, frais: s.fees_eur, paye: s.paid_eur, deja: s.used_eur, gain: s.gain_eur,
      note: s.no_purchase ? "Aucun achat saisi avant cette vente : tout est compté en gain." : "",
    }));
  },
  cryptoYears(doc) {
    return doc.years.map((y) => ({
      annee: String(y.year), ventes: y.total_eur, gain: y.gain_eur,
      case: y.box || (y.exempt ? "exonéré si les ventes de tout le foyer font 305 € au plus" : "aucune"),
    }));
  },
  cryptoOperations(doc) {
    return doc.operations.map((o) => ({ date: o.date, type: KIND[o.kind] || o.kind, montant: o.amount_eur, libelle: o.label }));
  },
};

export const cryptoBody = {
  cryptoPurchase(d) {
    return { kind: "purchase", date: d.date, amount_eur: number(d.amount), ...(d.label ? { label: d.label } : {}) };
  },
  cryptoSale(d) {
    return { kind: "sale", date: d.date, amount_eur: number(d.price), fees_eur: d.fees ? number(d.fees) : 0, portfolio_eur: number(d.portfolio), ...(d.label ? { label: d.label } : {}) };
  },
};

const DATE = { type: "string", format: "date", title: "Date" };
const LABEL = { type: "string", title: "Libellé (facultatif)", maxLength: 80 };

// The panels from the engine's answer to `crypto-sales` (null when it could not be read); `removal` is pages.js's form.
export function cryptoPanels(doc, removal) {
  const ops = doc ? doc.operations : [];
  const source = doc ? ` Source : ${doc.source}, lue le ${day(doc.checked)}.` : "";
  return {
    cryptoYears: {
      title: "Cryptos vendues, par année", rows: { verb: "perso-cryptos-annees" }, wide: true,
      columns: [{ key: "annee", title: "Année" }, { key: "ventes", title: "Ventes, frais déduits", ...EUR }, { key: "gain", title: "Gain ou perte", ...EUR }, { key: "case", title: "Case" }],
      empty: "Aucune vente saisie.",
      help: "Vos seules ventes : celles du reste du foyer s'y ajoutent sur la déclaration.",
    },
    cryptoPurchaseEntry: {
      kind: "form", title: "Cryptos achetées", submit: { verb: "crypto-purchase" }, submitLabel: "Ajouter l'achat", wide: false,
      schema: { type: "object", required: ["date", "amount"], properties: { date: DATE, amount: { type: "number", title: "Payé en euros (€)", exclusiveMinimum: 0 }, label: LABEL } },
      help: "Tous vos achats comptent, même gardés ou revendus. Un total suffit pour une période sans vente, à la date du dernier achat.",
    },
    cryptoSaleEntry: {
      kind: "form", title: "Cryptos vendues", submit: { verb: "crypto-sale" }, submitLabel: "Ajouter la vente", wide: false,
      schema: {
        type: "object", required: ["date", "price", "portfolio"],
        properties: {
          date: DATE,
          price: { type: "number", title: "Prix de vente, avant frais (€)", exclusiveMinimum: 0 },
          fees: { type: "number", title: "Frais de vente (€)", minimum: 0 },
          portfolio: { type: "number", title: "Valeur de toutes vos cryptos juste avant (€)", exclusiveMinimum: 0, description: "Toutes plateformes et tous portefeuilles réunis, ce que vous vendez compris." },
          label: LABEL,
        },
      },
      help: "Contre des euros ou une autre monnaie, un bien ou un service. Un échange entre cryptos ne se saisit pas.",
    },
    cryptoSales: {
      title: "Plus-value de chaque vente", rows: { verb: "perso-cryptos-ventes" }, wide: true,
      columns: [{ key: "date", title: "Date (211)" }, { key: "portefeuille", title: "Valeur du portefeuille (212)", ...EUR }, { key: "prix", title: "Prix (213)", ...EUR },
        { key: "frais", title: "Frais (214)", ...EUR }, { key: "paye", title: "Total payé (220)", ...EUR }, { key: "deja", title: "Déjà compté (221)", ...EUR }, { key: "gain", title: "Gain ou perte (224)", ...EUR }, { key: "note", title: "À vérifier" }],
      empty: "Aucune vente saisie.",
      help: `Entre parenthèses, la ligne du formulaire 2086. Deux opérations du même jour comptent dans l'ordre de saisie. Ni échange avec soulte, ni crypto reçue en don ou gagnée. À comparer au calcul d'impots.gouv.fr, qui fait foi.${source}`,
    },
    cryptoOperations: {
      title: "Achats et ventes saisis", rows: { verb: "perso-cryptos-saisies" }, search: true,
      columns: [{ key: "date", title: "Date" }, { key: "type", title: "Type" }, { key: "montant", title: "Montant", ...EUR }, { key: "libelle", title: "Libellé" }],
      sorts: ["date", "montant"], empty: "Aucun achat ni vente saisi.",
    },
    cryptoRemove: removal("Supprimer un achat ou une vente", "id",
      { values: ops.map((o) => o.id), labels: Object.fromEntries(ops.map((o) => [o.id, `${KIND[o.kind] || o.kind} du ${day(o.date)}, ${o.amount_eur} €${o.label ? `, ${o.label}` : ""}`])) },
      "crypto-remove", "Les ventes suivantes sont recalculées."),
  };
}

export const CRYPTO_PANELS = ["cryptoYears", "cryptoPurchaseEntry", "cryptoSaleEntry", "cryptoSales", "cryptoOperations", "cryptoRemove"];
