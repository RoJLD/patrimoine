// A stand-in for `python -m patrimoine api`, for tests/server/engine.spec.ts: it answers what it was given (its
// arguments, its stdin, its working folder and environment), or fails the way FAKE_MODE asks.
/* global process, setTimeout */
const mode = process.env.FAKE_MODE ?? "echo";
let stdin = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (d) => {
  stdin += d;
});
process.stdin.on("end", () => {
  if (mode === "fail") {
    process.stderr.write("Traceback (most recent call last):\n  File \"api.py\"\nFileNotFoundError: group.yaml\n");
    process.exit(1);
  }
  if (mode === "garbage") {
    process.stdout.write("not json");
    return;
  }
  if (mode === "big") {
    process.stdout.write(JSON.stringify({ pad: "x".repeat(4096) }));
    return;
  }
  if (mode === "sleep") {
    setTimeout(() => process.stdout.write("{}"), 10_000);
    return;
  }
  process.stdout.write(
    JSON.stringify({
      argv: process.argv.slice(2),
      stdin,
      cwd: process.cwd(),
      pythonpath: process.env.PYTHONPATH,
      utf8: process.env.PYTHONUTF8,
      note: "pas un conseil",
    }),
  );
});
