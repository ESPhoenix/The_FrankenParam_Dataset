<script>
  import { loadDetail } from "../lib/data.js";
  import { reportUrl, fileRel, structureUrl } from "../lib/config.js";
  import { downloadUrl } from "../lib/api.svelte.js";
  import ReportProblem from "./ReportProblem.svelte";

  let { id, item } = $props();
  let d = $state(null);
  let error = $state(null);
  let reporting = $state(null);

  $effect(() => {
    d = null;
    error = null;
    loadDetail(id).then(
      (x) => (d = x),
      (e) => (error = e.message),
    );
  });

  const fmtCharge = (c) => (c > 0 ? `+${c}` : `${c}`);
  const kb = (b) => (b < 1024 ? `${b} B` : `${(b / 1024).toFixed(1)} kB`);
  const doiUrl = (p) => (p.doi ? `https://doi.org/${p.doi}` : p.pmid ? `https://pubmed.ncbi.nlm.nih.gov/${p.pmid}/` : null);
</script>

<main class="wrap">
  <p><a href="#/">← Back to all ncAAs</a></p>
  {#if error}
    <div class="panel pad"><h1>{id}</h1><p>Not in the dataset ({error}).</p></div>
  {:else if !d}
    <p class="muted">Loading {id}…</p>
  {:else}
    <article class="panel pad">
      <div class="top">
        <div class="ident">
          <h1><span class="code">{d.id}</span> {#if d.name && d.name.toUpperCase() !== d.id}<span class="name">{d.name}</span>{/if}</h1>
          {#if d.ccdName && d.ccdName !== d.name}<p class="muted">CCD name: {d.ccdName}</p>{/if}
          <dl class="facts">
            <dt>Formula</dt><dd>{d.formula}</dd>
            {#if d.formulaWeight}<dt>Mass</dt><dd>{d.formulaWeight.toFixed(2)} g/mol</dd>{/if}
            <dt>Heavy atoms</dt><dd>{d.heavyAtomCount ?? "?"}</dd>
            {#if item?.skeleton}<dt>Skeleton</dt><dd>{item.skeleton} {#if d.skeletonSource}<span class="muted">({d.skeletonSource})</span>{/if}</dd>{/if}
            {#if d.parent?.length}<dt>Parent</dt><dd>{d.parent.join(", ")}{d.canonical ? " (canonical amino acid)" : ""}</dd>{/if}
            {#if d.pubchem?.cas?.length}<dt>CAS</dt><dd>{d.pubchem.cas.join(", ")} <span class="muted">(PubChem)</span></dd>{/if}
            {#if d.pubchem?.cid}<dt>PubChem</dt><dd><a href={`https://pubchem.ncbi.nlm.nih.gov/compound/${d.pubchem.cid}`} target="_blank" rel="noopener">CID {d.pubchem.cid}</a></dd>{/if}
            {#if d.ccdType}<dt>CCD type</dt><dd>{d.ccdType}</dd>{/if}
            <dt>Origin</dt><dd>{d.origin} <span class="muted">({d.originReason})</span></dd>
            {#if d.mondetClass}<dt>Class</dt><dd>{d.mondetClass}</dd>{/if}
            {#if d.nStructures}<dt>PDB entries</dt><dd>{d.nStructures}</dd>{/if}
            {#if d.inchikey}<dt>InChIKey</dt><dd class="mono">{d.inchikey}</dd>{/if}
            {#if d.smiles}<dt>SMILES</dt><dd class="mono wrapword">{d.smiles}</dd>{/if}
          </dl>
          <p>
            {#each d.functionalGroups as g}<span class="chip">{g}</span>{/each}
            {#each d.purpose as p}<span class="chip yellow">{p}</span>{/each}
          </p>
          {#if d.photophysics}
            <p>Absorption maximum: <b>{d.photophysics.lambdaMaxNm} nm</b>{#if d.photophysics.solvent} in {d.photophysics.solvent}{/if}
              {#if d.photophysics.doi}(<a href={`https://doi.org/${d.photophysics.doi}`} target="_blank" rel="noopener">source</a>){/if}</p>
          {:else if d.photophysicsCandidate}
            <p class="muted">Possible chromophore; no absorption data curated yet.</p>
          {/if}
        </div>
        <div class="structure">
          {#if item?.structure !== false}<img src={structureUrl(d.id)} alt={`Structure of ${d.name || d.id}`}
            onload={(e) => (e.currentTarget.style.width = `${e.currentTarget.naturalWidth * 2.6}px`)} />{/if}
          <p class="muted small">Grey stubs: neighbouring backbone in a peptide.</p>
          {#if d.stereoVerified === false}<p class="muted small">Stereo not verified against the CCD, so it is drawn without stereo.</p>{/if}
        </div>
      </div>

      <h2>Parameter sets</h2>
      <div class="sets">
        {#each d.variants as v}
          {@const m = v.run}
          <section class="set">
            <h3>{v.backboneLabel} · charge {fmtCharge(v.charge)}</h3>
            {#if v.status === "pending"}
              <p class="muted">Not finished yet.</p>
            {:else}
              {#if v.status === "incomplete"}<p class="warn">Missing {v.missing.map((x) => x.toUpperCase()).join(" + ")}.</p>{/if}
              {#if m}
                <dl class="facts small">
                  <dt>Charges</dt><dd>{m.chargeProtocol}</dd>
                  <dt>Multiplicity</dt><dd>{m.multiplicity}</dd>
                  <dt>Atoms</dt><dd>{m.nAtoms}</dd>
                  <dt>Conformers</dt><dd>{m.nConformers}</dd>
                  <dt>Torsions fitted</dt><dd>{m.nTorsionsFitted}{#if m.nTorsionsConverged != null}{" "}({m.nTorsionsConverged} converged){/if}</dd>
                  {#if v.fit != null}
                    <dt>Fit score</dt>
                    <dd><span class={`score ${v.fitGrade}`}>{v.fit.toFixed(3)} · {v.fitGrade}</span>
                      {#if v.fitDetail}<br /><span class="muted">torsions: <span class="g">{v.fitDetail.nGood} good</span>,
                        <span class="f">{v.fitDetail.nFair} fair</span>, <span class="p">{v.fitDetail.nPoor} poor</span>
                        (tol {v.fitTol})</span>{/if}</dd>
                  {/if}
                  {#if m.wallHours}<dt>Run time</dt><dd>{m.wallHours} h</dd>{/if}
                  {#if v.residueName && v.residueName !== d.id}<dt>Residue name</dt><dd>{v.residueName}</dd>{/if}
                </dl>
              {/if}
              <div class="actions">
                <a class="btn primary" href={reportUrl(v)} target="_blank" rel="noopener">View report</a>
                <a class="btn" href={downloadUrl(v.zip)} download>Download .zip</a>
              </div>
              <ul class="filelist">
                {#each v.files as f}
                  {@const size = m?.fileBytes?.[f]}
                  <li><a href={downloadUrl(fileRel(v, f))} download>{f}</a>{#if size}{" "}<span class="muted">{kb(size)}</span>{/if}</li>
                {/each}
              </ul>
            {/if}
            <button class="ghost" onclick={() => (reporting = v)}>Report a problem</button>
          </section>
        {/each}
      </div>

      {#if d.keywords?.length}
        <h2>Keywords</h2>
        <ul class="kw">
          {#each d.keywords as k}
            <li><span class="chip green">{k.keyword}</span> <span class="muted small">{k.because.join("; ")}</span></li>
          {/each}
        </ul>
      {/if}

      {#if d.pubchem && (d.pubchem.nVendors || Object.keys(d.pubchem.protected || {}).length)}
        <h2>Availability</h2>
        <p class="muted small">Vendors that list this exact structure (stereo included) in PubChem. Check with the vendor; listings can be out of date.</p>
        <div class="sets">
          {#if d.pubchem.nVendors}
            <section class="set">
              <h3>Free amino acid · {d.pubchem.nVendors} vendor{d.pubchem.nVendors === 1 ? "" : "s"}</h3>
              <ul class="vendors">
                {#each d.pubchem.vendors as v}<li>{#if v.url}<a href={v.url} target="_blank" rel="noopener">{v.name}</a>{:else}{v.name}{/if}</li>{/each}
              </ul>
              {#if d.pubchem.nVendors > d.pubchem.vendors.length}
                <a class="small" href={`https://pubchem.ncbi.nlm.nih.gov/compound/${d.pubchem.cid}#section=Chemical-Vendors`} target="_blank" rel="noopener">All {d.pubchem.nVendors} on PubChem →</a>
              {/if}
            </section>
          {/if}
          {#each Object.entries(d.pubchem.protected || {}) as [g, p]}
            <section class="set">
              <h3>{g}-Nα building block (for SPPS)</h3>
              <p class="small"><a href={`https://pubchem.ncbi.nlm.nih.gov/compound/${p.cid}`} target="_blank" rel="noopener">{p.title || `CID ${p.cid}`}</a></p>
              {#if p.nVendors}
                <ul class="vendors">
                  {#each p.vendors as v}<li>{#if v.url}<a href={v.url} target="_blank" rel="noopener">{v.name}</a>{:else}{v.name}{/if}</li>{/each}
                </ul>
                {#if p.nVendors > p.vendors.length}<a class="small" href={`https://pubchem.ncbi.nlm.nih.gov/compound/${p.cid}#section=Chemical-Vendors`} target="_blank" rel="noopener">All {p.nVendors} on PubChem →</a>{/if}
              {:else}
                <p class="muted small">In PubChem, but no vendor listed.</p>
              {/if}
            </section>
          {/each}
        </div>
        <p class="muted small">Only Nα protection is looked up; side-chain protected forms (e.g. Fmoc-Lys(Boc)-OH) are not.</p>
      {/if}

      {#if d.pkaMeasured?.length}
        <h2>Measured pKa</h2>
        <p class="muted small">Aqueous values for the free amino acid, so they include the α-amino and α-carboxyl groups as well as the side chain.
          From the IUPAC Digitized pKa Dataset (reproduced by permission of IUPAC, CC BY-NC 4.0).</p>
        <table class="pka">
          <thead><tr><th>Type</th><th>pKa</th><th>T (°C)</th><th>Assessment</th><th>Reference</th></tr></thead>
          <tbody>
            {#each d.pkaMeasured as r}
              <tr><td>{r.type}</td><td>{r.value}</td><td>{r.T}</td><td>{r.assessment}</td><td class="small">{r.ref}</td></tr>
            {/each}
          </tbody>
        </table>
      {/if}

      {#if d.pkaPredicted?.length}
        <h2>Predicted pKa</h2>
        <p class="muted small">Machine-learning predictions from <a href="https://doi.org/10.1021/acs.jctc.4c00328" target="_blank" rel="noopener">QupKake</a>
          (GFN2-xTB features, implicit water) on the Chemical Component Dictionary form of {d.id}, one value per predicted site.
          For a basic site the value is the pKa of its protonated form. Not measured: treat as an estimate.
          "Used" marks the sites that set the protonation state parameterised here.</p>
        <table class="pka">
          <thead><tr><th>Atom</th><th>Site</th><th>pKa</th><th>Used</th></tr></thead>
          <tbody>
            {#each d.pkaPredicted as s}
              <tr><td>{s.atom} <span class="muted">({s.element})</span></td><td>{s.type}</td><td>{s.pka.toFixed(1)}</td><td>{s.usedForProtonation ? "yes" : ""}</td></tr>
            {/each}
          </tbody>
        </table>
      {/if}

      {#if d.pubchem?.synthesis?.length}
        <h2>Synthesis</h2>
        <ul class="small">{#each d.pubchem.synthesis as s}<li>{s}</li>{/each}</ul>
        <p class="muted small">From PubChem.</p>
      {/if}

      {#if d.publications?.length}
        <h2>Publications using {d.id}</h2>
        <p class="muted small">Primary citations of PDB entries containing {d.id}; papers that name it in the title or abstract first, then by citations (OpenAlex).</p>
        <ol class="pubs">
          {#each d.publications as p}
            <li>
              {#if doiUrl(p)}<a href={doiUrl(p)} target="_blank" rel="noopener">{p.title}</a>{:else}{p.title}{/if}
              <span class="muted">{p.journal ?? ""} {p.year ?? ""} · {p.citations ?? 0} citations · PDB {p.pdb.join(", ")}</span>
              {#if p.mentionsNcAA}<span class="chip green">mentions {d.id}</span>{/if}
            </li>
          {/each}
        </ol>
        {#if d.nPapers > d.publications.length}<p class="muted small">Showing {d.publications.length} of {d.nPapers}.</p>{/if}
      {/if}

      {#if d.descriptions?.length || d.organisms?.length || d.aaRS?.length}
        <h2>Context</h2>
        {#if d.descriptions?.length}<p><b>Found in:</b> {d.descriptions.slice(0, 12).join("; ")}{d.descriptions.length > 12 ? "…" : ""}</p>{/if}
        {#if d.organisms?.length}<p><b>Organisms:</b> {d.organisms.slice(0, 12).join("; ")}{d.organisms.length > 12 ? "…" : ""}</p>{/if}
        {#if d.aaRS?.length}<p><b>Genetic code expansion (iNClusive):</b> {d.aaRS.length} synthetase entr{d.aaRS.length === 1 ? "y" : "ies"}</p>{/if}
      {/if}

      {#if d.synonyms?.length > 1}
        <h2>Synonyms</h2>
        <p class="small">{d.synonyms.join(" · ")}</p>
      {/if}

      <p class="muted small">
        Sources: {d.sources.join(", ")} ·
        <a href={`https://www.rcsb.org/ligand/${d.id}`} target="_blank" rel="noopener">RCSB ligand page</a> ·
        <a href={`https://mondet.tuebingen.mpg.de/`} target="_blank" rel="noopener">MONDE⋅T</a>
      </p>
    </article>
  {/if}
</main>

{#if reporting && d}
  <ReportProblem item={d} variant={reporting} onclose={() => (reporting = null)} />
{/if}

<style>
  .pad { padding: 2rem; }
  .top { display: grid; grid-template-columns: 1fr 420px; gap: 2rem; }
  h1 { font-size: 1.6em; }
  .code { color: var(--green); font-weight: bold; margin-right: 0.4em; }
  .name { color: var(--yellow); }
  h2 { margin-top: 2rem; border-bottom: 1px solid var(--line); padding-bottom: 0.3em; }
  .facts { display: grid; grid-template-columns: max-content 1fr; gap: 0.2em 1em; }
  .facts dt { color: var(--muted); }
  .facts dd { margin: 0; }
  .mono { font-size: 0.85em; }
  .wrapword { word-break: break-all; }
  .structure { background: #fff; border-radius: 6px; padding: 0.5rem; align-self: start; text-align: center; }
  .structure img { max-width: 100%; }
  .structure .muted { color: #666; margin: 0; }
  .small { font-size: 0.85em; }
  .sets { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 1rem; }
  .set { border: 1px solid #333; border-radius: 6px; padding: 1rem; background: rgba(0,0,0,0.4); }
  .actions { display: flex; gap: 0.5rem; margin: 0.6rem 0; }
  .filelist { list-style: none; padding: 0; margin: 0 0 0.6rem; font-size: 0.9em; }
  .ghost { border-color: #444; color: #ccc; font-size: 0.82em; }
  .pubs li { margin-bottom: 0.6em; }
  .pubs .muted { display: block; font-size: 0.85em; }
  .warn { color: #ffb347; }
  .kw { list-style: none; padding: 0; }
  .kw li { margin-bottom: 0.3em; }
  .vendors { columns: 2; font-size: 0.88em; padding-left: 1.1em; margin: 0.4em 0; }
  .score { display: inline-block; padding: 0.05em 0.5em; border-radius: 4px; font-weight: bold; }
  .score.good { background: var(--fit-good); color: #fff; }
  .score.fair { background: var(--fit-fair); color: #000; }
  .score.poor { background: var(--fit-poor); color: #fff; }
  .g { color: var(--fit-good-text); } .f { color: var(--fit-fair); } .p { color: var(--fit-poor-text); }
  .pka { border-collapse: collapse; font-size: 0.9em; width: 100%; }
  .pka th, .pka td { border-bottom: 1px solid var(--line); padding: 0.3em 0.6em; text-align: left; vertical-align: top; }
  .pka th { color: var(--yellow); font-weight: normal; }
  @media (max-width: 900px) { .top { grid-template-columns: 1fr; } }
</style>
