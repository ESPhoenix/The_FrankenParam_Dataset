// Shared helpers for the Pages Functions in /functions (votes, problem reports, download counts).
// Bindings, set in Cloudflare Pages > Settings > Functions / Environment variables:
//   DB          D1 database binding (required; without it the API answers 503 and the site hides these features)
//   VITE_DATA_URL  public base URL of the R2 bucket, with trailing slash (the same variable the build uses)
//   VOTER_SALT  secret used to hash IP addresses (no raw IPs are stored)
//   ADMIN_TOKEN secret for /api/admin/*

const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS votes (code TEXT NOT NULL, voter TEXT NOT NULL, created INTEGER NOT NULL, PRIMARY KEY (code, voter))`,
  `CREATE TABLE IF NOT EXISTS downloads (code TEXT NOT NULL, file TEXT NOT NULL, day TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (code, file, day))`,
  `CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL, variant TEXT, kind TEXT NOT NULL,
     message TEXT NOT NULL, email TEXT, voter TEXT NOT NULL, created INTEGER NOT NULL, resolved INTEGER NOT NULL DEFAULT 0)`,
  `CREATE INDEX IF NOT EXISTS reports_voter ON reports (voter, created)`,
];

let schemaReady = null;
export async function db(env) {
  if (!env.DB) throw new HttpError(503, "API not configured");
  schemaReady ??= env.DB.batch(SCHEMA.map((s) => env.DB.prepare(s))).catch((e) => {
    schemaReady = null;
    throw e;
  });
  await schemaReady;
  return env.DB;
}

export class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

export const json = (data, status = 200, headers = {}) =>
  new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json", ...headers } });

/** Wrap a handler so thrown HttpErrors become JSON responses. */
export const handle = (fn) => async (ctx) => {
  try {
    return await fn(ctx);
  } catch (e) {
    if (e instanceof HttpError) return json({ error: e.message }, e.status);
    console.error(e);
    return json({ error: "server error" }, 500);
  }
};

export async function voterId(request, env) {
  const ip = request.headers.get("CF-Connecting-IP") || "unknown";
  const data = new TextEncoder().encode(`${env.VOTER_SALT || "frankenparam-default-salt"}|${ip}`);
  const hash = await crypto.subtle.digest("SHA-256", data);
  return [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 32);
}

export const CODE_RE = /^[A-Z0-9]{1,5}$/;

/** Only allow write requests from this site (blocks cross-site form posts). */
export function sameOrigin(request) {
  const origin = request.headers.get("Origin");
  if (origin && origin !== new URL(request.url).origin) throw new HttpError(403, "cross-origin request");
}
