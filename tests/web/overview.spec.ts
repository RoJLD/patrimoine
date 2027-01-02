// What the top of the Bilan shows (web/overview.js), from the engine's answers. Invented figures.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

const { overview } = await import(new URL("../../web/overview.js", import.meta.url).href);

const SUMMARY = { net_worth_eur: 150, gross_assets_eur: 200, liabilities_eur: 50, as_of: "2026-12-31", unpriced: [], by_asset_class: { cash: 50, real_estate: 150, equity: 0 } };
const point = (date: string, v: number) => ({ date, net_worth_eur: v });

describe("the top of the Bilan", () => {
  it("keeps the engine's amounts, the classes in their own order and their shares", () => {
    const d = overview(SUMMARY, { points: [] }, { accounts: [{ id: "a", label: "Cash", kind: "bank", value_eur: 50, lines: [] }] });
    assert.equal(d.net, 150);
    assert.deepEqual(d.classes.map((c: { id: string; share: number }) => [c.id, c.share]), [["real_estate", 0.75], ["cash", 0.25]]);
    assert.equal(d.accounts[0].main, "cash");
    assert.equal(d.since, null);
    assert.equal(d.partly, false);
  });
  it("measures the change since a year ago, else since the first point", () => {
    const since = (points: unknown[]) => overview(SUMMARY, { points }, null).since;
    assert.deepEqual(since([point("2025-06-30", 80), point("2025-12-31", 100), point("2026-12-31", 150)]), { date: "2025-12-31", eur: 50 });
    assert.deepEqual(since([point("2026-10-31", 120), point("2026-12-31", 150)]), { date: "2026-10-31", eur: 30 });
  });
  it("says what has no price, and an account held in part", () => {
    const d = overview({ ...SUMMARY, unpriced: [{ name: "XYZ" }] }, null, { accounts: [{ id: "s", label: "Bien", kind: "real_estate", value_eur: 300 }] });
    assert.deepEqual(d.lacking, ["XYZ"]);
    assert.equal(d.partly, true);
  });
});
