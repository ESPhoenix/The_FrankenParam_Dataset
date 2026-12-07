# The_FrankenParam_Dataset
Website hosting the FrankenParam Dataset: force-field parameters for non-standard amino acids, generated with drFrankenstein.

The site is static and lives in `docs/` (serve it with GitHub Pages: Settings → Pages → Branch `main`, folder `/docs`).

## Updating the catalogue
`docs/data/molecules.json` is built from the campaign manifest and archive ledger:

    python3 tools/build_catalogue.py build_data/manifest.tsv build_data/archive_ledger.csv docs/data/molecules.json

## Downloads
Dataset archives are hosted outside GitHub (over a terabyte). The download link is not set up yet.
