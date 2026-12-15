# The FrankenParam Dataset

AMBER parameters for non-canonical amino acids (ncAAs), generated with
[drFrankenstein](https://github.com/wells-wood-research/drFrankenstein). Search and filter the ncAAs, read
each run's parameterisation report, and download its `FRCMOD`, `LIB` and `MOL2` files.

## How it fits together

| Piece | Where | What |
|---|---|---|
| Site (Svelte) | Cloudflare Pages, `dist/` | search, filters, cards, compound pages; `public/data/` (index, details, SVGs) |
| API | Cloudflare Pages Functions, `functions/` + `server/` | upvotes, problem reports, download counts (D1) |
| Reports and files | Cloudflare R2 | `compounds/…/report/`, `params/`, zips, `_shared/` theme images |

## Data pipeline

All metadata comes from the drFrankenstein run files, the RCSB Chemical Component Dictionary (CCD), MONDE⋅T
(CC BY 4.0), OpenAlex, PubChem and the IUPAC Digitized pKa Dataset (CC BY-NC 4.0). Nothing is calculated
except the checks below.

```bash
PY=/opt/anaconda3/envs/drMD/bin/python   # needs rdkit, yaml, requests
# 1. slim copies of every run's 07_final_creation + 08_Parameterisation_Report (resumable)
$PY scripts/collect.py --src /mnt/scratch/FrankenParam_finished --out ~/FrankenParam_web --jobs 16 --ffmpeg $(which ffmpeg)
# 2. download CCD, RCSB, MONDE⋅T and OpenAlex data for every input code (cached in build_data/cache)
$PY scripts/harvest.py --all --codes-from ~/FrankenParam_web/index.json
# 3. names, purposes, origin, publications, functional groups, skeleton, keywords -> build_data/metadata.json
$PY scripts/build_metadata.py --all --codes-from ~/FrankenParam_web/index.json
# 3b. PubChem (CAS, vendors, Fmoc/Boc building blocks, synthesis refs; exact InChIKey match), then rerun step 3
$PY scripts/harvest_pubchem.py --jobs 2
# 3c. QupKake predicted pKa per site (needs the qupkake env and the source_sdf/ of the original
#     protonate_pdbs.py run, to check each molecule is the one that was protonated) -> build_data/qupkake_pka/
~/.conda-envs/qupkake/bin/python scripts/qupkake/predict_pka.py --cif-dir build_data/cache/ccd --source-sdf build_data/03_protonated_pdbs_qupkake/source_sdf --out build_data/qupkake_pka --workers 30
# 4. structure drawings -> public/data/structures/ (shrunk by optimise_svg.py and checked to draw the same
#    paths; RDKit originals in build_data/structures_raw/) + build_data/draw_review.tsv
$PY scripts/draw_structures.py
# 4b. average torsion-fit score per parameter set, read from each report -> build_data/fit_scores.json
$PY scripts/fit_scores.py --collected ~/FrankenParam_web
# 5. the files the site loads -> public/data/
$PY scripts/build_site_index.py --collected ~/FrankenParam_web
# 6. reports and parameter files -> R2
scripts/upload_r2.sh
```

How the data is checked:
- **Molecules** are built from CCD atom and bond tables with RDKit. They must match the CCD formula, charge and
  InChIKey.
- **Stereo not verified tier:** if only stereo or protonation differs from the CCD InChIKey, the molecule is
  still used for functional groups. It is drawn without stereo and labelled "stereo not verified".
- **Drawings** are read back and compared with the CCD (InChIKey after removing the backbone stubs).
  Anything that fails is listed for review instead of being shown.

Manual corrections go in `data_curation/`: `names_override.tsv`, `origin_override.tsv`,
`purpose_override.tsv` and `photophysics.json`.

## Deployment (Cloudflare)

1. **R2 bucket**
   1. Create a bucket in R2, e.g. `frankenparam`.
   2. Under Settings > Public access, connect a custom domain, or turn on the `r2.dev` URL. The `r2.dev`
      URL is rate-limited, so use a custom domain for real traffic.
   3. Create an R2 API token with *Object Read & Write* on that bucket. Put the account ID and keys in
      `~/.config/frankenparam-r2.env` (see the header of `scripts/upload_r2.sh`).
   4. Run `scripts/upload_r2.sh`.
2. **D1 database**
   1. Create a D1 database, e.g. `frankenparam`. The tables are created automatically on first use.
   2. In the Pages project, go to Settings > Bindings and add a *D1 database* binding named `DB`.
3. **Pages variables** (Settings > Variables and Secrets):
   - `VITE_DATA_URL`: the bucket's public URL, with a trailing slash.
   - `VOTER_SALT` and `ADMIN_TOKEN`: long random strings, saved as secrets.
4. Redeploy. Upvotes, problem reports and download counting switch on automatically once `/api/stats`
   answers. Without `DB`, the site still works: reports become GitHub issues and upvoting is hidden.

Build settings: framework preset *None*, build command `npm run build`, output directory `dist`, and
`NODE_VERSION=22`.

### Reading reports, votes and downloads

```bash
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://<site>/api/admin/reports      # open problem reports
curl -X POST -H "Authorization: Bearer $ADMIN_TOKEN" https://<site>/api/admin/reports/<id>/resolve
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://<site>/api/admin/votes        # re-parameterisation priority
curl -H "Authorization: Bearer $ADMIN_TOKEN" "https://<site>/api/admin/downloads?days=30"
```

No IP addresses are stored. Votes and reports keep a salted hash, used for one vote per visitor and to
rate-limit reports. Download counts are per ncAA, file type and day only.

## Development

```bash
npm install
npm run dev      # http://localhost:5173, reports/files served from ~/FrankenParam_web at /collected/
npm run build
npx wrangler pages dev dist --d1 DB=local   # optional: run with the API locally
```
