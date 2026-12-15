<script>
  import { reportUrl, fileRel, structureUrl } from "../lib/config.js";
  import { api, hasVoted, upvote, downloadUrl } from "../lib/api.svelte.js";

  let { item, onreport, eager = false } = $props();
  // Drawings are scaled up 1.9x from RDKit's size (bond length); the box caps them.
  const drawW = $derived(item.structureSize ? Math.round(item.structureSize[0] * 1.9) : undefined);
  const drawH = $derived(item.structureSize ? Math.round(item.structureSize[1] * 1.9) : undefined);

  // Prefer a tab with a finished run.
  let tab = $state(Math.max(0, item.variants.findIndex((v) => v.status !== "pending")));
  const v = $derived(item.variants[tab]);
  const mixedBackbones = $derived(new Set(item.variants.map((x) => x.backbone)).size > 1);

  let voted = $state(hasVoted(item.id));
  let voteMsg = $state("");
  async function vote() {
    try {
      await upvote(item.id);
      voted = true;
    } catch (e) {
      voteMsg = e.message;
    }
  }
  const tabLabel = (x) => (mixedBackbones ? `${x.backboneLabel} · ${x.label.replace("Charge ", "")}` : x.label);
  const showName = $derived(item.name && item.name.toUpperCase() !== item.id);
</script>

<article class="panel card">
  <header>
    <a class="code" href={`#/ncaa/${encodeURIComponent(item.id)}`}>{item.id}</a>
    {#if showName}<h2 title={item.name}>{item.name}</h2>{/if}
  </header>

  <a class="structure" href={`#/ncaa/${encodeURIComponent(item.id)}`} aria-label={`Details for ${item.id}`}>
    {#if item.structure}
      <img src={structureUrl(item.id)} alt={`Structure of ${item.name || item.id}`} width={drawW} height={drawH}
        loading={eager ? "eager" : "lazy"} fetchpriority={eager ? "high" : "auto"} decoding="async" />
    {:else}
      <span class="nostruct">No drawing yet</span>
    {/if}
  </a>

  <div class="meta">
    <span class="chip yellow">{item.heavyAtoms ?? "?"} heavy atoms</span>
    <span class="chip">{item.skeleton}</span>
    {#each item.keywords.slice(0, 2) as k}<span class="chip green">{k}</span>{/each}
    {#each item.groups.slice(0, 3) as g}<span class="chip">{g}</span>{/each}
    {#if item.groups.length > 3}<span class="chip muted">+{item.groups.length - 3}</span>{/if}
    {#if item.buyCid}<a class="chip buy" href={`https://pubchem.ncbi.nlm.nih.gov/compound/${item.buyCid}#section=Chemical-Vendors`} target="_blank" rel="noopener"
      title={`${item.buy.join(", ")}: vendor list with links to each product (PubChem)`}>Purchasable ↗</a>{/if}
  </div>

  <div class="tabs" role="tablist" aria-label="Parameter sets">
    {#each item.variants as x, i}
      <button role="tab" aria-selected={i === tab} class:active={i === tab} class:pending={x.status === "pending"}
        onclick={() => (tab = i)}>{tabLabel(x)}</button>
    {/each}
  </div>

  <div class="tabpanel" role="tabpanel">
    {#if v.status === "pending"}
      <p class="muted status">Parameterisation for this charge state hasn't finished yet.</p>
    {:else}
      <p class="fit">
        {#if v.fit != null}
          <span class={`score ${v.fitGrade}`}
            title={`Mean of each fitted torsion's final torsion and total scores (lower is better). drFrankenstein grading: good < ${v.fitTol} ≤ fair < ${2 * v.fitTol} ≤ poor.`}>
            Fit {v.fit.toFixed(3)} · {v.fitGrade}</span>
        {:else}
          <span class="muted small">No torsions fitted</span>
        {/if}
      </p>
      {#if v.status === "incomplete"}
        <p class="warn status">Run finished without {v.missing.map((m) => m.toUpperCase()).join(" + ")}; see the report.</p>
      {/if}
      <div class="actions">
        <a class="btn primary" href={reportUrl(v)} target="_blank" rel="noopener">View report</a>
        <a class="btn" href={downloadUrl(v.zip)} download>Download .zip</a>
      </div>
      <div class="files">
        {#each v.files as f}
          <a href={downloadUrl(fileRel(v, f))} download>{f.split(".").pop().toUpperCase()}</a>
        {/each}
      </div>
    {/if}
  </div>

  <footer>
    <button class="ghost" onclick={vote} disabled={voted || !api.enabled}
      title={api.enabled ? "Ask for this ncAA to be re-parameterised at a higher level of theory" : "Voting isn't switched on yet"}>
      ▲ {voted ? "Upvoted" : "Upvote"}{api.votes[item.id] ? ` · ${api.votes[item.id]}` : ""}
    </button>
    <button class="ghost" onclick={() => onreport?.(v)}>Report a problem</button>
    <a class="details" href={`#/ncaa/${encodeURIComponent(item.id)}`}>Details →</a>
  </footer>
  {#if voteMsg}<p class="warn small">{voteMsg}</p>{/if}
</article>

<style>
  .fit { margin: 0; }
  .score { display: inline-block; padding: 0.15em 0.6em; border-radius: 4px; font-size: 0.9em; font-weight: bold; }
  .score.good { background: var(--fit-good); color: #fff; }
  .score.fair { background: var(--fit-fair); color: #000; }
  .score.poor { background: var(--fit-poor); color: #fff; }
  .card { padding: 1rem; display: flex; flex-direction: column; gap: 0.6rem; border: 1px solid #222; }
  .card:hover { border-color: #3a5a3a; }
  header { display: flex; flex-direction: column; min-height: 3.4em; }
  .code { font-size: 1.6em; color: var(--green); text-decoration: none; font-weight: bold; letter-spacing: 0.05em; }
  h2 { font-size: 0.95em; margin: 0; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; }
  .structure { background: #fff; border-radius: 6px; height: 210px; display: flex; align-items: center; justify-content: center; overflow: hidden; }
  .structure img { max-width: 100%; max-height: 100%; height: auto; object-fit: contain; padding: 0.4rem; box-sizing: border-box; }
  .nostruct { color: #777; }
  .meta { min-height: 1.6em; }
  .chip.buy { border-color: #6cf; color: #6cf; text-decoration: none; }
  .chip.buy:hover { background: #6cf; color: #000; }
  .tabs { display: flex; flex-wrap: wrap; gap: 0; border-bottom: 2px solid var(--green); }
  .tabs button { border: none; border-radius: 4px 4px 0 0; background: #1d1d1d; color: #ccc; padding: 0.3em 0.8em; font-size: 0.88em; }
  .tabs button.active { background: var(--green); color: #000; }
  .tabs button.pending:not(.active) { color: #777; font-style: italic; }
  .tabpanel { min-height: 4.8em; }
  .actions { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .files { margin-top: 0.4rem; font-size: 0.85em; display: flex; gap: 0.8rem; }
  .files a::before { content: "↓ "; }
  .status { font-size: 0.85em; margin: 0.3em 0; }
  .warn { color: #ffb347; }
  footer { display: flex; flex-wrap: wrap; gap: 0.4rem; align-items: center; margin-top: auto; padding-top: 0.4rem; border-top: 1px solid var(--line); }
  .ghost { border-color: #444; color: #ccc; font-size: 0.8em; padding: 0.25em 0.5em; white-space: nowrap; }
  .details { margin-left: auto; font-size: 0.85em; white-space: nowrap; }
  .small { font-size: 0.8em; margin: 0; }
</style>
