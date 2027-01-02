// A stand-in for `python -m patrimoine.worker`, for tests/server/engine.spec.ts: one request a line, one answer a line. It
// answers what it was given (its arguments, its stdin, its process, its working folder and environment), or fails the way
// FAKE_MODE asks.
/* global process, setTimeout */
import { existsSync, writeFileSync } from "node:fs";
import { createInterface } from "node:readline";

const mode = process.env.FAKE_MODE ?? "echo";
const reply = (/** @type {Record<string, unknown>} */ answer) => process.stdout.write(JSON.stringify({ code: 0, out: "", err: "", ...answer }) + "\n");

// "slow-start": the first one is ready at once, the next ones after two seconds (the test's folder keeps count)
const first = process.env.FAKE_FIRST;
const wait = mode === "slow-start" && first && existsSync(first) ? 2000 : 0;
if (first) writeFileSync(first, "");
if (mode !== "never-ready") setTimeout(() => process.stdout.write('{"ready": true}\r\n'), wait);

createInterface({ input: process.stdin }).on("line", (line) => {
  const { argv, stdin } = JSON.parse(line);
  if (mode === "fail") return reply({ code: 1, err: "Traceback (most recent call last):\n  File \"api.py\"\nFileNotFoundError: group.yaml\n" });
  if (mode === "crash") {
    process.stderr.write("MemoryError\n");
    process.exitCode = 3;
    return process.stdin.destroy();
  }
  if (mode === "garbage") return reply({ out: "not json" });
  if (mode === "noise") return process.stdout.write("not an answer\n");
  if (mode === "big") return reply({ out: JSON.stringify({ pad: "x".repeat(4096) }) });
  // "slow-once": a price source that hangs on loans, the other verbs answered
  if (mode === "sleep" || (mode === "slow-once" && argv[1] === "loans")) return setTimeout(() => reply({ out: "{}" }), 10_000);
  reply({
    out: JSON.stringify({
      argv, stdin, pid: process.pid, cwd: process.cwd(),
      pythonpath: process.env.PYTHONPATH, utf8: process.env.PYTHONUTF8, note: "pas un conseil",
    }),
  });
});
