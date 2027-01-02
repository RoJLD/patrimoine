// The four pages' document (web/pages.js) read by the hub kit's own page reader and form check (ui/page.js,
// ui/hubui.js, ui/hubui-forms.js). Bound to the kit: it runs where the kit is laid (`pnpm test`, the hub's local CI, job kit-test);
// GitHub's CI checks the document and its runtime without the kit in tests/web/pages.spec.ts.
import { readFileSync } from "node:fs";
import { runInThisContext } from "node:vm";
import { describe, expect, it } from "vitest";

// The kit's UI files are classic scripts: run as such, as the page loads them. web/ is imported by its URL, out of
// the type check (tests/web/pages.spec.ts says why).
for (const file of ["hubui.js", "hubui-forms.js", "page.js"]) runInThisContext(readFileSync(new URL(`../ui/${file}`, import.meta.url), "utf8"), { filename: file });
const { pageSpec } = await import(new URL("../web/pages.js", import.meta.url).href);

interface Hubui {
  page: { read(spec: unknown): { notes: string[]; tabs: { id: string; panels: string[] }[]; panels: { name: string; kind: string; known: boolean }[] } };
  form: { check(schema: unknown, data: unknown): { valid: boolean; errors: Record<string, string> } };
}
const hubui = (globalThis as unknown as { hubui: Hubui }).hubui;

const ACCOUNTS = {
  entities: [{ id: "alex", name: "Alex", kind: "personne_physique" }],
  accounts: [{ id: "alex_bank", label: "Cash", kind: "bank", entity_id: "alex", entity_name: "Alex", currency: "EUR", value_eur: 1, lines: [] }],
  asset_classes: ["crypto", "stablecoin", "equity", "cash", "real_estate", "fund", "other"],
};

describe("the pages, read by the kit", () => {
  it("are a hubui.page/v1 document the kit reads without a note", () => {
    for (const spec of [pageSpec({ accounts: ACCOUNTS }), pageSpec(null, { problem: "missing file group.yaml" })]) {
      const page = hubui.page.read(spec);
      expect(page.notes).toEqual([]);
      expect(page.tabs.map((t) => t.id)).toEqual(["bilan", "risque", "defi", "comptes", "immobilier", "revenus", "perso"]);
      expect(page.panels.every((p) => p.known)).toBe(true);
    }
  });

  it("have forms the kit's check accepts filled and refuses empty", () => {
    const panels = pageSpec({ accounts: ACCOUNTS }, { today: "2026-07-01" }).panels as Record<string, { schema: unknown }>;
    const ok = hubui.form.check(panels.entry?.schema, { date: "2026-07-01", account_id: "alex_bank", instrument: "EUR", quantity: 10, asset_class: "cash", currency: "EUR" });
    expect(ok).toEqual({ valid: true, errors: {} });
    expect(Object.keys(hubui.form.check(panels.loanEntry?.schema, {}).errors).sort()).toEqual(["entity_id", "id", "label", "months", "principal", "rate_pct", "start"]);
    expect(hubui.form.check(panels.goalEntry?.schema, { id: "-x", label: "x", target: 1, by: "2030-01-01" }).errors.id).toBeTruthy();
  });

  it("start with a form the kit reads and checks", () => {
    const spec = pageSpec({ accounts: { from: null, entities: [], accounts: [] } });
    const page = hubui.page.read(spec);
    expect(page.notes).toEqual([]);
    expect(page.panels.every((p) => p.known)).toBe(true);
    expect(hubui.form.check(spec.panels.start.schema, { owner: "Alex", label: "Livret", kind: "bank", currency: "EUR" })).toEqual({ valid: true, errors: {} });
    expect(Object.keys(hubui.form.check(spec.panels.start.schema, {}).errors).sort()).toEqual(["kind", "label", "owner"]);
    expect(hubui.form.check(spec.panels.start.schema, { owner: " ", label: "Livret", kind: "bank" }).valid).toBe(false);
  });

  it("have removal forms that take one of the choices offered, and refuse an empty one", () => {
    const record = { date: "2026-03-05", entity_id: "alex", kind: "rent", amount: 10, currency: "EUR" };
    const docs = { accounts: ACCOUNTS, income: { records: [record] }, goals: { goals: [{ id: "g1", label: "Cible" }] } };
    const panels = pageSpec(docs).panels as Record<string, { schema: { properties: Record<string, { enum?: string[] }> } }>;
    const choice = panels.incomeRemove?.schema.properties.record?.enum?.[0];
    expect(JSON.parse(choice ?? "{}")).toEqual(record);
    expect(hubui.form.check(panels.incomeRemove?.schema, { record: choice }).valid).toBe(true);
    expect(hubui.form.check(panels.goalRemove?.schema, { id: "g1" }).valid).toBe(true);
    expect(hubui.form.check(panels.loanRemove?.schema, {}).valid).toBe(false);
  });
});
