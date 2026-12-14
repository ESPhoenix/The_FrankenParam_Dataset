import { db, json, handle } from "../../server/db.js";

// GET /api/stats -> { enabled, votes: {CODE: n}, downloads: {CODE: n} }
export const onRequestGet = handle(async ({ env }) => {
  const d = await db(env);
  const [v, dl] = await d.batch([
    d.prepare("SELECT code, COUNT(*) AS n FROM votes GROUP BY code"),
    d.prepare("SELECT code, SUM(n) AS n FROM downloads GROUP BY code"),
  ]);
  const toMap = (r) => Object.fromEntries(r.results.map((x) => [x.code, x.n]));
  return json({ enabled: true, votes: toMap(v), downloads: toMap(dl) }, 200, { "Cache-Control": "public, max-age=30" });
});
