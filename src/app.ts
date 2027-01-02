// Patrimoine's routes on the hub kit's server. The kit's Node entry (src/node/server.ts, installed with the kit and
// git-ignored) imports createApp and adds its own routes after these. Each route is one of src/server/api.ts's: the
// health route and one per engine verb, never a catch-all, so the kit's own /api/ routes stay reachable.
import { linksRoutes } from "@hub/web-kit/links/node";
import { Hono } from "hono";
import type { ContentfulStatusCode } from "hono/utils/http-status";
import { ROUTES, handleApi } from "./server/api.ts";
import { createEngine, findRepo, type Engine } from "./server/engine.ts";
import { afterAnswer, APP, LINKS } from "./server/links.ts";

/** What a file served without its own Cache-Control gets: the browser asks again (a 304 when unchanged), so a new
 * page, script or style reaches it after an update instead of a copy its heuristic cache kept. */
export const STATIC_CACHE = "no-cache";

export function createApp(engine: Engine = createEngine({ warm: true })): Hono {
  const app = new Hono();
  // Mounted at the root by the kit's server before its static files, this runs around them too: a GET or HEAD
  // answered with no Cache-Control (the static files: the page, pages.js, the kit's ui/) is marked no-cache. The API
  // keeps its own no-store, the service worker its no-cache.
  app.use("*", async (c, next) => {
    await next();
    if ((c.req.method === "GET" || c.req.method === "HEAD") && !c.res.headers.has("Cache-Control")) c.header("Cache-Control", STATIC_CACHE);
  });
  for (const route of ROUTES) {
    app.all(route.path, async (c) => {
      const body = c.req.method === "POST" ? await c.req.text() : undefined;
      const res = await handleApi(engine, route, {
        method: c.req.method,
        query: new URL(c.req.url).searchParams,
        ...(body === undefined ? {} : { body }),
      });
      c.header("Cache-Control", "no-store");
      if (res.allow) c.header("Allow", res.allow);
      return c.json(res.body, res.status as ContentfulStatusCode);
    });
  }
  // What the owner said of each exchange with another app: GET and POST /api/app/links, for this computer's own page alone.
  const root = findRepo(import.meta.dirname);
  app.route("/", linksRoutes({ app: APP, links: LINKS, root, onAnswer: (link, allowed) => afterAnswer(engine, link, allowed) }));
  return app;
}
