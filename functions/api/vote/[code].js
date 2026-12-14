import { db, json, handle, voterId, CODE_RE, HttpError, sameOrigin } from "../../../server/db.js";

// POST /api/vote/CODE : one upvote per ncAA per visitor (hashed IP). 409 if already voted.
export const onRequestPost = handle(async ({ request, env, params }) => {
  sameOrigin(request);
  const code = String(params.code).toUpperCase();
  if (!CODE_RE.test(code)) throw new HttpError(400, "bad code");
  const d = await db(env);
  const r = await d
    .prepare("INSERT OR IGNORE INTO votes (code, voter, created) VALUES (?, ?, ?)")
    .bind(code, await voterId(request, env), Date.now())
    .run();
  const { n } = await d.prepare("SELECT COUNT(*) AS n FROM votes WHERE code = ?").bind(code).first();
  return json({ code, votes: n, counted: r.meta.changes === 1 }, r.meta.changes === 1 ? 200 : 409);
});
