#!/usr/bin/env python
"""
Join metadata (build_metadata.py), collected runs (collect.py) and diagrams (draw_structures.py)
into the files the front end loads:

  public/data/index.json          one compact entry per ncAA: card + filter fields
  public/data/details/<CODE>.json the rest (publications, descriptions, organisms, run settings)

Report/parameter URLs are relative to the data host (R2), configured in the front end.

Usage: python scripts/build_site_index.py --collected ~/FrankenParam_web
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public" / "data"
BACKBONE_LABEL = {"alpha_amino_acids": "α-amino acid", "non_alpha_amino_acids": "non-α"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--collected", type=Path, required=True, help="output folder of collect.py")
    ap.add_argument("--metadata", type=Path, default=ROOT / "build_data" / "metadata.json")
    a = ap.parse_args()

    meta = json.loads(a.metadata.read_text())
    runs = {}
    for r in json.loads((a.collected / "index.json").read_text()):
        runs.setdefault(r["id"], []).append(r)

    (PUBLIC / "details").mkdir(parents=True, exist_ok=True)
    index = []
    for m in meta:
        code = m["id"]
        code_runs = runs.get(code, [])
        # Tabs come from the finished runs: the run's own drFrankenstein.yaml says which charge the
        # downloadable parameters were made with. (The input folder doesn't always agree with what
        # was run: e.g. QO2's input config says -2 but its run used 0.) Input configs only add
        # "pending" tabs for backbone types that have no finished run yet.
        tabs = {}
        for r in code_runs:
            tabs.setdefault((r["backbone"], r["charge"]), r)
        pending = {}
        for v in m["variants"]:
            if not any(k[0] == v["backbone"] for k in tabs):
                pending.setdefault((v["backbone"], v["charge"]), v)
        variants = []
        for (backbone, charge), r in sorted(list(tabs.items()) + list(pending.items()),
                                            key=lambda kv: (kv[0][0] != "alpha_amino_acids", kv[0][1] or 0)):
            run = r if "path" in r else None
            variants.append({
                "backbone": backbone,
                "label": f"Charge {charge:+d}" if isinstance(charge, int) and charge else "Charge 0",
                "backboneLabel": BACKBONE_LABEL.get(backbone, backbone),
                "charge": charge,
                "size": r["size"],
                # status: complete (frcmod+lib+mol2), incomplete (run finished, files missing) or pending
                "status": (run["status"] if run else "pending"),
                "missing": run["missing"] if run else [],
                "path": run["path"] if run else None,
                "files": [f["name"] for f in run["files"]] if run else [],
                "zip": f"{run['path']}/{code}_FrankenParams.zip" if run else None,
                "residueName": run.get("residueName") if run else None,
            })
        has_svg = (PUBLIC / "structures" / f"{code}.svg").exists()
        index.append({
            "id": code,
            "name": m["name"],
            "synonyms": m["synonyms"][:12],
            "heavyAtoms": m["heavyAtomCount"],
            "formula": m["formula"],
            "charges": sorted({v["charge"] for v in variants if v["charge"] is not None}),
            "groups": m["functionalGroups"] or [],
            "purpose": m["purpose"],
            "origin": m["origin"],
            "photo": "data" if m["photophysics"] else ("candidate" if m["photophysicsCandidate"] else "none"),
            "chemistry": m["chemistry"],
            "nStructures": m["nStructures"],
            "structure": has_svg,
            "variants": variants,
        })
        detail = {k: m[k] for k in ("id", "name", "nameSource", "ccdName", "synonyms", "formula", "formulaWeight",
                                    "ccdFormalCharge", "ccdType", "parent", "atomCount", "heavyAtomCount", "smiles",
                                    "inchikey", "modifications", "functionalGroups", "purpose", "origin",
                                    "originReason", "mondetClass", "nStructures", "descriptions", "organisms",
                                    "aaRS", "publications", "nPapers", "photophysics", "photophysicsCandidate",
                                    "sources", "ccdValid", "stereoVerified")}
        # Run statistics go in the detail file so the page never has to fetch from the data bucket.
        RUN_KEYS = ("chargeProtocol", "multiplicity", "nAtoms", "nConformers", "nRotatableBonds",
                    "nTorsionsFitted", "nTorsionsConverged", "wallHours", "forceField")
        by_path = {r["path"]: r for r in code_runs}
        detail["variants"] = [
            {**v, "run": ({k: by_path[v["path"]].get(k) for k in RUN_KEYS}
                          | {"fileBytes": {f["name"]: f["bytes"] for f in by_path[v["path"]]["files"]}})
             if v["path"] in by_path else None}
            for v in variants
        ]
        (PUBLIC / "details" / f"{code}.json").write_text(json.dumps(detail, ensure_ascii=False))
    index.sort(key=lambda r: r["id"])
    (PUBLIC / "index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    finished = sum(any(v["status"] != "pending" for v in r["variants"]) for r in index)
    unmatched = [r["id"] + "/" + r["backbone"] for rs in runs.values() for r in rs
                 if not any(v["path"] == r["path"] for e in index if e["id"] == r["id"] for v in e["variants"])]
    if unmatched:
        print("collected runs not shown on any card:", " ".join(unmatched))
    print(f"{len(index)} ncAAs ({finished} with a finished run) -> {PUBLIC / 'index.json'} "
          f"({(PUBLIC / 'index.json').stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
