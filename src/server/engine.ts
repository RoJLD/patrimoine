// The engine's runner: a few Python processes kept loaded (src/patrimoine/worker.py), each answering one request at a time
// what `python -m patrimoine api <verb> [flags]` would, a write's body on stdin (spec-patrimoine-app-v1 §4). The server computes nothing: it passes the request
// on and the engine's answer back. No web framework and no dependency, so GitHub's CI tests it with Node alone.
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { existsSync } from "node:fs";
import { delimiter, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// The reads, then the writes (a JSON body on stdin): python -m patrimoine api's VERBS and WRITES, in its order.
export const VERBS = [
  "summary", "history", "allocation", "exposure", "loans", "income", "goals", "accounts", "collect", "tax", "personal", "crypto-sales", "defi",
  "import-read", "snapshot-add", "snapshot-refresh", "account-add", "account-set", "income-add", "goal-set", "loan-set", "income-remove", "goal-remove", "loan-remove", "collect-set", "source-set", "personal-set", "crypto-add", "crypto-remove", "defi-set", "defi-read",
] as const;
export type Verb = (typeof VERBS)[number];
export const WRITES: readonly Verb[] = ["import-read", "snapshot-add", "snapshot-refresh", "account-add", "account-set", "income-add", "goal-set", "loan-set", "income-remove", "goal-remove", "loan-remove", "collect-set", "source-set", "personal-set", "crypto-add", "crypto-remove", "defi-set", "defi-read"];

export interface EngineCall {
  verb: Verb;
  args: string[];
  stdin?: string;
}

export type EngineFailure = "unavailable" | "failed" | "timeout" | "bad-output";

export type EngineResult =
  | { ok: true; doc: unknown }
  | { ok: false; kind: EngineFailure; message: string; code?: number | null };

export type Engine = (call: EngineCall) => Promise<EngineResult>;

export interface EngineOptions {
  /** The Python to run: PATRIMOINE_PYTHON, else the .venv setup.mjs made, else python (python3 off Windows). */
  command?: string;
  /** What the command runs, the engine kept loaded: ["-m", "patrimoine.worker"]. */
  prefix?: string[];
  /** The repo: the engine's working folder, its src/ put first on PYTHONPATH. */
  repo?: string;
  /** --data for every call; without it, the engine's own data home (PATRIMOINE_DATA, else <BRAIN_HOME>/app-data). */
  dataDir?: string;
  /** How long a call may run, four minutes by default: the first reading of a price source can be slow, never silent. */
  timeoutMs?: number;
  /** How many engines are kept loaded at most, three by default. */
  workers?: number;
  /** Loads the first one at once, so the first page finds it ready. */
  warm?: boolean;
  /** The largest answer read, 16 MiB by default. */
  maxOutput?: number;
  env?: Record<string, string | undefined>;
}

/** The nearest folder up from `from` holding pyproject.toml: the repo, from src/server/ (the sources) or dist/ (the bundle). */
export function findRepo(from: string): string {
  for (let dir = from; ; dir = dirname(dir)) {
    if (existsSync(join(dir, "pyproject.toml"))) return dir;
    if (dirname(dir) === dir) return from;
  }
}

/** The Python of the .venv setup.mjs made (its mark says so: a developer's own .venv is left alone), when there is one. */
export function venvPython(repo: string, platform: string = process.platform): string | undefined {
  const file = platform === "win32" ? join(repo, ".venv", "Scripts", "python.exe") : join(repo, ".venv", "bin", "python");
  return existsSync(file) && existsSync(join(repo, ".venv", ".hub-pyproject.sha256")) ? file : undefined;
}

function lastLine(text: string): string {
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  return lines[lines.length - 1] ?? "";
}

export function createEngine(opts: EngineOptions = {}): Engine {
  const env = opts.env ?? process.env;
  const repo = opts.repo ?? findRepo(dirname(fileURLToPath(import.meta.url)));
  const command = opts.command ?? env.PATRIMOINE_PYTHON ?? venvPython(repo) ?? (process.platform === "win32" ? "python" : "python3");
  const prefix = opts.prefix ?? ["-m", "patrimoine.worker"];
  const timeoutMs = opts.timeoutMs ?? 240_000;
  const maxOutput = opts.maxOutput ?? 16 * 1024 * 1024;
  const src = join(repo, "src");
  const childEnv = {
    ...env,
    PYTHONPATH: env.PYTHONPATH ? src + delimiter + env.PYTHONPATH : src,
    // UTF-8 both ways, whatever the console's code page: the engine's notes are French.
    PYTHONUTF8: "1",
    PYTHONIOENCODING: "utf-8",
  };
  const failed = (err: string, code: number | null): EngineResult => ({ ok: false, kind: "failed", message: lastLine(err) || `the engine exited with ${code}`, code });
  const late: EngineResult = { ok: false, kind: "timeout", message: `the engine did not answer within ${timeoutMs} ms` };
  const parsed = (out: string): EngineResult => {
    try {
      return { ok: true, doc: JSON.parse(out) };
    } catch {
      return { ok: false, kind: "bad-output", message: "the engine's answer is not JSON" };
    }
  };

  // The engines kept loaded (src/patrimoine/worker.py): loading the modules is most of a call, and a page asks for a
  // dozen. One call at a time each, `workers` of them at most; a call goes to the first one free, never to one still loading,
  // which takes longer than most answers. A price source that is slow to answer holds one, not the page. The others are let go once nothing was asked for a minute, one stays.
  const limit = opts.workers ?? 3;
  const pool: Worker[] = [];
  const queue: { call: EngineCall; resolve: (r: EngineResult) => void }[] = [];
  let quiet: NodeJS.Timeout | undefined;

  interface Worker {
    child: ChildProcessWithoutNullStreams;
    /** Its modules are loaded: it said so on its first line. */
    ready: boolean;
    /** Takes the answer of the call it holds; none when it is free. */
    settle?: ((r: EngineResult) => void) | undefined;
    /** Stops it, its call answered so; another takes its place at the next call. */
    end: (r: EngineResult) => void;
  }

  // Without a call, a worker never keeps the server (or a test) from ending; its standard input then closes, and it ends too.
  const hold = (w: Worker, on: boolean): void => {
    for (const h of [w.child, w.child.stdin, w.child.stdout, w.child.stderr] as unknown as { ref?: () => void; unref?: () => void }[]) {
      if (on) h.ref?.();
      else h.unref?.();
    }
  };

  const drop = (w: Worker): void => {
    const i = pool.indexOf(w);
    if (i >= 0) pool.splice(i, 1);
  };

  const open = (): Worker => {
    const child = spawn(command, prefix, { cwd: repo, env: childEnv, windowsHide: true, stdio: ["pipe", "pipe", "pipe"] });
    let chunks: Buffer[] = [];
    let length = 0;
    let err = "";
    let ended = false;
    const end = (r: EngineResult): void => {
      if (ended) return;
      ended = true;
      clearTimeout(loading);
      drop(w);
      child.kill();
      if (w.settle) w.settle(r);
      else if (!w.ready) {
        // it never loaded: one waiting call says so, rather than wait for ever
        queue.shift()?.resolve(r);
        next();
      }
    };
    const w: Worker = { child, ready: false, end };
    const loading = setTimeout(() => end(late), timeoutMs);
    pool.push(w);
    child.on("error", (e) => end({ ok: false, kind: "unavailable", message: `the engine could not start (${command}): ${e.message}` }));
    child.on("close", (code) => end(failed(err, code)));
    child.stdin.on("error", () => undefined);
    child.stderr.on("data", (b: Buffer) => {
      err = (err + b.toString("utf8")).slice(-65_536);
    });
    child.stdout.on("data", (b: Buffer) => {
      chunks.push(b);
      length += b.length;
      if (length > maxOutput) return end({ ok: false, kind: "bad-output", message: `the engine's answer is over ${maxOutput} bytes` });
      if (b[b.length - 1] !== 10) return; // an answer is one line, and the next call waits for it
      const line = Buffer.concat(chunks).toString("utf8");
      chunks = [];
      length = 0;
      // trimmed: Windows ends its lines with \r\n
      if (!w.ready && line.trim() === '{"ready": true}') {
        w.ready = true;
        clearTimeout(loading);
        hold(w, false);
        return next();
      }
      let a: { code: number; out: string; err: string };
      try {
        a = JSON.parse(line);
      } catch {
        return end({ ok: false, kind: "bad-output", message: "the engine's answer is not JSON" });
      }
      w.settle?.(a.code === 0 ? parsed(a.out) : failed(a.err, a.code));
    });
    return w;
  };

  const next = (): void => {
    while (queue.length) {
      const w = pool.find((x) => x.ready && !x.settle);
      if (!w) break;
      const { call, resolve } = queue.shift()!;
      const timer = setTimeout(() => w.end(late), timeoutMs);
      w.settle = (r) => {
        clearTimeout(timer);
        w.settle = undefined;
        hold(w, false);
        resolve(r);
        next();
      };
      hold(w, true);
      w.child.stdin.write(JSON.stringify({ argv: ["api", call.verb, ...(opts.dataDir ? ["--data", opts.dataDir] : []), ...call.args], stdin: call.stdin ?? "" }) + "\n");
    }
    // One more for each call left waiting, as far as the limit: whichever is free first takes it.
    while (pool.length < limit && pool.filter((x) => !x.ready).length < queue.length) open();
    clearTimeout(quiet);
    quiet = setTimeout(() => {
      for (const w of pool.filter((x) => x.ready && !x.settle).slice(1)) {
        drop(w);
        w.child.stdin.end();
      }
    }, 60_000);
    quiet.unref();
  };

  if (opts.warm) open();
  return (call) =>
    new Promise((resolve) => {
      queue.push({ call, resolve });
      next();
    });
}
