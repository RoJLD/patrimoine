// What follows an answer on an exchange with another app (src/server/links.ts), on Node alone.
import assert from "node:assert/strict";
import { it } from "node:test";
import type { Engine, EngineCall } from "../../src/server/engine.ts";
import { afterAnswer } from "../../src/server/links.ts";

it("writes the files after a yes to what Patrimoine gives, and only then", async () => {
  const calls: EngineCall[] = [];
  const engine: Engine = (call) => (calls.push(call), Promise.resolve({ ok: true, doc: {} }));
  await afterAnswer(engine, { from: "patrimoine" }, false);
  await afterAnswer(engine, { from: "budget" }, true);
  assert.deepEqual(calls, []);
  await afterAnswer(engine, { from: "patrimoine" }, true);
  assert.deepEqual(calls, [{ verb: "accounts", args: ["--offline"] }]);
});

it("says that the files could not be written", async () => {
  const engine: Engine = () => Promise.resolve({ ok: false, kind: "failed", message: "no group.yaml" });
  await assert.rejects(afterAnswer(engine, { from: "patrimoine" }, true), /no group.yaml/);
});
