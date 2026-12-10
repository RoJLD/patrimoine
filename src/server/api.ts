// The app's API (spec-patrimoine-app-v1 §4): the health route and one route per engine verb. A route checks its
// request, turns it into the verb's flags and passes it to the engine; the engine's JSON comes back as it is. Nothing
// is computed here. No web framework, so GitHub's CI tests it with Node alone; src/app.ts mounts it on the kit's server.
import { VERBS, type Engine, type EngineFailure, type Verb } from "./engine.ts";

export const APP_ID = "patrimoine";
/** The largest body snapshot-add takes: one snapshot of a household is far below it. */
export const MAX_BODY = 1024 * 1024;

export interface Route {
  path: string;
  method: "GET" | "POST";
  /** The engine's verb; null for the health route, which runs no engine. */
  verb: Verb | null;
}

export const ROUTES: readonly Route[] = [
  { path: "/api/health", method: "GET", verb: null },
  ...VERBS.map((verb): Route => ({ path: `/api/${verb}`, method: verb === "snapshot-add" ? "POST" : "GET", verb })),
];

export interface ApiRequest {
  method: string;
  query: URLSearchParams;
  body?: string;
}

export interface ApiResponse {
  status: number;
  body: unknown;
  /** The Allow header of a 405. */
  allow?: string;
}

/** What the hub's health check reads (GET /api/health, the manifest's server.health). */
export function health(): { ok: true; app: string } {
  return { ok: true, app: APP_ID };
}

const DATE = /^\d{4}-\d{2}-\d{2}$/;
// An entity id: never a leading dash, so it is never read as a flag.
const ID = /^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$/;
const FLAGS = new Set(["offline", "schedule"]);

function bad(message: string): ApiResponse {
  return { status: 400, body: { error: "bad-request", message } };
}

/** The verb's flags from the query: at (YYYY-MM-DD), root (an entity id), offline and schedule (1 or true). */
export function flagsOf(query: URLSearchParams): string[] | ApiResponse {
  const args: string[] = [];
  for (const key of new Set(query.keys())) {
    const values = query.getAll(key);
    if (values.length > 1) return bad(`${key} is given more than once`);
    const v = values[0] ?? "";
    if (key === "at") {
      if (!DATE.test(v)) return bad("at is a date, YYYY-MM-DD");
      args.push("--at", v);
    } else if (key === "root") {
      if (!ID.test(v)) return bad("root is an entity id (letters, digits, _ . -)");
      args.push("--root", v);
    } else if (FLAGS.has(key)) {
      if (v === "1" || v === "true") args.push(`--${key}`);
      else if (v !== "0" && v !== "false") return bad(`${key} is 1, true, 0 or false`);
    } else return bad(`unknown parameter ${key} (at, root, offline, schedule)`);
  }
  return args;
}

const FAILURE_STATUS: Record<EngineFailure, number> = { unavailable: 503, failed: 502, timeout: 504, "bad-output": 502 };

export async function handleApi(engine: Engine, route: Route, req: ApiRequest): Promise<ApiResponse> {
  if (req.method !== route.method && !(route.method === "GET" && req.method === "HEAD")) {
    return { status: 405, body: { error: "method-not-allowed", message: `${route.path} takes ${route.method}` }, allow: route.method };
  }
  if (route.verb === null) return { status: 200, body: health() };
  const args = flagsOf(req.query);
  if (!Array.isArray(args)) return args;
  let stdin: string | undefined;
  if (route.verb === "snapshot-add") {
    const text = req.body ?? "";
    if (Buffer.byteLength(text, "utf8") > MAX_BODY) return { status: 413, body: { error: "too-large", message: `the body is over ${MAX_BODY} bytes` } };
    let parsed: unknown;
    try {
      parsed = JSON.parse(text === "" ? "{}" : text);
    } catch {
      return bad("the body is not JSON");
    }
    if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) return bad("the body is a JSON object: {date?, lines?, liabilities?}");
    stdin = JSON.stringify(parsed);
  }
  const r = await engine({ verb: route.verb, args, ...(stdin === undefined ? {} : { stdin }) });
  if (r.ok) return { status: 200, body: r.doc };
  return { status: FAILURE_STATUS[r.kind], body: { error: `engine-${r.kind}`, message: r.message, ...(r.code === undefined ? {} : { code: r.code }) } };
}
