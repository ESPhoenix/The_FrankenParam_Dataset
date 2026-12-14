# Plan: building the real FrankenParam Dataset site

This plan implements `TO_DO.md`. It's based on what the data and the external sources actually contain, checked on 2026-12-14.

## What we're working with

| | |
|---|---|
| Input compounds | 3,374 runs (`.FrankenParam_Dataset_Inputs`), but only **1,838 unique CCD codes**. 1,536 codes were run twice, once as `alpha_amino_acids` and once as `non_alpha_amino_acids`, with different input structures and charges (e.g. 02A: charge 0 vs +1). |
| Finished runs | 1,503 archives in `/mnt/scratch/FrankenParam_finished` (1.4 TB). |
| Slimmed web output | `scripts/collect.py`: ~5.6 MB per run, so ~8.5 GB for 1,503 runs. That's ~240 files per run (~360k files in total), and ~70% of them are tiny conformer-viewer HTMLs. |
| Known broken runs | Residue names that tleap parses as numbers (`004`, `823`, and `03E`/`06E`, which it reads as `3e0`/`6e0`) give no `.lib`/`.mol2`. That's ~4% of the 100-run sample. 5-character codes are written under a 3-character residue name (`A1H45` → `A1H`), which can collide with other codes. |

### External sources (all checked)

| Source | Access | What it gives us |
|---|---|---|
| **MONDE⋅T** (Tübingen, CC BY 4.0) | Static CSVs at `https://mondet.tuebingen.mpg.de/static/data/…`: `mondet-2026-Nov-Waldherr-Freimann.csv` (main, tab-separated), `…-noncanonical-classes.csv`, `synthetases/…-synthetases.csv` (iNClusive) | Covers **1,811 / 1,838** of our codes (all 100 of the sample). Per code: name, the PDB entries it occurs in, entity **description** (e.g. "TSUSHIMYCIN"), **source organism** ("synthetic construct" vs a species), experiment and resolution, class (L-/D-/β-/γ-amino acid, chromophore, caps, parent amino acid), aaRS availability. The iNClusive table (81 of our codes) adds a short name, an **application** (click chemistry, photo-crosslinking, fluorescent probe…) and a DOI. |
| **RCSB PDB** | `data.rcsb.org/rest/v1/core/chemcomp/{CCD}`, GraphQL `data.rcsb.org/graphql` | Preferred and systematic names plus synonyms, formula, **formal charge**, **atom counts (total/heavy)**, SMILES/InChI, protein-modification annotation (`pdbx_chem_comp_pcm`, e.g. "Methylation of ASP"), DrugBank/PubChem cross-references. Batch GraphQL returns the **primary citation** (title, PMID, DOI, year) for each PDB entry. |
| **OpenAlex** / **Europe PMC** | `api.openalex.org/works/pmid:{id}`, Europe PMC REST | Citation counts (OpenAlex `cited_by_count`), and abstracts for checking whether a paper is actually about the ncAA. |

Nothing is calculated by us. Every value on the site comes from one of these sources or from the drFrankenstein outputs, and is stored with its source.

---

## Phase 0: decisions needed before building (blocking)

1. **Hosting** (see Phase 5): everything on `lilis.bio.ed.ac.uk`, or Cloudflare Pages for the front end and lilis for data and API? *Needs Chris for access.*
2. **Functional groups**: no source provides these. Options:
   (a) RCSB `pdbx_chem_comp_pcm` modification types only. These are partial and PTM-centric ("Methylation", "Phosphorylation").
   (b) Substructure matching (SMARTS) on the RCSB-deposited SMILES. This is a pattern lookup on the deposited structure, not a property calculation, but it does run code. **Recommended: (b) with (a) as extra tags**, if you're OK with it.
3. **Alpha vs non-alpha variants**: show one card per CCD code with both parameter sets (recommended), or one card per run?
4. **Structure diagrams**: does "Octet" mean a specific program you want us to use? If it isn't scriptable, I'd use RDKit's ChemDraw-style (ACS 1996) drawing mode to render SVGs (Phase 2).

## Phase 1: metadata harvest (`scripts/harvest_metadata.py`)

This downloads and caches raw responses under `build_data/cache/` so re-runs are offline and reproducible. It writes `ccd_metadata.json` with a `source` for every field. It is rate-limited and resumable, and uses a generic User-Agent (no personal email).

| Site field (TO_DO) | Source → rule |
|---|---|
| CCD code | input folder names |
| Human-readable name | iNClusive short name → shortest RCSB synonym that isn't an IUPAC/systematic name → RCSB preferred name. Title-cased. Plus `names_override.tsv` for hand curation (e.g. "N-Methyl Histidine"). |
| Number of atoms (slider) | RCSB `atom_count_heavy` (doesn't depend on protonation). Also show the atom count of our parameterised residue from the mol2. |
| Charge | the charge we parameterised (from `drFrankenstein.yaml`, per variant), and RCSB formal charge |
| Functional groups | decision 0.2 |
| Purpose in parent publications | MonDeT entity **descriptions** + iNClusive **application** + primary citation titles. These are mapped by explicit keyword rules onto a small vocabulary (*natural product / antibiotic, post-translational modification, genetic-code-expansion probe, therapeutic peptide, chromophore / fluorescent protein, enzyme mechanism, other*). The raw text stays visible on the detail page, and an override file covers rule mistakes. |
| Natural / synthetic | Rules, in order: RCSB PCM annotation (natural PTM) → MonDeT source organism (only "synthetic construct" → synthetic; a natural-product organism → natural) → iNClusive presence (genetically encoded, synthetic). Otherwise "unclear". A species like *E. coli* alone doesn't prove the ncAA is natural, because genetic-code-expansion proteins are expressed in it, so the rules must not over-claim. |
| Photophysical / λmax | No structured source exists. Candidates are MonDeT class `chromophore` (94 codes), plus iNClusive applications mentioning fluorescence or photo-reactivity. For those (~100–150), Europe PMC literature search for absorption maxima, then **manual check** before anything is shown. Every other code shows "no data". |
| Publications (max 10) | MonDeT PDB entry list → RCSB GraphQL primary citations (deduplicated) → OpenAlex citation count + Europe PMC abstract. Score = citations × boost if the ncAA's code, name or synonym appears in the title or abstract (the "emphasis on the ncAA" requirement). Keep the top 10, add iNClusive DOIs, and drop entries with no PMID or DOI. |

The 27 codes missing from MonDeT fall back to RCSB only.

## Phase 2: structure diagrams (`scripts/draw_structures.py`)

- One SVG per code (and per variant if the variants differ), pre-rendered at build time, a few kB each.
- Drawn from the **capped** structure drFrankenstein parameterised (`*_capped.mol2`, from the archive's `04_parameter_assembly/` or `06_*`). The ncAA is drawn in black ChemDraw style, and the cap atoms (the neighbouring backbone) are drawn thin and light grey with "~" breaks, so it's clear how the residue joins the chain.
- Skeletal formula: implicit carbons and hydrogens, wedges from the deposited stereochemistry, and a consistent bond length so cards look uniform.

## Phase 3: collect the whole dataset

- Run `collect.py` on all 1,503 archives (~13 s each with 12 workers, so ~30 min), then again whenever more runs finish (it's resumable).
- **Extend it to** also extract `*_capped.mol2` for the diagrams, group the alpha and non-alpha variants under one code, and record residue-name collisions (3-character names) so the card can warn about them.
- **Consider merging the conformer-viewer HTMLs** into one file per run. That would take the file count from ~360k to ~110k, but it means editing the report's JS. Only worth doing if the host struggles with that many files.
- Report broken runs (numeric residue names) back to drFrankenstein. Re-running them after a fix is outside this plan.

## Phase 4: front end

Built with Vite, as now. I'd move to **Svelte** for components, routing and state, because the filter UI is too big for vanilla JS.

- **Hero page**: what the dataset is, the headline numbers (from the index), how to cite, search box → browse.
- **Search and filter engine**, all in the browser. The index for ~1,838 codes is about 4 MB raw (~0.6 MB gzipped), so it doesn't need a server.
  - Fuzzy search over code, names and synonyms (MiniSearch).
  - Filters: atom-count range slider, functional groups (multi-select), charge, purpose, natural/synthetic, has photophysical data, backbone type, size bin, parameter status.
  - Filter state lives in the URL, so a view can be shared.
- **Cards**: CCD code, human name, SVG diagram, charge and atom count, **View report** and **Download (.frcmod, .lib, .mol2, or zip)**, upvote count and button, **Report a problem**. A warning badge for incomplete runs or residue-name collisions.
- **Detail page** per code: both variants, metadata with sources, the publications list, run settings (from `meta.json`), and a link to MonDeT and RCSB.

## Phase 5: backend and hosting

**What's needed**
- Static: ~8.5 GB of reports and parameters (no raw archives).
- Dynamic: **upvotes**, **problem reports**, **download counts**.

**Recommended (if lilis access comes through): everything on lilis**
- nginx serves the site build and `/data/` (the collected tree). 8.5 GB is fine, and file count isn't a problem on a normal filesystem.
- A small API (FastAPI + SQLite, behind nginx):
  - `POST /api/vote/{code}`: one vote per browser, enforced with a cookie and rate limiting by a salted IP hash. No accounts, and no raw IPs stored.
  - `POST /api/report`: problem reports with code, category and text. Stored in the database, and optionally emailed or turned into a GitHub issue.
  - `GET /download/{code}/{file}`: increments the counter, then serves the file (nginx `X-Accel-Redirect`, so it stays fast).
  - `GET /api/stats`: votes and download counts for the cards.
  - An admin export of the upvote ranking, which is the queue for re-parameterising at a higher level of theory.
- Backups: a nightly copy of the SQLite file.
- **To ask Chris**: a virtual host or subdomain, about 15 GB of disk, permission to run one small Python service, HTTPS (university certificate or Let's Encrypt), and whether university policy needs a privacy notice. Probably a short one, since we keep only hashed IPs.

**Alternative (no lilis access yet): all on Cloudflare**
- The front end on Pages (already set up).
- Data in **R2**. 8.5 GB fits the free tier, with no file limit and free egress.
- API on **Workers + D1** (the same three endpoints; downloads go through a Worker that counts, then redirects to R2).
- The front end reads the data and API locations from one config value, so moving to lilis later only changes that setting.

## Order of work

1. Phase 0 decisions, and email Chris about lilis (it takes the longest).
2. Phase 1 harvest: build and check it on the 100-run sample, eyeballing names, purposes and publications, then run it on all 1,838 codes.
3. Phase 2 diagrams for the sample. Review the drawing style with you before rendering everything.
4. Phase 4 front end on the sample data, deployed to Cloudflare Pages for review.
5. Phase 3 full collection.
6. Phase 5 backend on whichever host is available, then switch the front end's data and API settings.
7. Photophysical curation and name overrides: ongoing manual work, tracked in the override files.
