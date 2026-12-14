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
      const search = new MiniSearch({
        idField: "id",
        fields: ["id", "name", "synonyms"],
        storeFields: [],
        extractField: (doc, f) => (f === "synonyms" ? doc.synonyms.join(" ") : doc[f]),
        searchOptions: { boost: { id: 3, name: 2 }, prefix: true, fuzzy: 0.2 },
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
