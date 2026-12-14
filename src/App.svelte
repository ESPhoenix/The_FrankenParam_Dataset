<script>
  import { loadIndex } from "./lib/data.js";
  import Hero from "./components/Hero.svelte";
  import Browser from "./components/Browser.svelte";
  import Detail from "./components/Detail.svelte";
  import Footer from "./components/Footer.svelte";

  // Routes: #/  (home, filters in the query: #/?q=...)   #/ncaa/CODE  (one ncAA)
  let hash = $state(location.hash);
  $effect(() => {
    const on = () => (hash = location.hash);
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  });

  const route = $derived.by(() => {
    const h = hash.replace(/^#\/?/, "");
    const m = h.match(/^ncaa\/([^?/]+)/);
    if (m) return { name: "ncaa", id: decodeURIComponent(m[1]) };
    return { name: "home", query: h.includes("?") ? h.slice(h.indexOf("?") + 1) : "" };
  });

  let data = $state(null);
  let error = $state(null);
  loadIndex().then((d) => (data = d), (e) => (error = e.message));

  $effect(() => {
    if (route.name === "ncaa") window.scrollTo(0, 0);
  });
</script>

{#if error}
  <main class="wrap"><div class="panel" style="padding:2rem"><h1>Could not load the dataset</h1><p>{error}</p></div></main>
{:else if !data}
  <main class="wrap"><p class="muted">Loading the dataset…</p></main>
{:else if route.name === "ncaa"}
  <Detail id={route.id} item={data.items.find((i) => i.id === route.id)} />
{:else}
  <Hero items={data.items} />
  <Browser {data} query={route.query} />
{/if}
<Footer />
