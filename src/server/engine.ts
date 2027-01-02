// The engine's runner: one Python process per request, `python -m patrimoine api <verb> [flags]`, its JSON document on
// stdout, a write's body on stdin (spec-patrimoine-app-v1 §4). The server computes nothing: it passes the request
// on and the engine's answer back. No web framework and no dependency, so GitHub's CI tests it with Node alone.
import { spawn } from "node:child_process";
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
  /** What comes before the verb: ["-m", "patrimoine", "api"]. */
  prefix?: string[];
  /** The repo: the engine's working folder, its src/ put first on PYTHONPATH. */
  repo?: string;
  /** --data for every call; without it, the engine's own data home (PATRIMOINE_DATA, else <BRAIN_HOME>/app-data). */
  dataDir?: string;
  /** How long a call may run, four minutes by default: the first reading of a price source can be slow, never silent. */
  timeoutMs?: number;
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
  const prefix = opts.prefix ?? ["-m", "patrimoine", "api"];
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
  return (call) =>
    new Promise<EngineResult>((resolve) => {
      const args = [...prefix, call.verb, ...(opts.dataDir ? ["--data", opts.dataDir] : []), ...call.args];
      let settled = false;
      const done = (r: EngineResult): void => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        resolve(r);
      };
      const out: Buffer[] = [];
      const err: Buffer[] = [];
      let outLen = 0;
      let errLen = 0;
      let over = false;
      const child = spawn(command, args, { cwd: repo, env: childEnv, windowsHide: true, stdio: ["pipe", "pipe", "pipe"] });
      const timer = setTimeout(() => {
        child.kill();
        done({ ok: false, kind: "timeout", message: `the engine did not answer within ${timeoutMs} ms` });
      }, timeoutMs);
      child.on("error", (e) => {
        done({ ok: false, kind: "unavailable", message: `the engine could not start (${command}): ${e.message}` });
      });
      child.stdout.on("data", (b: Buffer) => {
        outLen += b.length;
        if (outLen > maxOutput) {
          over = true;
          child.kill();
        } else out.push(b);
      });
      child.stderr.on("data", (b: Buffer) => {
        if (errLen < 65_536) {
          err.push(b);
          errLen += b.length;
        }
      });
      child.on("close", (code) => {
        if (over) return done({ ok: false, kind: "bad-output", message: `the engine's answer is over ${maxOutput} bytes` });
        if (code !== 0) {
          const message = lastLine(Buffer.concat(err).toString("utf8")) || `the engine exited with ${code}`;
          return done({ ok: false, kind: "failed", message, code });
        }
        try {
          done({ ok: true, doc: JSON.parse(Buffer.concat(out).toString("utf8")) });
        } catch {
          done({ ok: false, kind: "bad-output", message: "the engine's answer is not JSON" });
        }
      });
      // A verb that reads no stdin may exit before the write ends: its EPIPE is not an error.
      child.stdin.on("error", () => undefined);
      child.stdin.end(call.stdin ?? "");
    });
}
