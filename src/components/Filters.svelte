<script>
  import { facet } from "../lib/data.js";
  import { SORTS } from "../lib/filters.js";

  let { items, nPending = 0, filters = $bindable() } = $props();

  const atomVals = $derived(items.map((i) => i.heavyAtoms).filter((n) => n != null));
  const lo = $derived(Math.min(...atomVals));
  const hi = $derived(Math.max(...atomVals));
  const range = $derived(filters.atoms ?? [lo, hi]);

  function setAtoms(which, value) {
    const r = [...range];
    r[which] = Number(value);
    if (r[0] > r[1]) r[which === 0 ? 1 : 0] = r[which];
    filters.atoms = r[0] === lo && r[1] === hi ? null : r;
  }

  const groups = $derived(facet(items, (i) => i.groups));
  const charges = $derived(facet(items, (i) => i.charges).sort((a, b) => a[0] - b[0]));
  const purposes = $derived(facet(items, (i) => i.purpose));
  const origins = $derived(facet(items, (i) => [i.origin]));
  const backbones = $derived(facet(items, (i) => [...new Set(i.variants.map((v) => v.backbone))]));
  const BACKBONE = { alpha_amino_acids: "α-amino acid", non_alpha_amino_acids: "non-α amino acid" };
  const PHOTO = { data: "Measured absorption data", candidate: "Possible chromophore" };
  const photos = $derived(facet(items, (i) => (i.photo === "none" ? [] : [i.photo])));


  let groupQuery = $state("");
  let allGroups = $state(false);
  const groupList = $derived.by(() => {
    const q = groupQuery.trim().toLowerCase();
    const g = q ? groups.filter(([n]) => n.toLowerCase().includes(q)) : groups;
    // Keep selected groups visible even when the list is collapsed.
    return allGroups || q ? g : g.filter(([n], i) => i < 10 || filters.groups.includes(n));
  });

  function toggle(key, value) {
    const list = filters[key];
    filters[key] = list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
  }
  const fmtCharge = (c) => (c > 0 ? `+${c}` : `${c}`);
</script>

<div class="filters">
  <label class="block">
    <h3>Sort by</h3>
    <select bind:value={filters.sort}>
      {#each Object.entries(SORTS) as [k, label]}<option value={k}>{label}</option>{/each}
    </select>
  </label>

  <fieldset>
    <legend><h3>Size <span class="muted">(heavy atoms)</span></h3></legend>
    <div class="range-label">{range[0]} – {range[1]}</div>
    <label class="sr-only" for="amin">Minimum heavy atoms</label>
    <input id="amin" type="range" min={lo} max={hi} value={range[0]} oninput={(e) => setAtoms(0, e.currentTarget.value)} />
    <label class="sr-only" for="amax">Maximum heavy atoms</label>
    <input id="amax" type="range" min={lo} max={hi} value={range[1]} oninput={(e) => setAtoms(1, e.currentTarget.value)} />
  </fieldset>

  <fieldset>
    <legend><h3>Charge</h3></legend>
    <div class="pills">
      {#each charges as [c, n]}
        <button class="pill" class:on={filters.charges.includes(c)} aria-pressed={filters.charges.includes(c)}
          onclick={() => toggle("charges", c)}>{fmtCharge(c)} <span class="n">{n}</span></button>
      {/each}
    </div>
  </fieldset>

  <fieldset>
    <legend><h3>Functional groups <span class="muted">(has all)</span></h3></legend>
    <input type="search" placeholder="Find a group…" bind:value={groupQuery} aria-label="Find a functional group" />
    <ul>
      {#each groupList as [g, n] (g)}
        <li><label><input type="checkbox" checked={filters.groups.includes(g)} onchange={() => toggle("groups", g)} /> {g} <span class="n">{n}</span></label></li>
      {/each}
    </ul>
    {#if !groupQuery && groups.length > 10}
      <button class="small" onclick={() => (allGroups = !allGroups)}>{allGroups ? "Show fewer" : `Show all ${groups.length}`}</button>
    {/if}
  </fieldset>

  <fieldset>
    <legend><h3>Used for</h3></legend>
    <ul>
      {#each purposes as [p, n] (p)}
        <li><label><input type="checkbox" checked={filters.purpose.includes(p)} onchange={() => toggle("purpose", p)} /> {p} <span class="n">{n}</span></label></li>
      {/each}
    </ul>
  </fieldset>

  <fieldset>
    <legend><h3>Origin</h3></legend>
    <ul>
      {#each origins as [o, n] (o)}
        <li><label><input type="checkbox" checked={filters.origin.includes(o)} onchange={() => toggle("origin", o)} /> {o} <span class="n">{n}</span></label></li>
      {/each}
    </ul>
  </fieldset>

  {#if photos.length}
    <fieldset>
      <legend><h3>Photophysics</h3></legend>
      <ul>
        {#each photos as [p, n] (p)}
          <li><label><input type="checkbox" checked={filters.photo.includes(p)} onchange={() => toggle("photo", p)} /> {PHOTO[p] ?? p} <span class="n">{n}</span></label></li>
        {/each}
      </ul>
    </fieldset>
  {/if}

  <fieldset>
    <legend><h3>Backbone</h3></legend>
    <ul>
      {#each backbones as [b, n] (b)}
        <li><label><input type="checkbox" checked={filters.backbone.includes(b)} onchange={() => toggle("backbone", b)} /> {BACKBONE[b] ?? b} <span class="n">{n}</span></label></li>
      {/each}
    </ul>
  </fieldset>

  <label class="block check"><input type="checkbox" bind:checked={filters.complete} /> Only with complete FRCMOD + LIB + MOL2</label>
  {#if nPending}
    <label class="block check"><input type="checkbox" bind:checked={filters.pending} /> Include ncAAs still being parameterised <span class="n">{nPending}</span></label>
  {/if}
</div>

<style>
  fieldset { border: none; padding: 0; margin: 0 0 1.1rem; min-width: 0; }
  legend { padding: 0; }
  h3 { font-size: 0.95em; margin: 0 0 0.4em; }
  .block { display: block; margin-bottom: 1.1rem; }
  ul { list-style: none; margin: 0.4em 0 0; padding: 0; font-size: 0.86em; }
  li label { display: flex; gap: 0.4em; align-items: baseline; padding: 0.1em 0; cursor: pointer; }
  .n { color: var(--muted); margin-left: auto; font-size: 0.9em; }
  input[type="checkbox"] { accent-color: var(--green); }
  input[type="range"] { width: 100%; accent-color: var(--green); display: block; }
  .range-label { color: var(--green); font-size: 0.9em; }
  .pills { display: flex; flex-wrap: wrap; gap: 0.3rem; }
  .pill { padding: 0.15em 0.6em; border-color: #555; color: #ddd; }
  .pill .n { margin-left: 0.3em; }
  .pill.on { background: var(--green); color: #000; border-color: var(--green); }
  .pill.on .n { color: #000; }
  .small { font-size: 0.8em; margin-top: 0.4em; padding: 0.15em 0.6em; }
  .check { font-size: 0.86em; }
</style>
