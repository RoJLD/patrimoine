// The routes as the kit's server mounts them (src/app.ts on Hono). Bound to the kit: it runs where the kit is laid
// (`pnpm test` after `hub.ps1 adopt patrimoine -Apply` and `install.ps1 -Apply`, and the hub's local CI, job
// kit-test); GitHub's CI runs the same routes without Hono in tests/server/api.spec.ts.
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { buildServer } from "@hub/web-kit/server/node";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createApp, STATIC_CACHE } from "../src/app.ts";
import { linkedRoot } from "@hub/web-kit/links/node";
import { createEngine, findRepo, type Engine, type EngineCall } from "../src/server/engine.ts";

function recorder(): { engine: Engine; calls: EngineCall[] } {
  const calls: EngineCall[] = [];
  return { calls, engine: (call) => (calls.push(call), Promise.resolve({ ok: true, doc: { verb: call.verb } })) };
}

afterEach(() => void vi.unstubAllEnvs());

describe("the exchanges with the owner's other apps", () => {
  const GIVEN = { from: "patrimoine", to: "valeur-contre-cours", topic: "patrimoine/positions" };
  const answer = (app: ReturnType<typeof createApp>, link: object, allowed: boolean) =>
    app.request("http://127.0.0.1:8840/api/app/links", {
      method: "POST",
      headers: { "content-type": "application/json", host: "127.0.0.1:8840", origin: "http://127.0.0.1:8840" },
      body: JSON.stringify({ ...link, allowed }),
    });

  it("are asked, kept, then written at once after a yes alone", async () => {
    const home = mkdtempSync(join(tmpdir(), "patrimoine-links-"));
    vi.stubEnv("BRAIN_HOME", home);
    vi.stubEnv("HUB_DATA", "");
    try {
      const { engine, calls } = recorder();
      const app = createApp(engine);
      const asked = await app.request("http://127.0.0.1:8840/api/app/links", { headers: { host: "127.0.0.1:8840" } });
      expect(((await asked.json()) as { links: { state: string }[] }).links.map((l) => l.state)).toEqual(["asked", "asked", "asked"]);
      expect((await answer(app, GIVEN, true)).status).toBe(200);
      expect(linkedRoot(GIVEN)).toBe(join(home, "app-shared"));
      expect(calls).toEqual([{ verb: "accounts", args: ["--offline"] }]);
      expect((await answer(app, GIVEN, false)).status).toBe(200);
      expect((await answer(app, { from: "budget", to: "patrimoine", topic: "budget/mois" }, true)).status).toBe(200);
      expect(linkedRoot(GIVEN)).toBeNull();
      expect(calls).toHaveLength(1);
    } finally {
      rmSync(home, { recursive: true, force: true });
    }
  });
});

describe("app", () => {
  it("answers the hub's health check on /api/health", async () => {
    const res = await createApp(recorder().engine).request("/api/health");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ ok: true, app: "patrimoine" });
    expect(res.headers.get("cache-control")).toBe("no-store");
  });

  it("runs a verb with the query's flags", async () => {
    const { engine, calls } = recorder();
    const res = await createApp(engine).request("/api/summary?at=2026-06-30&offline=1");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ verb: "summary" });
    expect(calls).toEqual([{ verb: "summary", args: ["--at", "2026-06-30", "--offline"] }]);
  });

  it("posts a snapshot's body to the engine's stdin", async () => {
    const { engine, calls } = recorder();
    const res = await createApp(engine).request("/api/snapshot-add", { method: "POST", body: '{"date":"2026-05-31"}' });
    expect(res.status).toBe(200);
    expect(calls[0]?.stdin).toBe('{"date":"2026-05-31"}');
  });

  it("refuses the wrong method with its Allow, and a bad query", async () => {
    const app = createApp(recorder().engine);
    const wrong = await app.request("/api/snapshot-add");
    expect(wrong.status).toBe(405);
    expect(wrong.headers.get("allow")).toBe("POST");
    expect((await app.request("/api/goals?at=tomorrow")).status).toBe(400);
  });

  it("leaves other /api/ paths to the kit's routes", async () => {
    expect((await createApp(recorder().engine).request("/api/hub/dev")).status).toBe(404);
  });

  it("serves the real engine's figures on the invented fixtures, and its failure loud", async () => {
    const repo = findRepo(import.meta.dirname);
    const data = mkdtempSync(join(tmpdir(), "patrimoine-app-"));
    try {
      for (const name of ["group.yaml", "prices.yaml", "fx.yaml", "target.yaml"]) copyFileSync(join(repo, "tests", "fixtures", name), join(data, name));
      const app = createApp(createEngine({ dataDir: data }));
      const res = await app.request("/api/summary?offline=1&at=2026-06-30");
      expect(res.status).toBe(200);
      expect(await res.json()).toMatchObject({ verb: "summary", from: "group.yaml", net_worth_eur: 151000 });
      const missing = await createApp(createEngine({ dataDir: join(data, "nowhere") })).request("/api/goals?offline=1");
      expect(missing.status).toBe(502);
      expect(await missing.json()).toMatchObject({ error: "engine-failed" });
    } finally {
      rmSync(data, { recursive: true, force: true });
    }
  }, 30_000);

  it("marks the static files the kit's server serves no-cache, and leaves the API's no-store", async () => {
    // The kit's own server, as src/node/server.ts builds it, on a web root of the test's (inside the repo: the kit
    // serves a root relative to the working folder, which cannot cross drives).
    const repo = findRepo(import.meta.dirname);
    mkdirSync(join(repo, "data"), { recursive: true });
    const web = mkdtempSync(join(repo, "data", "web-"));
    try {
      writeFileSync(join(web, "pages.js"), "export const v = 1;\n");
      writeFileSync(join(web, "sw.js"), "// sw\n");
      const server = buildServer({ routes: createApp(recorder().engine), port: 8840, webRoot: web });
      const get = (path: string) => server.request(`http://127.0.0.1:8840${path}`, { headers: { host: "127.0.0.1:8840" } });
      const page = await get("/pages.js");
      expect(page.status).toBe(200);
      expect(page.headers.get("cache-control")).toBe(STATIC_CACHE);
      expect((await get("/sw.js")).headers.get("cache-control")).toBe("no-cache");
      expect((await get("/api/health")).headers.get("cache-control")).toBe("no-store");
    } finally {
      rmSync(web, { recursive: true, force: true });
    }
  });
});
