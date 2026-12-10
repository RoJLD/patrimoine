// The engine's runner (src/server/engine.ts) on Node's own test runner, no dependency: GitHub's CI runs it
// (`node --test tests/server/*.spec.ts`). First against a stand-in engine, then against the real one on the invented
// fixtures of tests/fixtures (the Python job installs it first).
import assert from "node:assert/strict";
import { copyFileSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import { createEngine, findRepo, VERBS } from "../../src/server/engine.ts";

const here = dirname(fileURLToPath(import.meta.url));
const repo = findRepo(here);
const fake = (mode: string, extra: Record<string, unknown> = {}) =>
  createEngine({ command: process.execPath, prefix: [join(here, "fake-engine.mjs")], repo, env: { ...process.env, FAKE_MODE: mode }, ...extra });

describe("the engine's runner, on a stand-in", () => {
  it("finds the repo from src/server or dist", () => {
    assert.equal(findRepo(join(repo, "src", "server")), repo);
    assert.equal(findRepo(join(repo, "dist")), repo);
  });

  it("runs the verb with its flags and --data, in the repo, src first on PYTHONPATH, UTF-8", async () => {
    const r = await fake("echo", { dataDir: "D" })({ verb: "summary", args: ["--at", "2026-06-30"] });
    assert.ok(r.ok);
    const doc = r.doc as { argv: string[]; cwd: string; pythonpath: string; utf8: string; note: string };
    assert.deepEqual(doc.argv, ["summary", "--data", "D", "--at", "2026-06-30"]);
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

  it("says an answer that is not JSON, or too large", async () => {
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

  it("knows the engine's seven verbs", () => {
    assert.deepEqual([...VERBS], ["summary", "history", "allocation", "loans", "income", "goals", "snapshot-add"]);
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

  it("fails loud on a data folder without a group", async () => {
    const empty = mkdtempSync(join(tmpdir(), "patrimoine-empty-"));
    try {
      const r = await createEngine({ dataDir: empty })({ verb: "summary", args: ["--offline"] });
      assert.equal((r as { kind: string }).kind, "failed");
    } finally {
      rmSync(empty, { recursive: true, force: true });
    }
  });
});
