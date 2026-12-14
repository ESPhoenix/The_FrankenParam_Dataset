<script>
  import { reportUrl, fileUrl, zipUrl, structureUrl } from "../lib/config.js";
  import { apiEnabled, hasVoted, upvote, countedUrl } from "../lib/api.js";

  let { item, votes = 0, onreport } = $props();

  // Prefer a tab with a finished run.
  let tab = $state(Math.max(0, item.variants.findIndex((v) => v.status !== "pending")));
  const v = $derived(item.variants[tab]);
  const mixedBackbones = $derived(new Set(item.variants.map((x) => x.backbone)).size > 1);

  let voted = $state(hasVoted(item.id));
  let extraVotes = $state(0);
  let voteMsg = $state("");
  async function vote() {
    try {
      await upvote(item.id);
      if (!voted) extraVotes += 1;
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
      <img src={structureUrl(item.id)} alt={`Structure of ${item.name || item.id}`} loading="lazy"
        onload={(e) => (e.currentTarget.style.width = `${e.currentTarget.naturalWidth * 1.9}px`)} />
    {:else}
      <span class="nostruct">No drawing yet</span>
    {/if}
  </a>

  <div class="meta">
    <span class="chip yellow">{item.heavyAtoms ?? "?"} heavy atoms</span>
    <span class="chip">{item.origin}</span>
    {#each item.groups.slice(0, 4) as g}<span class="chip">{g}</span>{/each}
    {#if item.groups.length > 4}<span class="chip muted">+{item.groups.length - 4}</span>{/if}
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
      {#if v.status === "incomplete"}
        <p class="warn status">Run finished without {v.missing.map((m) => m.toUpperCase()).join(" + ")}; see the report.</p>
      {/if}
      <div class="actions">
        <a class="btn primary" href={reportUrl(v)} target="_blank" rel="noopener">View report</a>
        <a class="btn" href={countedUrl(zipUrl(v), item.id, v.zip.split("/").pop())} download>Download .zip</a>
      </div>
      <div class="files">
        {#each v.files as f}
          <a href={countedUrl(fileUrl(v, f), item.id, f)} download>{f.split(".").pop().toUpperCase()}</a>
        {/each}
      </div>
    {/if}
  </div>

  <footer>
    <button class="ghost" onclick={vote} disabled={voted || !apiEnabled}
      title={apiEnabled ? "Ask for this ncAA to be re-parameterised at a higher level of theory" : "Voting isn't switched on yet"}>
      ▲ {voted ? "Upvoted" : "Upvote"}{votes + extraVotes ? ` · ${votes + extraVotes}` : ""}
    </button>
    <button class="ghost" onclick={() => onreport?.(v)}>Report a problem</button>
    <a class="details" href={`#/ncaa/${encodeURIComponent(item.id)}`}>Details →</a>
  </footer>
  {#if voteMsg}<p class="warn small">{voteMsg}</p>{/if}
</article>

<style>
  .card { padding: 1rem; display: flex; flex-direction: column; gap: 0.6rem; border: 1px solid #222; }
  .card:hover { border-color: #3a5a3a; }
  header { display: flex; flex-direction: column; min-height: 3.4em; }
  .code { font-size: 1.6em; color: var(--green); text-decoration: none; font-weight: bold; letter-spacing: 0.05em; }
  h2 { font-size: 0.95em; margin: 0; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; }
  .structure { background: #fff; border-radius: 6px; height: 210px; display: flex; align-items: center; justify-content: center; overflow: hidden; }
  .structure img { max-width: 100%; max-height: 100%; object-fit: contain; padding: 0.4rem; }
  .nostruct { color: #777; }
  .meta { min-height: 1.6em; }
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
