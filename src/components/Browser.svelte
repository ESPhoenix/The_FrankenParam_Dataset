<script>
  import { fromQuery, toQuery, matches, sortItems, activeCount, EMPTY } from "../lib/filters.js";
  import Filters from "./Filters.svelte";
  import Card from "./Card.svelte";
  import ReportProblem from "./ReportProblem.svelte";

  let { data, query } = $props();
  const PAGE = 36;

  let filters = $state(fromQuery(query));
  let shown = $state(PAGE);
  let reporting = $state(null); // { item, variant }
  let filtersOpen = $state(false);

  // Keep the URL in step with the filters without adding history entries.
  $effect(() => {
    const q = toQuery(filters);
    const want = q ? `#/?${q}` : "#/";
    if (location.hash !== want && !(want === "#/" && location.hash === "")) history.replaceState(null, "", want);
  });

  const ready = $derived(data.items.filter((i) => i.variants.some((v) => v.status !== "pending")));
  const facetPool = $derived(filters.pending ? data.items : ready);

  const ranked = $derived.by(() => {
    const q = filters.q.trim();
    if (!q) return { pool: data.items, scores: null };
    const hits = data.search.search(q);
    const scores = new Map(hits.map((h) => [h.id, h.score]));
    const byId = new Map(data.items.map((i) => [i.id, i]));
    return { pool: hits.map((h) => byId.get(h.id)).filter(Boolean), scores };
  });
  const results = $derived(sortItems(ranked.pool.filter((i) => matches(i, filters)), filters.sort, ranked.scores));
  const visible = $derived(results.slice(0, shown));

  $effect(() => {
    // Back to the first page whenever the result set changes.
    results;
    shown = PAGE;
  });
</script>

<main class="wrap" id="browse">
  <div class="layout">
    <aside class="panel side" class:open={filtersOpen}>
      <Filters items={facetPool} nPending={data.items.length - ready.length} bind:filters />
    </aside>
    <section>
      <div class="panel bar">
        <label class="sr-only" for="q">Search</label>
        <input id="q" type="search" placeholder="Search by name, synonym or CCD code (e.g. SEP, selenocysteine)…"
          bind:value={filters.q} autocomplete="off" />
        <button class="toggle" onclick={() => (filtersOpen = !filtersOpen)}>
          Filters{activeCount(filters) ? ` (${activeCount(filters)})` : ""}
        </button>
      </div>
      <p class="count muted" aria-live="polite">
        {results.length.toLocaleString()} ncAA{results.length === 1 ? "" : "s"}
        {#if activeCount(filters)}· <button class="link" onclick={() => (filters = structuredClone(EMPTY))}>clear all</button>{/if}
      </p>
      {#if results.length === 0}
        <div class="panel empty">
          <h2>Nothing matches</h2>
          <p>Try removing a filter or searching for a different name.</p>
        </div>
      {/if}
      <div class="grid">
        {#each visible as item, i (item.id)}
          <Card {item} eager={i < 6} onreport={(variant) => (reporting = { item, variant })} />
        {/each}
      </div>
      {#if shown < results.length}
        <div class="more"><button onclick={() => (shown += PAGE)}>Show more ({results.length - shown} left)</button></div>
      {/if}
    </section>
  </div>
</main>

{#if reporting}
  <ReportProblem item={reporting.item} variant={reporting.variant} onclose={() => (reporting = null)} />
{/if}

<style>
  .layout { display: grid; grid-template-columns: 290px 1fr; gap: 1rem; align-items: start; }
  .side { padding: 1rem; position: sticky; top: 1rem; max-height: calc(100vh - 2rem); overflow-y: auto; }
  .bar { display: flex; gap: 0.5rem; padding: 0.75rem; }
  .bar input { font-size: 1.05em; }
  .toggle { display: none; white-space: nowrap; }
  .count { margin: 0.6rem 0.2rem; }
  .link { background: none; border: none; padding: 0; color: var(--green); text-decoration: underline; }
  .link:hover { background: none !important; color: var(--yellow) !important; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 1rem; }
  .more { text-align: center; margin: 1.5rem; }
  .empty { padding: 2rem; }
  @media (max-width: 900px) {
    .layout { grid-template-columns: 1fr; }
    .side { display: none; position: static; max-height: none; }
    .side.open { display: block; }
    .toggle { display: inline-block; }
  }
</style>
