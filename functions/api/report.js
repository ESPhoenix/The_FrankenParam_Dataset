import { db, json, handle, voterId, CODE_RE, HttpError, sameOrigin } from "../../server/db.js";

const MAX_PER_DAY = 10;
const clip = (s, n) => (typeof s === "string" ? s.trim().slice(0, n) : "");

// POST /api/report {id, variant, kind, message, email}
export const onRequestPost = handle(async ({ request, env }) => {
  sameOrigin(request);
  let body;
  try {
    body = await request.json();
  } catch {
    throw new HttpError(400, "expected JSON");
  }
  const code = clip(body.id, 5).toUpperCase();
  const message = clip(body.message, 5000);
  if (!CODE_RE.test(code)) throw new HttpError(400, "bad code");
  if (!message) throw new HttpError(400, "message is required");
  const email = clip(body.email, 200);
  if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new HttpError(400, "bad email");

  const d = await db(env);
  const voter = await voterId(request, env);
  const { n } = await d
    .prepare("SELECT COUNT(*) AS n FROM reports WHERE voter = ? AND created > ?")
    .bind(voter, Date.now() - 86400e3)
    .first();
  if (n >= MAX_PER_DAY) throw new HttpError(429, "Too many reports today, please try again tomorrow.");
  await d
    .prepare("INSERT INTO reports (code, variant, kind, message, email, voter, created) VALUES (?, ?, ?, ?, ?, ?, ?)")
    .bind(code, clip(body.variant, 300) || null, clip(body.kind, 100) || "Other", message, email || null, voter, Date.now())
    .run();
  return json({ ok: true }, 201);
});
