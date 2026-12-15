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
import re
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public" / "data"
BACKBONE_LABEL = {"alpha_amino_acids": "α-amino acid", "non_alpha_amino_acids": "non-α"}
ALPHA = {"α-L", "α-D", "α, glycine-like"}


def ccd_alpha(ccd_type):
    t = (ccd_type or "").lower()
    if t.startswith("l-peptide") and "beta" not in t and "gamma" not in t:
        return "α-L"
    if t.startswith("d-peptide") and "beta" not in t and "gamma" not in t:
        return "α-D"
    return "α, glycine-like" if t == "peptide linking" else None


def skeleton_for(m, backbones):
    """Chemical skeleton class. MONDE*T's class first, CCD type second. MONDE*T's beta/gamma is only
    trusted when the ncAA also has a non-alpha drFrankenstein run: it labels e.g. gamma-carboxy-Glu
    (an alpha-amino acid) and iso-linked Asp/Glu by name or PDB linkage, which the alpha runs contradict."""
    s = m.get("skeleton")
    if s in ("β", "γ"):
        return s if "non_alpha_amino_acids" in backbones else (ccd_alpha(m.get("ccdType")) or "α, unspecified")
    if s:
        return s
    return ccd_alpha(m.get("ccdType")) or "Other / unspecified"


def fit_fields(f):
    if not f or f.get("status") != "ok":
        return {"fit": None, "fitGrade": None, "fitTol": None}
    return {"fit": f["score"], "fitGrade": f["grade"], "fitTol": f["tol"]}


def buy_cid(pc):
    """CID whose PubChem vendor list (each entry links to the vendor's product page) for the free amino acid,
    else for its Fmoc, else its Boc building block; None if no vendor sells any of them."""
    pc = pc or {}
    if pc.get("nVendors") and pc.get("cid"):
        return pc["cid"]
    for g in ("Fmoc", "Boc"):
        p = (pc.get("protected") or {}).get(g) or {}
        if p.get("nVendors") and p.get("cid"):
            return p["cid"]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--collected", type=Path, required=True, help="output folder of collect.py")
    ap.add_argument("--metadata", type=Path, default=ROOT / "build_data" / "metadata.json")
    ap.add_argument("--qupkake", type=Path, default=ROOT / "build_data" / "qupkake_pka" / "pka",
                    help="per-ligand JSON from scripts/qupkake/predict_pka.py")
    ap.add_argument("--fit-scores", type=Path, default=ROOT / "build_data" / "fit_scores.json",
                    help="from scripts/fit_scores.py")
    a = ap.parse_args()
    fits = json.loads(a.fit_scores.read_text()) if a.fit_scores.exists() else {}

    def predicted_pka(code):
        """QupKake site pKa values (ML predictions on the CCD form); None if not run or no values."""
        f = a.qupkake / f"{code}.json"
        if not f.exists():
            return None
        r = json.loads(f.read_text())
        sites = [s for s in r.get("sites", []) if s.get("pka") is not None]
        if r.get("status") != "ok" or not sites:
            return None
        return sorted(sites, key=lambda s: s["pka"])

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
                # mean of the torsions' (final torsion score + final total score) / 2, graded like the
                # report: good < tol <= fair < 2 tol <= poor; None = no run, or no torsions were fitted
                **fit_fields(fits.get(run["path"]) if run else None),
            })
        svg_file = PUBLIC / "structures" / f"{code}.svg"
        has_svg = svg_file.exists()
        # drawing size, so cards can reserve the space before the image arrives
        size = None
        if has_svg:
            wh = re.search(r"width='([\d.]+)px' height='([\d.]+)px'", svg_file.read_text()[:400])
            size = [round(float(wh.group(1))), round(float(wh.group(2)))] if wh else None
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
            "skeleton": skeleton_for(m, {v["backbone"] for v in variants}),
            "mass": m["formulaWeight"],
            "elements": [e for e in m["elements"] if e not in ("C", "H", "N", "O")],
            "parent": m["parent"],
            "canonical": m["canonical"],
            "keywords": [k["keyword"] for k in m["keywords"]],
            "cas": (m["pubchem"] or {}).get("cas", [])[:3],
            "buy": sorted(([ "Free amino acid"] if (m["pubchem"] or {}).get("nVendors") else [])
                          + [f"{g}-protected" for g, v in ((m["pubchem"] or {}).get("protected") or {}).items()
                             if v.get("nVendors")]),
            "buyCid": buy_cid(m["pubchem"]),
            "pka": bool(m["pkaMeasured"]),
            "pkaPred": predicted_pka(code) is not None,
            "synthesis": bool((m["pubchem"] or {}).get("synthesis")),
            "structure": has_svg,
            "structureSize": size,
            "variants": variants,
        })
        detail = {k: m[k] for k in ("id", "name", "nameSource", "ccdName", "synonyms", "formula", "formulaWeight",
                                    "ccdFormalCharge", "ccdType", "parent", "atomCount", "heavyAtomCount", "smiles",
                                    "inchikey", "modifications", "functionalGroups", "purpose", "origin",
                                    "originReason", "mondetClass", "nStructures", "descriptions", "organisms",
                                    "aaRS", "publications", "nPapers", "photophysics", "photophysicsCandidate",
                                    "sources", "ccdValid", "stereoVerified", "skeleton", "skeletonSource",
                                    "canonical", "elements", "keywords", "pubchem", "pkaMeasured")}
        detail["pkaPredicted"] = predicted_pka(code)
        # Run statistics go in the detail file so the page never has to fetch from the data bucket.
        RUN_KEYS = ("chargeProtocol", "multiplicity", "nAtoms", "nConformers", "nRotatableBonds",
                    "nTorsionsFitted", "nTorsionsConverged", "wallHours", "forceField")
        by_path = {r["path"]: r for r in code_runs}
        detail["variants"] = [
            {**v, "run": ({k: by_path[v["path"]].get(k) for k in RUN_KEYS}
                          | {"fileBytes": {f["name"]: f["bytes"] for f in by_path[v["path"]]["files"]}})
             if v["path"] in by_path else None,
             "fitDetail": ({k: fits[v["path"]].get(k) for k in ("nTorsions", "nGood", "nFair", "nPoor")}
                           if v["path"] in fits and fits[v["path"]]["status"] == "ok" else None)}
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
