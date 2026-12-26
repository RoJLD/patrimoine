// The import of a bank's or a broker's file (wi-patrimoine-imports): the panel « Importer un relevé » of the Comptes tab.
// The file goes to the engine (import-read), which reads it and writes nothing; its lines are shown beside the account's
// own, corrected or left out, and the ones kept are merged into a snapshot like a line typed by hand (snapshot-add).
// The kit's forms have no file field and no list to review: this panel is drawn here, on the kit's styles and buttons.
// What holds no DOM (words, the lines kept, the file's encoding) is exported for Node's test runner.
import { LABELS } from "./pages.js";

// The largest file sent: in base64 it stays under the server's limit for a body (1 MiB).
export const MAX_FILE = 700_000;

const WHY = {
  empty: "Ce fichier est vide.",
  pdf: "Un PDF ne se lit pas ici. Cherchez sur le site de votre banque un téléchargement en OFX ou en CSV.",
  spreadsheet: "Un classeur Excel ne se lit pas ici. Ouvrez-le, puis enregistrez-le en CSV.",
  "no-statement": "Ce fichier OFX ne contient ni solde ni titres.",
  "no-line": "Aucune ligne de ce fichier n'a pu être lue.",
  movements: "Ce fichier liste des ordres ou des opérations sur titres, pas ce que vous détenez. Téléchargez plutôt les positions, ou le portefeuille.",
  "unknown-columns": "Les colonnes de ce fichier ne sont pas reconnues.",
  choose: "Ce fichier contient plusieurs comptes : choisissez celui à importer.",
};
const NOTES = {
  "no-balance": "Ce fichier ne dit pas le solde du compte : recopiez-le depuis le site de votre banque.",
  "no-positions": "Ce fichier ne donne que les espèces, pas les titres.",
  card: "C'est le relevé d'une carte, pas celui d'un compte : vérifiez que son solde n'est pas déjà compté ailleurs.",
  decimal: "Un nombre de ce fichier peut se lire de deux façons (1,234) : vérifiez les quantités et les prix.",
};
const ROW_NOTES = {
  gone: "Absente du fichier. Cochez pour la retirer du compte.",
  twice: "Donnée plusieurs fois dans le fichier : les quantités sont additionnées.",
  value: "Quantité × prix ne donne pas la valeur écrite dans le fichier : vérifiez le prix et la devise.",
  "price-from-value": "Prix calculé : la valeur du fichier divisée par la quantité.",
  "old-price": "Le fichier ne donne pas de prix : l'ancien est gardé, avec sa date.",
  "no-price": "Le fichier ne donne pas de prix : saisissez-le.",
  "cost-currency": "Le prix de revient du fichier n'est pas en euros : il n'est pas repris.",
  "cost-asked": "Vous en détenez plus qu'avant : donnez ce que toute la ligne a coûté, sinon son prix de revient devient inconnu.",
  isin: "Le code ISIN du fichier semble faux.",
  "quantity-asked": "Solde à saisir.",
};
const CHANGE = { new: "Nouvelle", changed: "Modifiée", same: "Même quantité", gone: "Absente" };

const said = (map, code) => map[code] || code;
const shown = (n) => (typeof n === "number" ? n.toLocaleString("fr-FR", { maximumFractionDigits: 8 }) : "");
const typed = (n) => (typeof n === "number" ? String(n).replace(".", ",") : "");
const frenchDay = (iso) => (iso ? iso.split("-").reverse().join("/") : "");

/** Why a file is not read, in the owner's words; the titles seen help to say which bank's file it is. */
export function refusal(doc) {
  const columns = (doc.columns || []).join(", ");
  return said(WHY, doc.why) + (columns ? ` Colonnes lues : ${columns}.` : "");
}

/** What to know of the whole file before keeping its lines. */
export function fileNotes(doc) {
  const out = (doc.notes || []).map((n) => said(NOTES, n));
  if (doc.skipped && doc.skipped.length) out.push(`Lignes du fichier non lues : ${doc.skipped.join(", ")}.`);
  if (doc.file_date && doc.file_date < doc.date) out.push(`Le fichier est du ${frenchDay(doc.file_date)} : ses prix gardent cette date.`);
  return out;
}

/** One line as the panel shows it, with what the owner may change. A line gone is left alone unless ticked. */
export function reviewed(row) {
  const { line, before } = row;
  const cash = line.asset_class === "cash";
  const gone = row.change === "gone";
  return {
    line, gone, cash,
    isNew: row.change === "new",
    kept: !gone,
    tag: said(CHANGE, row.change),
    label: row.label && row.label !== line.instrument ? row.label : "",
    moved: gone ? `${shown(before.quantity)} détenus` : before && before.quantity !== line.quantity && line.quantity !== null ? `${shown(before.quantity)} → ${shown(line.quantity)}` : "",
    notes: (row.notes || []).map((n) => said(ROW_NOTES, n)),
    // cost undefined: the file does not say it, and what was known stays unless something is typed
    values: { instrument: line.instrument, quantity: typed(line.quantity), price: typed(line.price), currency: line.currency || "EUR", cost: typed(line.cost_basis), asset_class: line.asset_class },
  };
}

function amount(text, what, name) {
  const plain = String(text).replace(/[\s\u00a0\u202f]/g, "").replace(",", ".");
  if (plain === "") return null;
  const n = Number(plain);
  if (!Number.isFinite(n)) throw new Error(`${name} : « ${text} » n'est pas un nombre (${what}).`);
  return n;
}

/** The lines to merge: the ones ticked, as the owner left them. Throws, naming the line, when one lacks its quantity. */
export function keptLines(items) {
  const lines = items.filter((i) => i.kept).map((i) => {
    const v = i.values;
    if (i.gone) return { ...i.line, quantity: 0 };
    const name = String(v.instrument).trim();
    if (!name) throw new Error("Une ligne n'a pas de nom.");
    const line = { ...i.line, instrument: name, asset_class: v.asset_class };
    line.quantity = amount(v.quantity, i.cash ? "solde" : "quantité", name);
    if (line.quantity === null) throw new Error(`${name} : il manque ${i.cash ? "le solde" : "la quantité"}.`);
    if (i.cash) return line;
    if (v.price !== typed(i.line.price) || v.currency !== (i.line.currency || "EUR")) {
      line.price = amount(v.price, "prix", name);
      line.currency = String(v.currency).trim().toUpperCase();
      line.price_source = "manuel"; // corrected here: no longer what the file says, nor its day
      delete line.price_date;
    }
    if (line.price === undefined || line.price === null) throw new Error(`${name} : il manque le prix.`);
    if (v.cost !== typed(i.line.cost_basis)) line.cost_basis = amount(v.cost, "prix de revient", name);
    return line;
  });
  const names = lines.map((l) => l.instrument);
  const twice = names.find((n, i) => names.indexOf(n) !== i);
  if (twice) throw new Error(`${twice} : deux lignes cochées portent ce nom.`);
  return lines;
}

/** A file's bytes in base64, by pieces: a call takes a limited number of arguments. */
export function base64(bytes) {
  let text = "";
  for (let i = 0; i < bytes.length; i += 8192) text += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(text);
}

// ---------------------------------------------------------------- the panel

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k in node && k !== "list") node[k] = v; // (an input's list is read only: its attribute names the datalist)
    else node.setAttribute(k, v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

function field(title, input) {
  return el("label", { class: "ui-form-field" }, el("span", {}, title), input);
}

function select(options, value, onchange) {
  const node = el("select", { onchange }, ...options.map(([v, text]) => el("option", { value: v }, text)));
  if (value !== undefined) node.value = value;
  return node;
}

function itemNode(item, classes, count) {
  const v = item.values;
  const text = (key, more = {}) => el("input", { type: "text", value: v[key], oninput: (e) => { v[key] = e.target.value; }, ...more });
  const figure = (key, more = {}) => text(key, { inputMode: "decimal", ...more });
  const fields = item.gone ? [] : item.cash ? [field("Solde", figure("quantity"))] : [
    ...(item.isNew ? [
      field("Nom dans Patrimoine", text("instrument", { maxLength: 64, list: "import-names" })),
      field("Classe d'actif", select(classes.map((c) => [c, LABELS.asset_class[c] || c]), v.asset_class, (e) => { v.asset_class = e.target.value; })),
    ] : []),
    field("Quantité", figure("quantity")),
    field("Prix unitaire", figure("price")),
    field("Devise", text("currency", { maxLength: 3 })),
    field("Prix de revient (€)", figure("cost", { placeholder: item.isNew || item.line.cost_basis === null ? "inconnu" : "gardé" })),
  ];
  const tick = el("input", { type: "checkbox", checked: item.kept, onchange: (e) => { item.kept = e.target.checked; count(); } });
  return el("li", { class: "import-line" },
    el("div", { class: "import-line-head" },
      el("label", { class: "ui-form-check" }, tick, el("b", {}, item.line.instrument)),
      el("span", { class: "tag" }, item.tag),
      item.moved ? el("span", {}, item.moved) : null,
      item.label ? el("span", { class: "mute" }, item.label) : null),
    fields.length ? el("div", { class: "import-fields" }, ...fields) : null,
    ...item.notes.map((n) => el("p", { class: "mute import-note" }, n)));
}

/** Draws the panel in `host`. `accounts` is the engine's accounts view. Gives `say(text)`: what a save says once the page
 * is drawn again. */
export function mountImport(host, rt, accounts) {
  const list = accounts.accounts.filter((a) => a.kind !== "real_estate" && a.kind !== "loan");
  const names = [...new Set(accounts.accounts.flatMap((a) => a.lines.map((l) => l.instrument)))];
  const account = select(list.map((a) => [a.id, `${a.label} (${a.entity_name})`]));
  const file = el("input", { type: "file", accept: ".csv,.ofx,.qfx,.tsv,.txt" });
  const status = el("p", { class: "ui-feedback", role: "status" });
  const review = el("div", { class: "import-review" });
  const go = el("button", { type: "button", class: "btn primary" }, "Lire le fichier");
  const clear = () => { review.replaceChildren(); status.textContent = ""; };
  account.onchange = clear;
  file.onchange = clear;

  let content = null;
  async function ask(more) {
    const res = await rt.call("import-read", { account_id: account.value, content, ...more });
    if (!res.ok) throw new Error(res.err);
    draw(res.out, more);
    if (res.out.why && res.out.why !== "choose") throw new Error(refusal(res.out));
    return res.out.why ? refusal(res.out) : "Rien n'est encore enregistré : relisez, corrigez, puis enregistrez.";
  }
  // Another account of the file, or another day: the file is read again, against the snapshot of that day.
  const again = (more) => hubui.busy(go, () => ask(more), { status, ok: (t) => t, error: (e) => e.message }).catch(() => undefined);

  function draw(doc, asked) {
    review.replaceChildren();
    const pick = doc.statements.length > 1 ? field("Compte dans le fichier", select(
      [["", "Choisir…"], ...doc.statements.map((s) => [String(s.index), [s.hint ? `…${s.hint}` : `n° ${s.index + 1}`, s.currency].filter(Boolean).join(", ")])],
      doc.statement === null ? "" : String(doc.statement), (e) => { if (e.target.value !== "") again({ statement: Number(e.target.value) }); })) : null;
    if (doc.why) {
      if (doc.why === "choose") review.append(pick);
      return;
    }
    const items = doc.rows.map(reviewed);
    const save = el("button", { type: "button", class: "btn primary" });
    const saved = el("p", { class: "ui-feedback", role: "status" });
    const count = () => {
      const n = items.filter((i) => i.kept).length;
      save.textContent = n === 1 ? "Enregistrer la ligne cochée" : `Enregistrer les ${n} lignes cochées`;
      save.disabled = n === 0;
    };
    count();
    hubui.act(save, async () => {
      const res = await rt.call("import-save", { date: doc.date, lines: keptLines(items) });
      if (!res.ok) throw new Error(res.err);
    }, { status: saved, ok: "✓ Enregistré.", error: (e) => e.message });
    const day = el("input", { type: "date", value: doc.date, onchange: (e) => { if (e.target.value) again({ ...asked, statement: doc.statement, date: e.target.value }); } });
    review.append(...[
      el("div", { class: "import-fields" }, ...[field("Date de l'instantané", day), pick].filter(Boolean)),
      ...fileNotes(doc).map((n) => el("p", { class: "import-note" }, n)),
      el("datalist", { id: "import-names" }, ...names.map((n) => el("option", { value: n }))),
      items.length ? el("ul", { class: "import-lines" }, ...items.map((i) => itemNode(i, accounts.asset_classes, count))) : el("p", {}, "Aucune ligne dans ce fichier."),
      items.length ? el("div", { class: "ui-form-actions" }, save, el("button", { type: "button", class: "btn", onclick: clear }, "Abandonner")) : null,
      saved,
    ].filter(Boolean));
  }

  hubui.act(go, async () => {
    const chosen = file.files[0];
    if (!chosen) throw new Error("Choisissez d'abord un fichier.");
    if (chosen.size > MAX_FILE) throw new Error("Ce fichier est trop gros : téléchargez une période plus courte.");
    content = base64(new Uint8Array(await chosen.arrayBuffer()));
    return ask({});
  }, { status, ok: (t) => t, error: (e) => e.message });

  host.replaceChildren(
    el("div", { class: "import-fields" }, field("Compte dans Patrimoine", account), field("Fichier", file)),
    el("div", { class: "ui-form-actions" }, go), status, review);
  return { say: (text) => { status.textContent = text; } };
}
