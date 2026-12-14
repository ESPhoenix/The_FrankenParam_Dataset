import { db, handle, HttpError } from "../../server/db.js";

// GET /dl/compounds/<chem>/<backbone>/<size>/<CODE>/(params/<file>|<CODE>_FrankenParams.zip)
// Counts the download (per ncAA, file type and day; nothing about the visitor) and redirects to R2.
const PATH_RE = /^compounds\/[a-z_]+\/[a-z_]+\/[a-z]+\/([A-Z0-9]{1,5})\/(params\/[A-Za-z0-9_]+\.(frcmod|lib|mol2)|[A-Z0-9]{1,5}_FrankenParams\.zip)$/;

export const onRequestGet = handle(async ({ env, params, waitUntil }) => {
  const path = (params.path || []).join("/");
  const m = path.match(PATH_RE);
  const base = env.VITE_DATA_URL || env.DATA_URL;
  if (!m || !base) throw new HttpError(404, "not found");
  const [, code, , ext] = m;
  const file = ext || "zip";
  const day = new Date().toISOString().slice(0, 10);
  // Counting must never block or break the download.
  waitUntil(
    db(env)
      .then((d) =>
        d
          .prepare("INSERT INTO downloads (code, file, day, n) VALUES (?, ?, ?, 1) ON CONFLICT (code, file, day) DO UPDATE SET n = n + 1")
          .bind(code, file, day)
          .run(),
      )
      .catch((e) => console.error("download count failed", e)),
  );
  return Response.redirect(base.replace(/\/?$/, "/") + path, 302);
});
