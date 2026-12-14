// Filter state <-> URL (so a filtered view can be shared), and the filter predicate.

export const EMPTY = {
  q: "",
  atoms: null, // [min, max] heavy atoms, null = no limit
  groups: [], // must contain ALL of these
  charges: [], // any variant with ANY of these charges
  purpose: [], // ANY of these
  origin: [], // ANY of these
  photo: [], // "data" | "candidate"
  backbone: [], // any variant with ANY of these backbones
  complete: false, // at least one complete parameter set
  pending: false, // include ncAAs with no finished run yet
  sort: "relevance",
};

const LISTS = ["groups", "charges", "purpose", "origin", "photo", "backbone"];

export function fromQuery(query) {
  const p = new URLSearchParams(query);
  const f = structuredClone(EMPTY);
  f.q = p.get("q") || "";
  for (const k of LISTS) f[k] = p.getAll(k);
  f.charges = f.charges.map(Number);
  if (p.get("atoms")) {
    const [a, b] = p.get("atoms").split("-").map(Number);
    if (Number.isFinite(a) && Number.isFinite(b)) f.atoms = [a, b];
  }
  f.complete = p.get("complete") === "1";
  f.pending = p.get("pending") === "1";
  f.sort = p.get("sort") || "relevance";
  return f;
}

export function toQuery(f) {
  const p = new URLSearchParams();
  if (f.q) p.set("q", f.q);
  for (const k of LISTS) for (const v of f[k]) p.append(k, v);
  if (f.atoms) p.set("atoms", `${f.atoms[0]}-${f.atoms[1]}`);
  if (f.complete) p.set("complete", "1");
  if (f.pending) p.set("pending", "1");
  if (f.sort !== "relevance") p.set("sort", f.sort);
  return p.toString();
}

export function activeCount(f) {
  return LISTS.reduce((n, k) => n + f[k].length, 0) + (f.atoms ? 1 : 0) + (f.complete ? 1 : 0) + (f.pending ? 1 : 0) + (f.q ? 1 : 0);
}

export function matches(it, f) {
  if (f.atoms && (it.heavyAtoms == null || it.heavyAtoms < f.atoms[0] || it.heavyAtoms > f.atoms[1])) return false;
  if (f.groups.length && !f.groups.every((g) => it.groups.includes(g))) return false;
  if (f.charges.length && !it.charges.some((c) => f.charges.includes(c))) return false;
  if (f.purpose.length && !it.purpose.some((p) => f.purpose.includes(p))) return false;
  if (f.origin.length && !f.origin.includes(it.origin)) return false;
  if (f.photo.length && !f.photo.includes(it.photo)) return false;
  if (f.backbone.length && !it.variants.some((v) => f.backbone.includes(v.backbone))) return false;
  if (f.complete && !it.variants.some((v) => v.status === "complete")) return false;
  if (!f.pending && it.variants.every((v) => v.status === "pending")) return false;
  return true;
}

export const SORTS = {
  relevance: "Relevance",
  id: "CCD code",
  name: "Name",
  atomsAsc: "Fewest atoms",
  atomsDesc: "Most atoms",
  structures: "Most PDB structures",
};

export function sortItems(items, sort, scores) {
  const s = [...items];
  const by = {
    id: (a, b) => a.id.localeCompare(b.id),
    name: (a, b) => a.name.localeCompare(b.name),
    atomsAsc: (a, b) => (a.heavyAtoms ?? 1e9) - (b.heavyAtoms ?? 1e9),
    atomsDesc: (a, b) => (b.heavyAtoms ?? -1) - (a.heavyAtoms ?? -1),
    structures: (a, b) => (b.nStructures ?? 0) - (a.nStructures ?? 0),
    relevance: scores ? (a, b) => (scores.get(b.id) ?? 0) - (scores.get(a.id) ?? 0) : (a, b) => a.id.localeCompare(b.id),
  };
  return s.sort(by[sort] || by.relevance);
}
