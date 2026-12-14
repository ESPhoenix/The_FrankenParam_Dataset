// Upvotes, problem reports and download counting, served by the Pages Functions in /functions.
// The site asks /api/stats on load; if that works (D1 bound), these features switch on.
import { DATA_URL } from "./config.js";

export const api = $state({ enabled: false, votes: {}, downloads: {} });

fetch("/api/stats")
  .then((r) => (r.ok && r.headers.get("content-type")?.includes("json") ? r.json() : null))
  .then((s) => s?.enabled && Object.assign(api, { enabled: true, votes: s.votes, downloads: s.downloads }))
  .catch(() => {});

const VOTED_KEY = "frankenparam-votes";
export function hasVoted(id) {
  try {
    return JSON.parse(localStorage.getItem(VOTED_KEY) || "[]").includes(id);
  } catch {
    return false;
  }
}
function rememberVote(id) {
  try {
    const v = new Set(JSON.parse(localStorage.getItem(VOTED_KEY) || "[]"));
    v.add(id);
    localStorage.setItem(VOTED_KEY, JSON.stringify([...v]));
  } catch {
    /* private browsing: the server still allows one vote per visitor */
  }
}

export async function upvote(id) {
  if (!api.enabled) throw new Error("Upvotes aren't available yet.");
  const r = await fetch(`/api/vote/${encodeURIComponent(id)}`, { method: "POST" });
  if (!r.ok && r.status !== 409) throw new Error("Vote failed, please try again later.");
  const body = await r.json().catch(() => ({}));
  if (body.votes != null) api.votes[id] = body.votes;
  rememberVote(id);
}

export async function reportProblem(payload) {
  if (!api.enabled) throw new Error("Problem reports aren't available yet.");
  const r = await fetch("/api/report", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "Sending failed, please try again later.");
}

/** Link to a file in the data bucket; goes via /dl/ (which counts it) when the API is live. */
export const downloadUrl = (rel) => (api.enabled ? `/dl/${rel}` : `${DATA_URL}${rel}`);
