// The « DeFi » tab (web/defi.js), through the pages' document: its rows, its forms' bodies and when it offers to read.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

const { doneText, pageSpec, runtime } = await import(new URL("../../web/pages.js", import.meta.url).href);

const WALLET = `0x${"a1".repeat(20)}`;
const CHAINS = [{ id: "ethereum", label: "Ethereum" }, { id: "base", label: "Base" }];
const OFF = { verb: "defi", enabled: false, protocols: ["aave-v3"], wallets: [], chains: CHAINS, reading: null };
const line = (symbol: string, over = {}) => ({ symbol, asset: "0x1", amount: 2, value_eur: 2000, yearly_rate: 0.0202, rate_basis: "now", collateral: false, ...over });
const READ = { ...OFF, enabled: true, protocols: ["aave-v3", "morpho"], wallets: [{ name: "Test", address: WALLET, chains: ["ethereum", "base"] }],
  reading: { v: 1, read_at: "2026-07-01T08:05:09Z", complete: false, net_eur: 1550, faults: [{ wallet: "Test", chain: "base", protocol: null, reason: "the node does not answer" }, { wallet: "Test", chain: null, protocol: "morpho", reason: "the API does not answer" }],
    positions: [
      { wallet: "Test", chain: "ethereum", protocol: "aave-v3", market: null, supplied_eur: 2000, borrowed_eur: 500, net_eur: 1500, health_factor: 3.2, fall_to_liquidation: 0.6875,
        supplied: [line("WETH", { collateral: true })], borrowed: [line("USDC", { value_eur: 500 })] },
      { wallet: "Test", chain: "ethereum", protocol: "morpho-vault", market: "vUSDC", supplied_eur: null, borrowed_eur: 0, net_eur: null, health_factor: null, fall_to_liquidation: null,
        supplied: [line("USDC", { value_eur: null, yearly_rate: null, rate_basis: "seven_days" })], borrowed: [] }] } };
const ACCOUNTS = { verb: "accounts", from: "snapshot", entities: [{ id: "alex", name: "Alex" }], accounts: [
  { id: "w", label: "Portefeuille", kind: "crypto_wallet", entity_id: "alex", entity_name: "Alex", lines: [{ instrument: "ETH/EUR", asset_class: "crypto" }] },
  { id: "b", label: "Courtier", kind: "cto", entity_id: "alex", entity_name: "Alex", lines: [{ instrument: "USDC", asset_class: "equity" }] }] };

function server(defi: unknown) {
  const posted: unknown[] = [];
  const fetch = (url: string, init: { body?: string } = {}) => {
    if (init.body) posted.push([url, JSON.parse(init.body)]);
    return Promise.resolve(new Response(JSON.stringify(url.endsWith("accounts") ? ACCOUNTS : defi)));
  };
  return { posted, fetch };
}
const rows = async (verb: string, defi: unknown = READ) => (await runtime({ fetch: server(defi).fetch }).call(verb)).out;
const tab = (defi: unknown) => (pageSpec({ accounts: ACCOUNTS, defi }).panels as unknown as Record<string, { actions?: { verb: string }[]; value?: Record<string, unknown> }>);

describe("the DeFi tab", () => {
  it("offers to read only once reading is allowed and a wallet is named", () => {
    assert.equal(tab(OFF).defiStats?.actions, undefined);
    assert.equal(tab({ ...OFF, enabled: true }).defiStats?.actions, undefined);
    assert.deepEqual(tab(READ).defiStats?.actions?.map((a) => a.verb), ["defi-now"]);
    assert.equal(tab(OFF).defiRemove, undefined);
    assert.deepEqual(tab(null).defiSettings?.value, { enabled: false, "aave-v3": true, morpho: false });
  });

  it("shows each position, the closest liquidation, and says what is missing", async () => {
    const stats = await rows("defi-stats");
    assert.deepEqual(stats.map((s: { value: unknown }) => s.value), [1550, 68.8, "01/07/2026 à 08:05"]);
    assert.match(stats[0].label, /incomplet/);
    const [aave, vault] = await rows("defi-positions");
    assert.deepEqual(aave, { ou: "Aave v3", chaine: "Ethereum", portefeuille: "Test", depots: 2000, dettes: 500, net: 1500, sante: 3.2, baisse: 68.8 });
    assert.deepEqual([vault.ou, vault.depots, vault.net, vault.baisse], ["Coffre Morpho · vUSDC", null, null, null]);
    assert.deepEqual((await rows("defi-faults")).map((f: { ou: string }) => f.ou), ["Base", "Morpho"]);
    assert.equal((await rows("defi-faults"))[0].raison, "le nœud public ne répond pas");
    assert.equal((await rows("defi-wallets"))[0].adresse, "0xa1a1…a1a1");
    assert.deepEqual(await rows("defi-positions", OFF), []);
    assert.equal((await rows("defi-stats", OFF))[0].unit, "lecture éteinte");
  });

  it("names the accounts that hold the same crypto, and never for a debt or a share", async () => {
    const lines = await rows("defi-lines");
    assert.deepEqual(lines.map((l: Record<string, unknown>) => [l.sens, l.jeton, l.taux, l.base, l.bilan]),
      [["Garantie", "WETH", 2.02, "l'instant", "Portefeuille"], ["Dette", "USDC", 2.02, "l'instant", ""], ["Dépôt", "USDC", null, "inconnu", ""]]);
  });

  it("posts what each form says, and asks before a wallet is removed", async () => {
    const { fetch, posted } = server(READ);
    const rt = runtime({ fetch, confirm: () => true });
    await rt.call("defi-settings", { enabled: true, "aave-v3": true });
    await rt.call("defi-wallet", { address: ` ${WALLET} `, label: " Test ", sur_ethereum: true, sur_base: false });
    await rt.call("defi-remove", { address: WALLET });
    await rt.call("defi-now");
    assert.deepEqual(posted, [["/api/defi-set", { enabled: true, protocols: ["aave-v3"] }], ["/api/defi-set", { wallet: { address: WALLET, chains: ["ethereum"], label: "Test" } }],
      ["/api/defi-set", { remove: WALLET }], ["/api/defi-read", {}]]);
    assert.equal((await runtime({ fetch, confirm: () => false }).call("defi-remove", { address: WALLET })).ok, false);
    assert.match(doneText("defi-now", READ), /en partie/);
    assert.equal(doneText("defi-now", { reading: { faults: [] } }), "✓ Lu.");
  });
});
