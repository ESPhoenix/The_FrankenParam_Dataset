import { db, json, handle, HttpError } from "../../../server/db.js";

// Admin views, with header  Authorization: Bearer <ADMIN_TOKEN>
//   GET  /api/admin/reports[?all=1]   open problem reports (all=1 includes resolved)
//   POST /api/admin/reports/<id>/resolve
//   GET  /api/admin/votes             ncAAs ranked by upvotes (re-parameterisation priority)
//   GET  /api/admin/downloads[?days=30]  downloads per ncAA and file type
export const onRequest = handle(async ({ request, env, params }) => {
  const token = (request.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
  if (!env.ADMIN_TOKEN || token !== env.ADMIN_TOKEN) throw new HttpError(401, "unauthorised");
  const d = await db(env);
  const [what, id, action] = params.path || [];
  const url = new URL(request.url);

  if (what === "reports" && request.method === "GET") {
    const all = url.searchParams.get("all") === "1";
    const r = await d
      .prepare(`SELECT id, code, variant, kind, message, email, created, resolved FROM reports ${all ? "" : "WHERE resolved = 0"} ORDER BY created DESC LIMIT 500`)
      .all();
    return json(r.results.map((x) => ({ ...x, created: new Date(x.created).toISOString() })));
  }
  if (what === "reports" && action === "resolve" && request.method === "POST") {
    await d.prepare("UPDATE reports SET resolved = 1 WHERE id = ?").bind(Number(id)).run();
    return json({ ok: true });
  }
  if (what === "votes" && request.method === "GET") {
    const r = await d.prepare("SELECT code, COUNT(*) AS votes, MAX(created) AS last FROM votes GROUP BY code ORDER BY votes DESC, last DESC").all();
    return json(r.results.map((x) => ({ ...x, last: new Date(x.last).toISOString() })));
  }
  if (what === "downloads" && request.method === "GET") {
    const days = Math.min(Math.max(Number(url.searchParams.get("days")) || 30, 1), 3650);
    const since = new Date(Date.now() - days * 86400e3).toISOString().slice(0, 10);
    const r = await d
      .prepare("SELECT code, file, SUM(n) AS n FROM downloads WHERE day >= ? GROUP BY code, file ORDER BY n DESC")
      .bind(since)
      .all();
    return json({ since, rows: r.results });
  }
  throw new HttpError(404, "unknown admin route");
});
