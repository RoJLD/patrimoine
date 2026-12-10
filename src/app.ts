// Patrimoine's routes on the hub kit's server. The kit's Node entry (src/node/server.ts, installed with the kit and
// git-ignored) imports createApp and adds its own routes after these. Each route is one of src/server/api.ts's: the
// health route and one per engine verb, never a catch-all, so the kit's own /api/ routes stay reachable.
import { Hono } from "hono";
import type { ContentfulStatusCode } from "hono/utils/http-status";
import { ROUTES, handleApi } from "./server/api.ts";
import { createEngine, type Engine } from "./server/engine.ts";

export function createApp(engine: Engine = createEngine()): Hono {
  const app = new Hono();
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
  return app;
}
