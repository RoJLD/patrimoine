// The app's API (src/server/api.ts) on Node's own test runner, no dependency: GitHub's CI runs it
// (`node --test tests/server/*.spec.ts`). The engine is a stand-in that records its calls: the routes check the
// request, pass it on and give the engine's answer back, computing nothing.
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { handleApi, health, MAX_BODY, ROUTES, type Route } from "../../src/server/api.ts";
import { VERBS, WRITES, type Engine, type EngineCall, type EngineResult } from "../../src/server/engine.ts";

function recorder(result: EngineResult = { ok: true, doc: { verb: "x", note: "pas un conseil" } }) {
  const calls: EngineCall[] = [];
  const engine: Engine = (call) => {
    calls.push(call);
    return Promise.resolve(result);
  };
  return { engine, calls };
}

const route = (path: string): Route => {
  const r = ROUTES.find((x) => x.path === path);
  assert.ok(r, path);
  return r;
};
const get = (query = "") => ({ method: "GET", query: new URLSearchParams(query) });

describe("the routes", () => {
  it("are the health route and one per engine verb, the writes the POSTs", () => {
    assert.deepEqual(ROUTES.map((r) => r.path), ["/api/health", ...VERBS.map((v) => `/api/${v}`)]);
    const writes = ["import-read", "snapshot-add", "snapshot-refresh", "account-add", "account-set", "income-add", "goal-set", "loan-set", "income-remove", "goal-remove", "loan-remove", "collect-set", "source-set", "personal-set", "crypto-add", "crypto-remove", "defi-set", "defi-read"];
    assert.deepEqual(ROUTES.filter((r) => r.method === "POST").map((r) => r.verb), writes);
    assert.deepEqual([...WRITES], writes);
  });

  it("answer the hub's health check without running the engine", async () => {
    const { engine, calls } = recorder();
    const res = await handleApi(engine, route("/api/health"), get());
    assert.deepEqual(res, { status: 200, body: { ok: true, app: "patrimoine" } });
    assert.deepEqual(health(), { ok: true, app: "patrimoine" });
    assert.equal(calls.length, 0);
  });

  for (const verb of VERBS.filter((v) => !WRITES.includes(v))) {
    it(`GET /api/${verb} runs the verb and gives its JSON back as it is`, async () => {
      const { engine, calls } = recorder();
      const res = await handleApi(engine, route(`/api/${verb}`), get());
      assert.deepEqual(res, { status: 200, body: { verb: "x", note: "pas un conseil" } });
      assert.deepEqual(calls, [{ verb, args: [] }]);
    });
  }

  it("turns the query into the verb's flags", async () => {
    const { engine, calls } = recorder();
    await handleApi(engine, route("/api/loans"), get("at=2026-06-30&root=alex&offline=1&schedule=true"));
    assert.deepEqual(calls[0]?.args, ["--at", "2026-06-30", "--root", "alex", "--offline", "--schedule"]);
    await handleApi(engine, route("/api/summary"), get("offline=0&schedule=false"));
    assert.deepEqual(calls[1]?.args, []);
  });

  it("refuse a bad query before the engine runs", async () => {
    const { engine, calls } = recorder();
    for (const q of ["at=30/06/2026", "root=-x", "root=a%20b", "offline=maybe", "trade=1", "at=2026-06-30&at=2026-06-29"]) {
      const res = await handleApi(engine, route("/api/summary"), get(q));
      assert.equal(res.status, 400, q);
      assert.equal((res.body as { error: string }).error, "bad-request");
    }
    assert.equal(calls.length, 0);
  });

  it("refuse the wrong method with its Allow", async () => {
    const { engine, calls } = recorder();
    assert.deepEqual(await handleApi(engine, route("/api/summary"), { method: "POST", query: new URLSearchParams(), body: "{}" }), {
      status: 405,
      body: { error: "method-not-allowed", message: "/api/summary takes GET" },
      allow: "GET",
    });
    assert.equal((await handleApi(engine, route("/api/snapshot-add"), get())).allow, "POST");
    assert.equal(calls.length, 0);
  });
});

describe("snapshot-add", () => {
  const post = (body: string | undefined, query = "") => ({ method: "POST", query: new URLSearchParams(query), ...(body === undefined ? {} : { body }) });

  it("passes the body on stdin, its flags with it", async () => {
    const { engine, calls } = recorder();
    const res = await handleApi(engine, route("/api/snapshot-add"), post('{ "date": "2026-05-31", "lines": [] }', "offline=1"));
    assert.equal(res.status, 200);
    assert.deepEqual(calls, [{ verb: "snapshot-add", args: ["--offline"], stdin: '{"date":"2026-05-31","lines":[]}' }]);
  });

  it("takes an empty body as {} (today, priced now)", async () => {
    const { engine, calls } = recorder();
    await handleApi(engine, route("/api/snapshot-add"), post(undefined));
    assert.equal(calls[0]?.stdin, "{}");
  });

  it("refuses a body that is not a JSON object, or too large", async () => {
    const { engine, calls } = recorder();
    for (const body of ["{", "[]", "null", "3"]) assert.equal((await handleApi(engine, route("/api/snapshot-add"), post(body))).status, 400, body);
    assert.equal((await handleApi(engine, route("/api/snapshot-add"), post(`{"pad":"${"x".repeat(MAX_BODY)}"}`))).status, 413);
    assert.equal(calls.length, 0);
  });

  for (const verb of ["income-add", "goal-set", "loan-set", "income-remove", "goal-remove", "loan-remove", "collect-set", "source-set", "personal-set", "crypto-add", "crypto-remove", "defi-set", "defi-read"] as const) {
    it(`${verb} is a write of the same shape: POST, its body on stdin, a GET refused`, async () => {
      const { engine, calls } = recorder();
      const res = await handleApi(engine, route(`/api/${verb}`), post('{ "id": "g1" }'));
      assert.equal(res.status, 200);
      assert.deepEqual(calls, [{ verb, args: [], stdin: '{"id":"g1"}' }]);
      assert.equal((await handleApi(engine, route(`/api/${verb}`), get())).status, 405);
      assert.equal((await handleApi(engine, route(`/api/${verb}`), post("[1]"))).status, 400);
    });
  }
});

describe("the engine's failures", () => {
  const cases: [EngineResult, number, string][] = [
    [{ ok: false, kind: "unavailable", message: "no python" }, 503, "engine-unavailable"],
    [{ ok: false, kind: "failed", message: "FileNotFoundError: group.yaml", code: 1 }, 502, "engine-failed"],
    [{ ok: false, kind: "timeout", message: "late" }, 504, "engine-timeout"],
    [{ ok: false, kind: "bad-output", message: "not JSON" }, 502, "engine-bad-output"],
  ];
  for (const [result, status, error] of cases) {
    it(`${result.ok ? "" : result.kind} answers ${status}, loud`, async () => {
      const res = await handleApi(recorder(result).engine, route("/api/summary"), get());
      assert.equal(res.status, status);
      assert.equal((res.body as { error: string }).error, error);
      assert.equal((res.body as { message: string }).message, result.ok ? "" : result.message);
    });
  }
});
