<script>
  import { api, reportProblem } from "../lib/api.svelte.js";

  let { item, variant, onclose } = $props();
  const KINDS = ["Wrong structure or drawing", "Wrong name or metadata", "Parameter files broken or missing", "Bad fit or unphysical behaviour in simulation", "Other"];
  let kind = $state(KINDS[0]);
  let message = $state("");
  let email = $state("");
  let state = $state("idle"); // idle | sending | sent | error
  let error = $state("");
  let dialog;

  $effect(() => {
    dialog.showModal();
  });

  const where = $derived(variant?.path ? `${variant.backboneLabel}, ${variant.label}` : "general");
  const issueUrl = $derived(
    "https://github.com/ESPhoenix/The_FrankenParam_Dataset/issues/new?" +
      new URLSearchParams({ title: `[${item.id}] ${kind}`, body: `ncAA: ${item.id}\nParameter set: ${where}\n\n${message}` }),
  );

  async function submit(e) {
    e.preventDefault();
    state = "sending";
    try {
      await reportProblem({ id: item.id, variant: variant?.path ?? null, kind, message, email });
      state = "sent";
    } catch (err) {
      error = err.message;
      state = "error";
    }
  }
</script>

<dialog bind:this={dialog} onclose={onclose} class="panel">
  <h2>Report a problem with {item.id}</h2>
  <p class="muted">Parameter set: {where}</p>
  {#if state === "sent"}
    <p>Thanks, we've got it.</p>
    <button onclick={() => dialog.close()}>Close</button>
  {:else}
    <form onsubmit={submit}>
      <label>What's wrong?
        <select bind:value={kind}>{#each KINDS as k}<option>{k}</option>{/each}</select>
      </label>
      <label>Details
        <textarea rows="5" bind:value={message} required placeholder="What did you see, and what did you expect?"></textarea>
      </label>
      {#if api.enabled}
        <label>Email <span class="muted">(optional, if you'd like a reply)</span>
          <input type="email" bind:value={email} />
        </label>
      {/if}
      {#if state === "error"}<p class="warn">{error}</p>{/if}
      <div class="row">
        {#if api.enabled}
          <button class="primary" type="submit" disabled={state === "sending" || !message.trim()}>{state === "sending" ? "Sending…" : "Send"}</button>
        {:else}
          <a class="btn primary" href={issueUrl} target="_blank" rel="noopener">Open as a GitHub issue</a>
        {/if}
        <button type="button" onclick={() => dialog.close()}>Cancel</button>
      </div>
    </form>
  {/if}
</dialog>

<style>
  dialog { color: var(--text); border: 1px solid var(--green); max-width: 34rem; width: calc(100% - 2rem); padding: 1.5rem; }
  dialog::backdrop { background: rgba(0, 0, 0, 0.7); }
  form { display: flex; flex-direction: column; gap: 0.8rem; }
  label { display: flex; flex-direction: column; gap: 0.3em; font-size: 0.9em; }
  textarea { background: #0b0b0b; border: 1px solid #444; border-radius: 4px; padding: 0.5em; font: inherit; color: inherit; }
  .row { display: flex; gap: 0.5rem; }
  .warn { color: #ffb347; }
</style>
