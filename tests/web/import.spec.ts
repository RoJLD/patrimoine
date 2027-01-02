// The import's panel (web/import.js), its parts without a DOM: what a file's lines become once reviewed, what is refused
// before anything is sent, and the runtime's two verbs. The panel itself is tried in a browser. Every figure is invented.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

const { base64, fileNotes, keptLines, refusal, reviewed } = await import(new URL("../../web/import.js", import.meta.url).href);
const { IMPORT_PANEL, pageSpec, runtime } = await import(new URL("../../web/pages.js", import.meta.url).href);

const share = (more = {}, line = {}) => ({
  change: "changed", label: "WORLD FUND", before: { quantity: 100, price: 20 }, notes: [],
  line: { account_id: "alex_pea", instrument: "CW8", quantity: 120, asset_class: "equity", price: 25, currency: "EUR", price_source: "relevé CSV", price_date: "2026-01-14", ...line }, ...more,
});
const gone = { change: "gone", label: "", before: { quantity: 5 }, notes: ["gone"], line: { account_id: "alex_pea", instrument: "OLD", quantity: 0, asset_class: "equity" } };
const cash = (quantity: number | null) => ({ change: "changed", label: "", before: { quantity: 900 }, notes: [], line: { account_id: "alex_bank", instrument: "EUR", quantity, asset_class: "cash", price: 1, currency: "EUR" } });

describe("the lines reviewed", () => {
  it("go as the file gives them when nothing is changed, a line gone left alone", () => {
    const items = [reviewed(share()), reviewed(gone)];
    assert.deepEqual(items.map((i) => i.kept), [true, false]);
    assert.equal(items[0].moved, "100 → 120");
    assert.deepEqual(keptLines(items), [share().line]);
    items[1].kept = true;
    assert.equal(keptLines(items)[1].quantity, 0);
  });

  it("take what the owner types, with a comma, and a corrected price is the owner's", () => {
    const item = reviewed(share());
    Object.assign(item.values, { quantity: "1 120,5", price: "26,5", cost: "1 900" });
    const [line] = keptLines([item]);
    assert.deepEqual([line.quantity, line.price, line.cost_basis, line.price_source, line.price_date], [1120.5, 26.5, 1900, "manuel", undefined]);
  });

  it("keep what a line cost when the file is silent, and say it is unknown when the engine asked", () => {
    assert.equal("cost_basis" in keptLines([reviewed(share())])[0], false);
    assert.equal(keptLines([reviewed(share({ notes: ["cost-asked"] }, { cost_basis: null }))])[0].cost_basis, null);
  });

  it("are refused by name when something is missing, not a number, or given twice", () => {
    assert.throws(() => keptLines([reviewed(cash(null))]), /EUR : il manque le solde/);
    assert.throws(() => keptLines([reviewed(share({}, { price: undefined }))]), /CW8 : il manque le prix/);
    assert.throws(() => keptLines([reviewed(share({}, { quantity: null }))]), /CW8 : il manque la quantité/);
    const wrong = reviewed(share());
    wrong.values.quantity = "douze";
    assert.throws(() => keptLines([wrong]), /« douze » n'est pas un nombre/);
    assert.throws(() => keptLines([reviewed(share()), reviewed(share())]), /deux lignes cochées/);
  });
});

describe("what the panel says", () => {
  it("names why a file is not read, and what to check in one that is", () => {
    assert.match(refusal({ why: "unknown-columns", columns: ["Alpha", "Beta"] }), /Colonnes lues : Alpha, Beta\./);
    assert.match(refusal({ why: "pdf" }), /OFX ou en CSV/);
    const notes = fileNotes({ notes: ["no-balance"], skipped: [3, 9], file_date: "2026-01-14", date: "2026-01-20" });
    assert.equal(notes.length, 3);
    assert.match(notes[1], /3, 9/);
    assert.match(notes[2], /14\/01\/2026/);
  });
});

describe("the file and the verbs", () => {
  it("is sent whole in base64, whatever its bytes", () => {
    const bytes = Uint8Array.from({ length: 20_000 }, (_, i) => i % 256);
    assert.deepEqual(new Uint8Array(Buffer.from(base64(bytes), "base64")), bytes);
  });

  it("is read without the page being built again; the lines kept are merged and it is", async () => {
    const calls: { url: string; body: unknown }[] = [];
    const written: string[] = [];
    const fetch = (url: string, init: { body: string }) => (calls.push({ url, body: JSON.parse(init.body) }), Promise.resolve(new Response("{}")));
    const rt = runtime({ fetch, onWrite: (verb: string) => written.push(verb) });
    assert.ok((await rt.call("import-read", { account_id: "a", content: "eA==" })).ok);
    assert.deepEqual(written, []);
    assert.ok((await rt.call("import-save", { date: "2026-01-20", lines: [cash(5).line] })).ok);
    assert.deepEqual(written, ["import-save"]);
    assert.deepEqual(calls, [
      { url: "/api/import-read", body: { account_id: "a", content: "eA==" } },
      { url: "/api/snapshot-add", body: { date: "2026-01-20", merge: true, lines: [cash(5).line] } }]);
  });

  it("has its panel in Comptes only when an account can take a file", () => {
    const view = (kind: string) => pageSpec({ accounts: { from: "snapshot", entities: [], accounts: [{ id: "a", label: "A", kind, entity_name: "Alex", lines: [] }] } });
    assert.ok(view("bank").panels[IMPORT_PANEL] && view("bank").tabs.find((t: { id: string }) => t.id === "comptes").panels.includes(IMPORT_PANEL));
    assert.equal(view("real_estate").panels[IMPORT_PANEL], undefined);
  });
});
