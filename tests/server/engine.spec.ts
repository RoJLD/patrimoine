// The engine's runner (src/server/engine.ts) on Node's own test runner, no dependency: GitHub's CI runs it
// (`node --test tests/server/*.spec.ts`). First against a stand-in engine, then against the real one on the invented
// fixtures of tests/fixtures (the Python job installs it first).
import assert from "node:assert/strict";
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import { createEngine, findRepo, venvPython, VERBS } from "../../src/server/engine.ts";

const here = dirname(fileURLToPath(import.meta.url));
const repo = findRepo(here);
const fake = (mode: string, extra: Record<string, unknown> = {}) =>
  createEngine({ command: process.execPath, prefix: [join(here, "fake-engine.mjs")], repo, env: { ...process.env, FAKE_MODE: mode }, ...extra });

describe("the engine's runner, on a stand-in", () => {
  it("finds the repo from src/server or dist", () => {
    assert.equal(findRepo(join(repo, "src", "server")), repo);
    assert.equal(findRepo(join(repo, "dist")), repo);
  });

  it("takes the .venv setup.mjs made, never a developer's own", () => {
    const dir = mkdtempSync(join(tmpdir(), "venv-"));
    try {
      assert.equal(venvPython(dir), undefined);
      for (const [platform, ...path] of [["linux", "bin", "python"], ["win32", "Scripts", "python.exe"]] as const) {
        const file = join(dir, ".venv", ...path);
        mkdirSync(dirname(file), { recursive: true });
        writeFileSync(file, "");
        assert.equal(venvPython(dir, platform), undefined);
        writeFileSync(join(dir, ".venv", ".hub-pyproject.sha256"), "");
        assert.equal(venvPython(dir, platform), file);
        rmSync(join(dir, ".venv", ".hub-pyproject.sha256"));
      }
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });

  it("runs the verb with its flags and --data, in the repo, src first on PYTHONPATH, UTF-8", async () => {
    const r = await fake("echo", { dataDir: "D" })({ verb: "summary", args: ["--at", "2026-06-30"] });
    assert.ok(r.ok);
    const doc = r.doc as { argv: string[]; cwd: string; pythonpath: string; utf8: string; note: string };
    assert.deepEqual(doc.argv, ["api", "summary", "--data", "D", "--at", "2026-06-30"]);
    assert.equal(doc.cwd, repo);
    assert.ok(doc.pythonpath.startsWith(join(repo, "src")));
    assert.equal(doc.utf8, "1");
    assert.equal(doc.note, "pas un conseil");
  });

  it("passes snapshot-add's body on stdin", async () => {
    const r = await fake("echo")({ verb: "snapshot-add", args: [], stdin: '{"date":"2026-05-31"}' });
    assert.ok(r.ok);
    assert.equal((r.doc as { stdin: string }).stdin, '{"date":"2026-05-31"}');
  });

  it("says the engine failed, with the last line it wrote", async () => {
    const r = await fake("fail")({ verb: "summary", args: [] });
    assert.deepEqual(r, { ok: false, kind: "failed", message: "FileNotFoundError: group.yaml", code: 1 });
  });

  it("keeps the engine loaded from one call to the next, a few at most", async () => {
    const engine = fake("echo", { workers: 2 });
    const pid = async (): Promise<number> => ((await engine({ verb: "summary", args: [] })) as { doc: { pid: number } }).doc.pid;
    const first = await pid();
    assert.equal(await pid(), first);
    const used = new Set(await Promise.all(Array.from({ length: 8 }, pid)));
    assert.ok(used.has(first) && used.size <= 2);
  });

  it("gives the waiting calls to the engine already loaded, not to one still loading", async () => {
    const dir = mkdtempSync(join(tmpdir(), "first-"));
    try {
      const engine = fake("slow-start", { env: { ...process.env, FAKE_MODE: "slow-start", FAKE_FIRST: join(dir, "first") } });
      assert.ok((await engine({ verb: "summary", args: [] })).ok);
      const t = Date.now();
      await Promise.all(Array.from({ length: 6 }, () => engine({ verb: "income", args: [] })));
      assert.ok(Date.now() - t < 1000, `${Date.now() - t} ms`);
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });

  it("says an engine that never loads, to each call", async () => {
    const engine = fake("never-ready", { workers: 2, timeoutMs: 300 });
    const rs = await Promise.all([1, 2, 3].map(() => engine({ verb: "income", args: [] })));
    assert.deepEqual(rs.map((r) => (r as { kind: string }).kind), ["timeout", "timeout", "timeout"]);
  });

  it("answers the other calls while one is slow, then replaces the engine it stopped", async () => {
    const engine = fake("slow-once", { workers: 2, timeoutMs: 1500 });
    const slow = engine({ verb: "loans", args: [] });
    for (const r of await Promise.all([1, 2, 3].map(() => engine({ verb: "income", args: [] })))) assert.ok(r.ok);
    assert.equal(((await slow) as { kind: string }).kind, "timeout");
    assert.ok((await engine({ verb: "income", args: [] })).ok);
  });

  it("says an engine that stopped by itself, and starts another for the next call", async () => {
    const engine = fake("crash");
    for (let i = 0; i < 2; i++) assert.deepEqual(await engine({ verb: "summary", args: [] }), { ok: false, kind: "failed", message: "MemoryError", code: 3 });
  });

  it("says an answer that is not JSON, or too large", async () => {
    assert.equal(((await fake("noise")({ verb: "goals", args: [] })) as { kind: string }).kind, "bad-output");
    assert.equal(((await fake("garbage")({ verb: "goals", args: [] })) as { kind: string }).kind, "bad-output");
    assert.equal(((await fake("big", { maxOutput: 100 })({ verb: "goals", args: [] })) as { kind: string }).kind, "bad-output");
  });

  it("stops an engine that does not answer in time", async () => {
    const r = await fake("sleep", { timeoutMs: 300 })({ verb: "loans", args: [] });
    assert.equal((r as { kind: string }).kind, "timeout");
  });

  it("says when the engine cannot start", async () => {
    const r = await createEngine({ command: join(repo, "no-such-python"), repo })({ verb: "summary", args: [] });
    assert.equal((r as { kind: string }).kind, "unavailable");
  });

  it("knows the engine's verbs, the reads then the writes", () => {
    assert.deepEqual([...VERBS], ["summary", "history", "allocation", "exposure", "loans", "income", "goals", "accounts", "collect", "tax", "personal", "crypto-sales", "defi", "import-read", "snapshot-add", "snapshot-refresh", "account-add", "account-set", "income-add", "goal-set", "loan-set", "income-remove", "goal-remove", "loan-remove", "collect-set", "source-set", "personal-set", "crypto-add", "crypto-remove", "defi-set", "defi-read"]);
  });
});

describe("the engine's runner, on the real engine", () => {
  const data = mkdtempSync(join(tmpdir(), "patrimoine-engine-"));
  for (const name of ["group.yaml", "prices.yaml", "fx.yaml", "target.yaml"]) copyFileSync(join(repo, "tests", "fixtures", name), join(data, name));
  after(() => rmSync(data, { recursive: true, force: true }));
  const engine = createEngine({ dataDir: data });

  it("answers summary from the invented group, priced offline", async () => {
    const r = await engine({ verb: "summary", args: ["--offline", "--at", "2026-06-30"] });
    assert.ok(r.ok, JSON.stringify(r));
    const doc = r.doc as { verb: string; from: string; net_worth_eur: number; note: string };
    assert.equal(doc.verb, "summary");
    assert.equal(doc.from, "group.yaml");
    assert.equal(doc.net_worth_eur, 151000);
    assert.match(doc.note, /pas un conseil/);
  });

  it("writes a snapshot from stdin, then history reads it", async () => {
    const added = await engine({ verb: "snapshot-add", args: ["--offline", "--at", "2026-06-30"], stdin: '{"date":"2026-05-31"}' });
    assert.ok(added.ok, JSON.stringify(added));
    assert.equal((added.doc as { file: string }).file, "snapshots/2026-05-31.yaml");
    const hist = await engine({ verb: "history", args: [] });
    assert.ok(hist.ok, JSON.stringify(hist));
    assert.deepEqual((hist.doc as { points: { net_worth_eur: number }[] }).points.map((p) => p.net_worth_eur), [151000]);
  });

  it("merges an account's line into the date's snapshot, then lists the accounts", async () => {
    const line = { account_id: "alex_bank", instrument: "EUR", quantity: 5000, asset_class: "cash", price: 1 };
    const added = await engine({ verb: "snapshot-add", args: ["--offline"], stdin: JSON.stringify({ date: "2026-06-30", merge: true, lines: [line] }) });
    assert.ok(added.ok, JSON.stringify(added));
    assert.equal((added.doc as { merged_into: string }).merged_into, "2026-05-31");
    const acc = await engine({ verb: "accounts", args: [] });
    assert.ok(acc.ok, JSON.stringify(acc));
    const bank = (acc.doc as { accounts: { id: string; value_eur: number }[] }).accounts.find((a) => a.id === "alex_bank");
    assert.equal(bank?.value_eur, 5000);
  });

  it("writes a goal, and a bad one fails on one readable line", async () => {
    const goal = { id: "g1", label: "Cible", target_net_worth_eur: 200000, by: "2030-12-31" };
    const ok = await engine({ verb: "goal-set", args: [], stdin: JSON.stringify(goal) });
    assert.ok(ok.ok, JSON.stringify(ok));
    const bad = await engine({ verb: "goal-set", args: [], stdin: JSON.stringify({ ...goal, by: "someday" }) });
    assert.equal((bad as { kind: string }).kind, "failed");
    assert.match((bad as { message: string }).message, /^patrimoine api goal-set: by: /);
  });

  it("fails loud on a data folder without a group", async () => {
    const empty = mkdtempSync(join(tmpdir(), "patrimoine-empty-"));
    try {
      const r = await createEngine({ dataDir: empty })({ verb: "summary", args: ["--offline"] });
      assert.equal((r as { kind: string }).kind, "failed");
      assert.match((r as { message: string }).message, /missing file .*group\.yaml/);
    } finally {
      rmSync(empty, { recursive: true, force: true });
    }
  });
});
