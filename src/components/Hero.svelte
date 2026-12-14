<script>
  let { items } = $props();
  const nComplete = $derived(items.filter((i) => i.variants.some((v) => v.status === "complete")).length);
  const nReady = $derived(items.filter((i) => i.variants.some((v) => v.status !== "pending")).length);
  const nGroups = $derived(new Set(items.flatMap((i) => i.groups)).size);
</script>

<header class="wrap">
  <section class="panel hero">
    <div class="text">
      <h1>The FrankenParam Dataset</h1>
      <p class="lead">
        Ready-to-use AMBER parameters for non-canonical amino acids, each built by
        <a href="https://github.com/wells-wood-research/drFrankenstein" target="_blank" rel="noopener">drFrankenstein</a>
        with QM-fitted charges and torsions.
      </p>
      <p>
        Search by name or CCD code, filter by size, charge, functional group and what the residue has been used for,
        then read each run's full parameterisation report or download the <code>FRCMOD</code>, <code>LIB</code> and
        <code>MOL2</code> files.
      </p>
      <button class="primary" onclick={() => document.getElementById("browse")?.scrollIntoView({ behavior: "smooth" })}>Browse the dataset ↓</button>
    </div>
    <dl class="stats">
      <div><dt>ncAAs parameterised</dt><dd>{nReady.toLocaleString()}</dd></div>
      <div><dt>in progress</dt><dd>{(items.length - nReady).toLocaleString()}</dd></div>
      <div><dt>complete</dt><dd>{nComplete.toLocaleString()}</dd></div>
      <div><dt>functional groups</dt><dd>{nGroups}</dd></div>
    </dl>
  </section>
</header>

<style>
  .hero { display: grid; grid-template-columns: 1fr auto; gap: 2rem; padding: 2.5rem; margin-top: 1rem; align-items: center; }
  h1 { font-size: clamp(1.8rem, 4vw, 3rem); text-shadow: 0 0 12px rgba(255, 215, 0, 0.35); }
  .lead { font-size: 1.15em; }
  code { color: var(--green); }
  .stats { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; margin: 0; }
  .stats div { border: 1px solid var(--green); border-radius: 6px; padding: 0.8rem 1.2rem; min-width: 9rem; background: rgba(0,0,0,0.5); }
  dt { color: var(--muted); font-size: 0.8em; }
  dd { margin: 0; font-size: 1.8em; color: var(--green); }
  @media (max-width: 800px) { .hero { grid-template-columns: 1fr; padding: 1.5rem; } }
</style>
