#!/usr/bin/env python
"""
Stage finished drFrankenstein runs into the website.

For every run directory (<CODE>_FrankenParams) given on the command line:
  08_Parameterisation_Report/  -> public/compounds/<CODE>/report/   (hosted verbatim)
  07_final_creation/           -> public/compounds/<CODE>/files/    (+ <CODE>_FrankenParams.zip)
and public/compounds/index.json is (re)written listing everything staged.

If 07_* / 08_* / drFrankenstein.yaml are missing from an extracted directory, they are pulled
out of the sibling <CODE>_FrankenParams.tar.zst.

Usage:  python scripts/stage_compounds.py <run_dir> [<run_dir> ...]
"""
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "compounds"
NEEDED = ("07_final_creation", "08_Parameterisation_Report", "drFrankenstein.yaml")


def taxonomy(run: Path):
    parts = run.parts
    for anchor in ("FrankenParam_finished", "FrankenParam_Dataset_Outputs"):
        if anchor in parts:
            rel = parts[parts.index(anchor) + 1:-1]
            keys = ("chemistry", "backbone", "size", "batch")
            return dict(zip(keys, rel))
    return {}


def locate(run: Path, tmp: Path, name: str) -> Path:
    if (run / name).exists():
        return run / name
    tar = run.with_name(run.name + ".tar.zst")
    if not tar.exists():
        raise FileNotFoundError(f"{name} not in {run} and no {tar.name}")
    pattern = f"*/{run.name}/{name}" + ("" if name.endswith(".yaml") else "/*")
    subprocess.run(["tar", "--zstd", "-xf", str(tar), "-C", str(tmp), "--wildcards", pattern], check=True)
    return next(tmp.rglob(f"{run.name}/{name}"))


def stage(run: Path, tmp: Path):
    code = run.name.replace("_FrankenParams", "")
    paths = {n: locate(run, tmp, n) for n in NEEDED}
    dest = OUT / code
    if dest.exists():
        shutil.rmtree(dest)

    shutil.copytree(paths["08_Parameterisation_Report"], dest / "report")
    report = dest / "report" / "drFrankenstein_report.html"
    report.rename(dest / "report" / "index.html")

    shutil.copytree(paths["07_final_creation"], dest / "files")
    zip_name = f"{code}_FrankenParams.zip"
    with zipfile.ZipFile(dest / zip_name, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted((dest / "files").iterdir()):
            zf.write(f, f"{code}/{f.name}")

    cfg = yaml.safe_load(paths["drFrankenstein.yaml"].read_text())
    return {
        "id": code,
        **taxonomy(run),
        "charge": (cfg.get("moleculeInfo") or {}).get("charge"),
        "report": f"compounds/{code}/report/index.html",
        "zip": f"compounds/{code}/{zip_name}",
        "files": [{"name": f.name, "url": f"compounds/{code}/files/{f.name}", "bytes": f.stat().st_size}
                  for f in sorted((dest / "files").iterdir())],
    }


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    index_path = OUT / "index.json"
    index = {c["id"]: c for c in json.loads(index_path.read_text())} if index_path.exists() else {}
    for arg in sys.argv[1:]:
        run = Path(arg.removesuffix(".tar.zst")).resolve()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                rec = stage(run, Path(tmp))
                index[rec["id"]] = rec
                print(f"ok   {rec['id']}  ({len(rec['files'])} files)")
            except Exception as e:  # noqa: BLE001
                print(f"FAIL {run.name}: {e}", file=sys.stderr)
    index_path.write_text(json.dumps(sorted(index.values(), key=lambda c: c["id"]), indent=1))
    print(f"{len(index)} compounds in {index_path}")


if __name__ == "__main__":
    main()
