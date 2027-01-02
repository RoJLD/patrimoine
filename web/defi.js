// The « DeFi » tab (its panels and the rows they draw), part of the pages' document (web/pages.js).
// Plain data, no DOM: Node's test runner tests it through pages.js. No figure is computed here: every amount is the engine's.

const PROTOCOL = { "aave-v3": "Aave v3", morpho: "Morpho", "morpho-vault": "Coffre Morpho" };
// A token and the coin it stands for: one is typed in the accounts, the other held in a protocol
const STANDS_FOR = { WETH: "ETH", WBTC: "BTC", CBBTC: "BTC", "USDC.E": "USDC", WPOL: "POL", WMATIC: "POL" };
// the engine's most common failures; another one is shown in its own words
const REASON = {
  "the node does not answer": "le nœud public ne répond pas", "the API does not answer": "le serveur de Morpho ne répond pas",
  "the node answered HTTP 429": "le nœud public a reçu trop de demandes : réessayez plus tard", "the API answered HTTP 429": "le serveur de Morpho a reçu trop de demandes : réessayez plus tard",
};
const EUR = { num: true, unit: "€", digits: 0 };
const PCT = { num: true, unit: "%", digits: 1 };

const named = (map, key) => map[key] || String(key);
const pct = (v, digits = 1) => (typeof v === "number" ? Math.round(v * 100 * 10 ** digits) / 10 ** digits : null);
const coin = (name) => {
  const s = String(name).toUpperCase().split(/[/\s-]/)[0];
  return STANDS_FOR[s] || s;
};
const chainOf = (doc) => Object.fromEntries((doc.chains || []).map((c) => [c.id, c.label]));

// The accounts of the balance sheet that already hold this coin: the same money may be there, typed by hand.
function alsoIn(symbol, accounts) {
  const lists = (accounts && accounts.accounts) || [];
  const same = (l) => (l.asset_class === "crypto" || l.asset_class === "stablecoin") && coin(l.instrument) === coin(symbol);
  return lists.filter((a) => (a.lines || []).some(same)).map((a) => a.label).join(", ");
}

export const defiShape = {
  defiStats(doc) {
    const r = doc.reading;
    if (!r) return [{ label: "Dernière lecture", value: "—", unit: doc.enabled ? "aucune" : "lecture éteinte" }];
    const falls = r.positions.map((p) => p.fall_to_liquidation).filter((v) => typeof v === "number");
    return [
      { label: r.complete ? "Net en DeFi, hors Bilan" : "Net en DeFi, hors Bilan (incomplet)", value: r.net_eur, unit: "€" },
      falls.length ? { label: "Liquidation la plus proche", value: pct(Math.min(...falls)), unit: "% de baisse de la garantie" }
        : { label: "Liquidation la plus proche", value: "—", unit: "aucune dette lue" },
      { label: "Dernière lecture", value: r.read_at ? `${r.read_at.slice(0, 10).split("-").reverse().join("/")} à ${r.read_at.slice(11, 16)}` : "—", unit: "UTC" },
    ];
  },
  defiPositions(doc) {
    const chains = chainOf(doc);
    return ((doc.reading && doc.reading.positions) || []).map((p) => ({
      ou: [named(PROTOCOL, p.protocol), p.market].filter(Boolean).join(" · "), chaine: named(chains, p.chain), portefeuille: p.wallet,
      depots: p.supplied_eur, dettes: p.borrowed_eur, net: p.net_eur, sante: p.health_factor, baisse: pct(p.fall_to_liquidation),
    }));
  },
  defiLines(doc, accounts) {
    const rows = [];
    for (const p of (doc.reading && doc.reading.positions) || []) {
      for (const [sens, lines] of [["Dépôt", p.supplied], ["Dette", p.borrowed]]) {
        for (const x of lines) {
          rows.push({
            sens: x.collateral ? "Garantie" : sens, jeton: x.symbol, ou: [named(PROTOCOL, p.protocol), p.market].filter(Boolean).join(" · "),
            quantite: x.amount, eur: x.value_eur, taux: pct(x.yearly_rate, 2), base: x.yearly_rate === null ? "inconnu" : x.rate_basis === "seven_days" ? "7 derniers jours" : "l'instant",
            bilan: sens === "Dette" ? "" : alsoIn(x.symbol, accounts),
          });
        }
      }
    }
    return rows;
  },
  defiFaults(doc) {
    const chains = chainOf(doc);
    return ((doc.reading && doc.reading.faults) || []).map((f) => ({
      portefeuille: f.wallet, ou: [f.protocol ? named(PROTOCOL, f.protocol) : "", f.chain ? named(chains, f.chain) : ""].filter(Boolean).join(", "), raison: REASON[f.reason] || f.reason,
    }));
  },
  defiWallets(doc) {
    const chains = chainOf(doc);
    return (doc.wallets || []).map((w) => ({ nom: w.name, adresse: `${w.address.slice(0, 6)}…${w.address.slice(-4)}`, chaines: w.chains.map((c) => named(chains, c)).join(", ") }));
  },
};

export const defiReads = {
  "defi-stats": [["defi"], (d) => defiShape.defiStats(d)],
  "defi-positions": [["defi"], (d) => defiShape.defiPositions(d)],
  "defi-lines": [["defi", "accounts"], (d, a) => defiShape.defiLines(d, a)],
  "defi-faults": [["defi"], (d) => defiShape.defiFaults(d)],
  "defi-wallets": [["defi"], (d) => defiShape.defiWallets(d)],
};

const CHAIN_FIELD = "sur_";

export const defiWrites = {
  "defi-now": ["defi-read", () => ({})],
  "defi-settings": ["defi-set", (d) => ({ enabled: d.enabled === true, protocols: ["aave-v3", "morpho"].filter((p) => d[p] === true) })],
  "defi-wallet": ["defi-set", (d) => {
    const chains = Object.keys(d).filter((k) => k.startsWith(CHAIN_FIELD) && d[k] === true).map((k) => k.slice(CHAIN_FIELD.length));
    return { wallet: { address: String(d.address).trim(), chains, ...(d.label ? { label: String(d.label).trim() } : {}) } };
  }],
  "defi-remove": ["defi-set", (d) => ({ remove: d.address })],
};

export const defiConfirm = {
  "defi-remove": () => "Retirer ce portefeuille ? La dernière lecture est effacée avec lui ; vos cryptos ne bougent pas.",
};

// The tab's panels from the engine's answer to `defi` (null when it could not be read); `removal` is pages.js's form of one choice.
export function defiPanels(doc, removal) {
  const d = doc || { enabled: false, protocols: ["aave-v3"], wallets: [], chains: [{ id: "ethereum", label: "Ethereum" }], reading: null };
  const ready = d.enabled && d.wallets.length > 0;
  const panels = {};
  panels.defiStats = {
    kind: "stat", title: "Mes positions DeFi", rows: { verb: "defi-stats" },
    help: "À part du Bilan et du Risque : rien ici n'entre dans votre patrimoine net. Lecture seule : l'app ne signe rien et n'envoie aucun ordre. Calcul indicatif, pas un conseil.",
    ...(ready ? { actions: [{ verb: "defi-now", label: "Lire maintenant" }] } : {}),
  };
  panels.defiPositions = {
    title: "Positions", rows: { verb: "defi-positions" },
    columns: [{ key: "ou", title: "Où" }, { key: "chaine", title: "Chaîne" }, { key: "portefeuille", title: "Portefeuille" }, { key: "depots", title: "Dépôts", ...EUR },
      { key: "dettes", title: "Dettes", ...EUR }, { key: "net", title: "Net", ...EUR }, { key: "sante", title: "Santé", num: true, digits: 2 }, { key: "baisse", title: "Baisse avant liquidation", ...PCT }],
    sorts: ["baisse", "net"], empty: ready ? "Aucune position lue." : "Ajoutez une adresse publique, puis allumez la lecture.",
    help: "La baisse est celle de toute la garantie, la dette ne bougeant pas. Sous 1, la santé permet une liquidation. Une case vide : pas de prix pour ce jeton, ou pas de dette.",
  };
  panels.defiLines = {
    title: "Jeton par jeton", rows: { verb: "defi-lines" },
    columns: [{ key: "sens", title: "Sens" }, { key: "jeton", title: "Jeton" }, { key: "ou", title: "Où" }, { key: "quantite", title: "Quantité", num: true, digits: 4 }, { key: "eur", title: "Valeur", ...EUR },
      { key: "taux", title: "Taux sur un an", num: true, unit: "%", digits: 2 }, { key: "base", title: "Calculé sur" }, { key: "bilan", title: "Aussi dans le Bilan ?" }],
    empty: "Rien à montrer pour l'instant.",
    help: "« Aussi dans le Bilan ? » nomme les comptes où vous avez saisi la même crypto. Si c'est le même argent, ne l'ajoutez pas au total du Bilan : il y est déjà. Récompenses versées dans un autre jeton non comptées.",
  };
  if (d.reading && d.reading.faults.length) {
    panels.defiFaults = {
      title: "Ce qui n'a pas pu être lu", rows: { verb: "defi-faults" },
      columns: [{ key: "portefeuille", title: "Portefeuille" }, { key: "ou", title: "Où" }, { key: "raison", title: "Raison" }],
    };
  }
  panels.defiSettings = {
    kind: "form", title: "Lecture", submit: { verb: "defi-settings" }, submitLabel: "Enregistrer", wide: false,
    schema: { type: "object", properties: {
      enabled: { type: "boolean", title: "Autoriser la lecture" },
      "aave-v3": { type: "boolean", title: "Aave v3", description: "Le serveur d'un nœud public apprend vos adresses et votre adresse IP." },
      morpho: { type: "boolean", title: "Morpho", description: "Le serveur de Morpho les apprend aussi." },
    } },
    value: { enabled: d.enabled, "aave-v3": d.protocols.includes("aave-v3"), morpho: d.protocols.includes("morpho") },
    help: "Rien n'est demandé tant que la lecture n'est pas autorisée, et ensuite seulement quand vous cliquez sur « Lire maintenant ».",
  };
  panels.defiWallet = {
    kind: "form", title: "Ajouter un portefeuille", submit: { verb: "defi-wallet" }, submitLabel: "Ajouter", wide: false,
    schema: { type: "object", required: ["address"], properties: {
      address: { type: "string", title: "Adresse publique", pattern: "^\\s*0x[0-9a-fA-F]{40}\\s*$", description: "0x suivi de 40 caractères. Jamais une clé privée ni une phrase de récupération." },
      label: { type: "string", title: "Nom", maxLength: 40 },
      ...Object.fromEntries(d.chains.map((c) => [CHAIN_FIELD + c.id, { type: "boolean", title: c.label }])),
    } },
    value: { [`${CHAIN_FIELD}ethereum`]: true },
    help: "La même adresse, saisie de nouveau, remplace la précédente.",
  };
  if (d.wallets.length) {
    panels.defiWallets = { title: "Portefeuilles lus", rows: { verb: "defi-wallets" }, wide: false,
      columns: [{ key: "nom", title: "Nom" }, { key: "adresse", title: "Adresse" }, { key: "chaines", title: "Chaînes" }] };
    panels.defiRemove = removal("Retirer un portefeuille", "address", { values: d.wallets.map((w) => w.address), labels: Object.fromEntries(d.wallets.map((w) => [w.address, w.name])) },
      "defi-remove", "L'adresse n'est plus lue.");
  }
  return panels;
}
