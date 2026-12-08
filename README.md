# The_FrankenParam_Dataset
Website hosting the FrankenParam Dataset: force-field parameters for non-standard amino acids, generated with drFrankenstein.

The site is static and lives in `docs/` (serve it with GitHub Pages: Settings → Pages → Branch `main`, folder `/docs`).

## Updating the catalogue
`docs/data/molecules.json` is built from the campaign manifest and archive ledger:

    python3 tools/build_catalogue.py build_data/manifest.tsv build_data/archive_ledger.csv docs/data/molecules.json

## Downloads
Dataset archives are hosted outside GitHub (over a terabyte). The download link is not set up yet.

## Demo site: hosted reports + parameter downloads (npm / Vite)

A static website for browsing [drFrankenstein](https://github.com/wells-wood-research/drFrankenstein)
parameterisation runs:

- **View report**: each run's `08_Parameterisation_Report/` is hosted as-is.
- **Download**: each run's `07_final_creation/` files (frcmod, lib, mol2, tleap.in, leap.log), individually or as a zip.

This is currently a demo with 5 compounds.

### Adding compounds

```bash
# copies 08_* and 07_* into public/compounds/<CODE>/ and updates public/compounds/index.json
python scripts/stage_compounds.py /path/to/FrankenParam_finished/.../<CODE>_FrankenParams [...]
```

Missing `07_*`/`08_*` folders are pulled from the sibling `<CODE>_FrankenParams.tar.zst`.

### Development

```bash
npm install
npm run dev      # local dev server
npm run build    # static site in dist/
```

Pushing to `main` deploys to GitHub Pages via `.github/workflows/deploy.yml`.
(Enable it under *Settings → Pages → Source: GitHub Actions*.)
