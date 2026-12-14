import MiniSearch from "minisearch";

let indexPromise;

/** The compact index of every ncAA (cards + filters). Loaded once. */
export function loadIndex() {
  indexPromise ??= fetch("data/index.json")
    .then((r) => {
      if (!r.ok) throw new Error(`index.json: HTTP ${r.status}`);
      return r.json();
    })
    .then((items) => {
      // Tokens: words split on punctuation (so "N-methyl" finds "methyl") plus whole space-separated
      // chunks (so CAS numbers like 407-41-0 and formulas like C9H11NO3 match as typed).
      const tokenize = (s) => {
        const chunks = String(s).split(/[\s,;]+/).filter(Boolean);
        return [...new Set([...chunks, ...chunks.flatMap((c) => c.split(/[^\p{L}\p{N}]+/u))])].filter(Boolean);
      };
      const search = new MiniSearch({
        idField: "id",
        fields: ["id", "name", "synonyms", "cas", "formula"],
        storeFields: [],
        tokenize,
        extractField: (doc, f) =>
          f === "synonyms" || f === "cas" ? (doc[f] || []).join(" ") : f === "formula" ? (doc.formula || "").replace(/\s+/g, "") : doc[f],
        // A query that looks like a CAS number is matched whole, not as "407", "41", "0".
        searchOptions: {
          boost: { id: 3, name: 2, cas: 3 }, prefix: true, fuzzy: (t) => (/\d/.test(t) ? 0 : 0.2),
          tokenize: (s) => (/^\s*\d{2,7}-\d{2}-\d\s*$/.test(s) ? [s.trim()] : tokenize(s)),
        },
      });
      search.addAll(items);
      return { items, search };
    });
  return indexPromise;
}

const detailCache = new Map();
export function loadDetail(id) {
  if (!detailCache.has(id)) {
    detailCache.set(
      id,
      fetch(`data/details/${encodeURIComponent(id)}.json`).then((r) => {
        if (!r.ok) throw new Error(`no details for ${id}`);
        return r.json();
      }),
    );
  }
  return detailCache.get(id);
}

/** Distinct values with counts, most common first. */
export function facet(items, pick) {
  const counts = new Map();
  for (const it of items) for (const v of pick(it)) counts.set(v, (counts.get(v) || 0) + 1);
  return [...counts.entries()].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])));
}
