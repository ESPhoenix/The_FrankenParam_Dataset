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
  skeleton: [], // ANY of these
  mass: null, // [min, max] g/mol
  fit: null, // [min, max] average torsion-fit score of ANY parameter set
  elements: [], // contains ALL of these (beyond C, H, N, O)
  parent: [], // ANY of these CCD parent residues ("none" = no parent)
  keywords: [], // ANY of these
  buy: [], // ANY of these availability options
  data: [], // has ALL of: "pka", "pkaPred", "synthesis"
  noCanonical: false, // hide the 20 canonical amino acids
  complete: false, // at least one complete parameter set
  pending: false, // include ncAAs with no finished run yet
  sort: "relevance",
};

const LISTS = ["groups", "charges", "purpose", "origin", "photo", "backbone", "skeleton", "elements", "parent",
  "keywords", "buy", "data"];
const RANGES = ["atoms", "mass", "fit"];

export function fromQuery(query) {
  const p = new URLSearchParams(query);
  const f = structuredClone(EMPTY);
  f.q = p.get("q") || "";
  for (const k of LISTS) f[k] = p.getAll(k);
  f.charges = f.charges.map(Number);
  for (const k of RANGES) {
    if (!p.get(k)) continue;
    const [a, b] = p.get(k).split("-").map(Number);
    if (Number.isFinite(a) && Number.isFinite(b)) f[k] = [a, b];
  }
  f.noCanonical = p.get("noCanonical") === "1";
  f.complete = p.get("complete") === "1";
  f.pending = p.get("pending") === "1";
  f.sort = p.get("sort") || "relevance";
  return f;
}

export function toQuery(f) {
  const p = new URLSearchParams();
  if (f.q) p.set("q", f.q);
  for (const k of LISTS) for (const v of f[k]) p.append(k, v);
  for (const k of RANGES) if (f[k]) p.set(k, `${f[k][0]}-${f[k][1]}`);
  if (f.noCanonical) p.set("noCanonical", "1");
  if (f.complete) p.set("complete", "1");
  if (f.pending) p.set("pending", "1");
  if (f.sort !== "relevance") p.set("sort", f.sort);
  return p.toString();
}

export function activeCount(f) {
  return LISTS.reduce((n, k) => n + f[k].length, 0) + RANGES.filter((k) => f[k]).length + (f.noCanonical ? 1 : 0) + (f.complete ? 1 : 0) + (f.pending ? 1 : 0) + (f.q ? 1 : 0);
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
  if (f.fit && !it.variants.some((v) => v.fit != null && v.fit >= f.fit[0] && v.fit <= f.fit[1])) return false;
  if (f.mass && (it.mass == null || it.mass < f.mass[0] || it.mass > f.mass[1])) return false;
  if (f.skeleton.length && !f.skeleton.includes(it.skeleton)) return false;
  if (f.elements.length && !f.elements.every((e) => it.elements.includes(e))) return false;
  if (f.parent.length && !(it.parent.length ? it.parent : ["none"]).some((p) => f.parent.includes(p))) return false;
  if (f.keywords.length && !it.keywords.some((k) => f.keywords.includes(k))) return false;
  if (f.buy.length && !it.buy.some((b) => f.buy.includes(b))) return false;
  if (f.data.length && !f.data.every((d) => it[d])) return false;
  if (f.noCanonical && it.canonical) return false;
  if (!f.pending && it.variants.every((v) => v.status === "pending")) return false;
  return true;
}

export const SORTS = {
  relevance: "Relevance",
  id: "CCD code",
  name: "Name",
  atomsAsc: "Fewest atoms",
  atomsDesc: "Most atoms",
  massAsc: "Lightest",
  massDesc: "Heaviest",
  fitAsc: "Best fit",
  structures: "Most PDB structures",
};

// lowest (best) fit score over an ncAA's parameter sets; unscored last
export const bestFit = (it) => Math.min(...it.variants.map((v) => v.fit ?? 1e9));

export function sortItems(items, sort, scores) {
  const s = [...items];
  const by = {
    id: (a, b) => a.id.localeCompare(b.id),
    name: (a, b) => a.name.localeCompare(b.name),
    atomsAsc: (a, b) => (a.heavyAtoms ?? 1e9) - (b.heavyAtoms ?? 1e9),
    atomsDesc: (a, b) => (b.heavyAtoms ?? -1) - (a.heavyAtoms ?? -1),
    massAsc: (a, b) => (a.mass ?? 1e9) - (b.mass ?? 1e9),
    massDesc: (a, b) => (b.mass ?? -1) - (a.mass ?? -1),
    fitAsc: (a, b) => bestFit(a) - bestFit(b),
    structures: (a, b) => (b.nStructures ?? 0) - (a.nStructures ?? 0),
    relevance: scores ? (a, b) => (scores.get(b.id) ?? 0) - (scores.get(a.id) ?? 0) : (a, b) => a.id.localeCompare(b.id),
  };
  return s.sort(by[sort] || by.relevance);
}
