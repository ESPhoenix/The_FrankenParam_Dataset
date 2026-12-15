<script>
  import { facet } from "../lib/data.js";
  import { SORTS } from "../lib/filters.js";

  let { items, nPending = 0, filters = $bindable() } = $props();

  // ---- ranges
  const bounds = (pick, round) => {
    const v = items.map(pick).filter((n) => n != null);
    return v.length ? [round(Math.min(...v), Math.floor), round(Math.max(...v), Math.ceil)] : [0, 0];
  };
  const atomB = $derived(bounds((i) => i.heavyAtoms, (x, f) => f(x)));
  const massB = $derived(bounds((i) => i.mass, (x, f) => f(x / 10) * 10));
  // slider scales: positions on the input <-> filter values
  const p3 = (x) => Number(x.toPrecision(3));
  const LINEAR = (b) => ({ min: b[0], max: b[1], pos: (v) => v, val: (p) => Number(p), fmt: String });
  function logScale(b, n = 1000) {
    const l0 = Math.log(b[0]), l1 = Math.log(b[1]);
    return { min: 0, max: n, pos: (v) => Math.round((n * (Math.log(v) - l0)) / (l1 - l0)),
      val: (p) => p3(Math.exp(l0 + ((l1 - l0) * p) / n)), fmt: (v) => (v < 1 ? v.toFixed(3) : v.toFixed(1)) };
  }

  // fit scores: log scale (most sets are near 0.1, a few are far worse); bounds from every parameter set
  const fitValues = $derived(items.flatMap((i) => i.variants.map((v) => v.fit)).filter((x) => x != null && x > 0));
  const fitB = $derived(fitValues.length
    ? [p3(10 ** (Math.floor(Math.log10(Math.min(...fitValues)) * 10) / 10)), p3(10 ** (Math.ceil(Math.log10(Math.max(...fitValues)) * 10) / 10))]
    : null);
  const fitScale = $derived(fitB ? logScale(fitB) : null);
  // drFrankenstein's grading: good < tol <= fair < 2 tol <= poor (one tolerance across the data, else no bands)
  const fitTol = $derived.by(() => {
    const t = new Set(items.flatMap((i) => i.variants.map((v) => v.fitTol)).filter((x) => x != null));
    return t.size === 1 ? [...t][0] : null;
  });
  const fitBands = $derived.by(() => {
    if (!fitScale || fitTol == null) return null;
    const at = (v) => `${Math.min(100, Math.max(0, (fitScale.pos(v) / fitScale.max) * 100))}%`;
    return `linear-gradient(to right, var(--fit-good) ${at(fitTol)}, var(--fit-fair) ${at(fitTol)}, var(--fit-fair) ${at(2 * fitTol)}, var(--fit-poor) ${at(2 * fitTol)})`;
  });

  function setRange(key, b, which, value) {
    const r = [...(filters[key] ?? b)];
    // a handle stops at the other one instead of pushing it
    r[which] = which === 0 ? Math.min(Number(value), r[1]) : Math.max(Number(value), r[0]);
    filters[key] = r[0] === b[0] && r[1] === b[1] ? null : r;
  }

  // ---- facets (counts over the ncAAs currently in scope)
  const charges = $derived(facet(items, (i) => i.charges).sort((a, b) => a[0] - b[0]));
  const groups = $derived(facet(items, (i) => i.groups));
  const keywords = $derived(facet(items, (i) => i.keywords));
  const purposes = $derived(facet(items, (i) => i.purpose));
  const skeletons = $derived(facet(items, (i) => [i.skeleton]));
  const origins = $derived(facet(items, (i) => [i.origin]));
  const elements = $derived(facet(items, (i) => i.elements));
  const parents = $derived(facet(items, (i) => (i.parent.length ? i.parent : ["none"])));
  const buys = $derived(facet(items, (i) => i.buy));
  const datas = $derived(facet(items, (i) => ["pka", "pkaPred", "synthesis"].filter((k) => i[k])));
  const photos = $derived(facet(items, (i) => (i.photo === "none" ? [] : [i.photo])));
  const backbones = $derived(facet(items, (i) => [...new Set(i.variants.map((v) => v.backbone))]));

  const LABEL = {
    backbone: { alpha_amino_acids: "α-amino acid run", non_alpha_amino_acids: "non-α run" },
    photo: { data: "Measured absorption data", candidate: "Possible chromophore" },
    data: { pka: "Measured pKa (IUPAC)", pkaPred: "Predicted pKa (QupKake)", synthesis: "Synthesis references (PubChem)" },
    parent: { none: "No parent residue" },
    buy: { "Free amino acid": "Free amino acid sold", "Fmoc-protected": "Fmoc-Nα building block sold", "Boc-protected": "Boc-Nα building block sold" },
  };

  let open = $state({ groups: false, parent: false });
  let groupQuery = $state("");
  const groupList = $derived.by(() => {
    const q = groupQuery.trim().toLowerCase();
    const g = q ? groups.filter(([n]) => n.toLowerCase().includes(q)) : groups;
    return open.groups || q ? g : g.filter(([n], i) => i < 10 || filters.groups.includes(n));
  });
  const parentList = $derived(open.parent ? parents : parents.filter(([p], i) => i < 8 || filters.parent.includes(p)));

  function toggle(key, value) {
    const list = filters[key];
    filters[key] = list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
  }
  const fmtCharge = (c) => (c > 0 ? `+${c}` : `${c}`);
</script>

{#snippet checklist(key, entries, label = (v) => LABEL[key]?.[v] ?? v)}
  <ul>
    {#each entries as [v, n] (v)}
      <li><label><input type="checkbox" checked={filters[key].includes(v)} onchange={() => toggle(key, v)} /> {label(v)} <span class="n">{n}</span></label></li>
    {/each}
  </ul>
{/snippet}

{#snippet range(key, b, unit, sc = LINEAR(b), bands = null)}
  {@const r = filters[key] ?? b}
  {@const pct = (v) => (sc.max > sc.min ? ((sc.pos(v) - sc.min) / (sc.max - sc.min)) * 100 : 0)}
  <div class="range-label">{sc.fmt(r[0])} – {sc.fmt(r[1])}{unit}</div>
  <div class="dual" style={`--lo:${pct(r[0])}%; --hi:${pct(r[1])}%`}>
    <div class="track"></div>
    {#if bands}<div class="bands" style={`background:${bands}`}></div>{/if}
    <input type="range" aria-label="Minimum" min={sc.min} max={sc.max} value={sc.pos(r[0])}
      class:front={r[0] === r[1] && pct(r[0]) > 50}
      oninput={(e) => { setRange(key, b, 0, sc.val(e.currentTarget.value)); e.currentTarget.value = sc.pos((filters[key] ?? b)[0]); }} />
    <input type="range" aria-label="Maximum" min={sc.min} max={sc.max} value={sc.pos(r[1])}
      oninput={(e) => { setRange(key, b, 1, sc.val(e.currentTarget.value)); e.currentTarget.value = sc.pos((filters[key] ?? b)[1]); }} />
  </div>
{/snippet}

{#snippet pills(key, entries, label)}
  <div class="pills">
    {#each entries as [v, n] (v)}
      <button class="pill" class:on={filters[key].includes(v)} aria-pressed={filters[key].includes(v)} onclick={() => toggle(key, v)}>
        {label(v)} <span class="n">{n}</span>
      </button>
    {/each}
  </div>
{/snippet}

<div class="filters">
  <label class="block">
    <h3>Sort by</h3>
    <select bind:value={filters.sort}>
      {#each Object.entries(SORTS) as [k, label]}<option value={k}>{label}</option>{/each}
    </select>
  </label>

  <fieldset><legend><h3>Size <span class="muted">(heavy atoms)</span></h3></legend>{@render range("atoms", atomB, "")}</fieldset>
  <fieldset><legend><h3>Mass <span class="muted">(g/mol, CCD)</span></h3></legend>{@render range("mass", massB, "")}</fieldset>
  {#if fitB}
    <fieldset>
      <legend><h3>Fit score <span class="muted">(lower is better)</span></h3></legend>
      {@render range("fit", fitB, "", fitScale, fitBands)}
      <p class="muted small fit-help">Mean of each fitted torsion's final torsion and total scores; ncAAs with any parameter set in range.
        {#if fitTol != null}<span class="g">good &lt; {fitTol}</span> · <span class="f">fair &lt; {2 * fitTol}</span> · <span class="p">poor</span>, as in the drFrankenstein report.{/if}</p>
    </fieldset>
  {/if}

  <fieldset><legend><h3>Charge</h3></legend>{@render pills("charges", charges, fmtCharge)}</fieldset>

  <fieldset><legend><h3>Skeleton</h3></legend>{@render checklist("skeleton", skeletons)}</fieldset>

  <fieldset>
    <legend><h3>Keywords <span class="muted">(any)</span></h3></legend>
    {@render checklist("keywords", keywords)}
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
      <button class="small" onclick={() => (open.groups = !open.groups)}>{open.groups ? "Show fewer" : `Show all ${groups.length}`}</button>
    {/if}
  </fieldset>

  {#if elements.length}
    <fieldset><legend><h3>Contains element <span class="muted">(all)</span></h3></legend>{@render pills("elements", elements, (e) => e)}</fieldset>
  {/if}

  <fieldset><legend><h3>Used for</h3></legend>{@render checklist("purpose", purposes)}</fieldset>

  <fieldset><legend><h3>Origin</h3></legend>{@render checklist("origin", origins)}</fieldset>

  <fieldset>
    <legend><h3>Parent amino acid <span class="muted">(CCD)</span></h3></legend>
    {@render checklist("parent", parentList)}
    {#if parents.length > 8}
      <button class="small" onclick={() => (open.parent = !open.parent)}>{open.parent ? "Show fewer" : `Show all ${parents.length}`}</button>
    {/if}
    <label class="check"><input type="checkbox" bind:checked={filters.noCanonical} /> Hide the 20 canonical amino acids</label>
  </fieldset>

  {#if buys.length}
    <fieldset><legend><h3>Commercially available <span class="muted">(PubChem vendors)</span></h3></legend>{@render checklist("buy", buys)}</fieldset>
  {/if}

  {#if datas.length}
    <fieldset><legend><h3>Has data</h3></legend>{@render checklist("data", datas)}</fieldset>
  {/if}

  {#if photos.length}
    <fieldset><legend><h3>Photophysics</h3></legend>{@render checklist("photo", photos)}</fieldset>
  {/if}

  <fieldset><legend><h3>Parameterised as</h3></legend>{@render checklist("backbone", backbones)}</fieldset>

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
  /* one track, two handles: two range inputs stacked, only their thumbs take the pointer */
  .dual { position: relative; height: 1.6rem; }
  .dual .track { position: absolute; left: 0; right: 0; top: 50%; height: 4px; transform: translateY(-50%); border-radius: 2px;
    background: linear-gradient(to right, var(--line) var(--lo), var(--green) var(--lo), var(--green) var(--hi), var(--line) var(--hi)); }
  .dual input[type="range"] { position: absolute; inset: 0; width: 100%; margin: 0; background: none; pointer-events: none;
    -webkit-appearance: none; appearance: none; }
  .dual input.front { z-index: 2; }
  .dual .bands { position: absolute; left: 0; right: 0; bottom: 0; height: 3px; border-radius: 2px; opacity: 0.9; }
  .fit-help { margin: 0.3rem 0 0; }
  .fit-help .g { color: var(--fit-good-text); } .fit-help .f { color: var(--fit-fair); } .fit-help .p { color: var(--fit-poor-text); }
  .dual input[type="range"]::-webkit-slider-runnable-track { background: none; height: 1.6rem; }
  .dual input[type="range"]::-moz-range-track { background: none; }
  .dual input[type="range"]::-webkit-slider-thumb { -webkit-appearance: none; pointer-events: auto; cursor: pointer;
    width: 16px; height: 16px; margin-top: calc(0.8rem - 8px); border-radius: 50%; background: var(--green); border: 2px solid var(--bg, #111); }
  .dual input[type="range"]::-moz-range-thumb { pointer-events: auto; cursor: pointer; width: 12px; height: 12px;
    border-radius: 50%; background: var(--green); border: 2px solid var(--bg, #111); }
  .dual input[type="range"]:focus-visible::-webkit-slider-thumb { outline: 2px solid var(--yellow); outline-offset: 2px; }
  .dual input[type="range"]:focus-visible::-moz-range-thumb { outline: 2px solid var(--yellow); outline-offset: 2px; }
  .range-label { color: var(--green); font-size: 0.9em; }
  .pills { display: flex; flex-wrap: wrap; gap: 0.3rem; }
  .pill { padding: 0.15em 0.6em; border-color: #555; color: #ddd; }
  .pill .n { margin-left: 0.3em; }
  .pill.on { background: var(--green); color: #000; border-color: var(--green); }
  .pill.on .n { color: #000; }
  .small { font-size: 0.8em; margin-top: 0.4em; padding: 0.15em 0.6em; }
  .check { font-size: 0.86em; display: flex; gap: 0.4em; align-items: baseline; margin-top: 0.4em; }
</style>
