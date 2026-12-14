#!/usr/bin/env python3
"""QupKake pKa values for every ligand, to go with protonate_pdbs.py.

protonate_pdbs.py predicts protonation/deprotonation *sites* with QupKake but never runs QupKake's
third model, which predicts the pKa of each site. This script does: for every ligand it

  1. builds the molecule exactly as protonate_pdbs.read_cif() does (CCD atom/bond tables, H removed);
  2. checks it against the input QupKake saw in the original run (source_sdf/CODE.sdf): same atoms in the
     same order and the same structure, otherwise the ligand is skipped and reported;
  3. predicts basic and acidic sites (QupKake protonation/deprotonation models);
  4. predicts a pKa for every site (QupKake pKa model, on xTB-featurised conjugate pairs);
  5. writes one JSON per ligand: atom index and name, element, acidic/basic, pKa, and whether
     protonate_pdbs.py's filters used the site when writing the protonated PDBs.

Ligands are split over --workers processes; each has its own QupKake root and working directory,
because xTB writes scratch files in the current directory. Results are cached per ligand (rerun to resume).

  python predict_pka.py --cif-dir CCD_CIFS --source-sdf ORIGINAL_RUN/source_sdf --out OUT [--workers 16]
  python predict_pka.py --out OUT --combine        # -> OUT/qupkake_pka.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def check_against_source(mol, source_sdf: Path):
    """None if `mol` is the molecule QupKake saw in the original run, else the reason it isn't."""
    from rdkit import Chem
    if not source_sdf.exists():
        return "no source_sdf from the original run"
    ref = next(iter(Chem.SDMolSupplier(str(source_sdf), removeHs=False)), None)
    if ref is None:
        return "source_sdf unreadable"
    ref = Chem.RemoveHs(ref, updateExplicitCount=True)
    if [a.GetSymbol() for a in mol.GetAtoms()] != [a.GetSymbol() for a in ref.GetAtoms()]:
        return "atom order/elements differ from the original run"
    if Chem.MolToSmiles(mol, isomericSmiles=False) != Chem.MolToSmiles(ref, isomericSmiles=False):  # read_cif sets no stereo; the 3D SDF does
        return f"structure differs from the original run ({Chem.MolToSmiles(mol)} vs {Chem.MolToSmiles(ref)})"
    return None


def predict_one(code, cif, source_sdf, root: Path, models):
    import pandas as pd
    import torch
    from rdkit import Chem
    from rdkit.Chem import PandasTools
    from qupkake.mol_dataset import MolDataset
    from qupkake.predict import load_mol_pair_dataset, make_sites_prediction_files, predict_pka, predict_sites
    import protonate_pdbs as pp

    prot_model, deprot_model, pka_model = models
    mol = pp.read_cif(cif)
    problem = check_against_source(mol, source_sdf)
    if problem:
        return {"id": code, "status": "skipped", "reason": problem}

    raw = root / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    sdf = f"{code}.sdf"
    PandasTools.WriteSDF(pd.DataFrame([{"name": code, "ROMol": mol}]), str(raw / sdf),
                         molColName="ROMol", idName="name")
    dataset = MolDataset(root=str(root), filename=sdf, tautomerize=False, name_col="name", mol_col="ROMol", mp=False)
    if code not in [str(n) for n in dataset.data["name"]]:
        return {"id": code, "status": "failed", "reason": "QupKake dropped the molecule during xTB/featurisation"}
    # the dataset's molecule must still be ours (QupKake re-reads the SDF): same element sequence
    dmol = Chem.RemoveHs(dataset[0].mol, updateExplicitCount=True)
    if [a.GetSymbol() for a in dmol.GetAtoms()] != [a.GetSymbol() for a in mol.GetAtoms()]:
        return {"id": code, "status": "failed", "reason": "QupKake reordered atoms; indices would not map"}

    basic = [int(i) for i in predict_sites(dataset, prot_model)[0]]
    acidic = [int(i) for i in predict_sites(dataset, deprot_model)[0]]
    names = [(a.GetPDBResidueInfo().GetName().strip() if a.GetPDBResidueInfo() else "") for a in mol.GetAtoms()]
    used_acidic = set(pp.filter_acidic_sites(mol, acidic))
    used_basic = {i for i in pp.filter_basic_sites(mol, basic) if i not in used_acidic}
    sites = [{"index": i, "type": "basic"} for i in basic] + [{"index": i, "type": "acidic"} for i in acidic]

    if sites:
        # QupKake's own sites file: the dataset's H-added 3D molecule (heavy atoms keep their indices)
        pairs = f"{code}_sites.sdf"
        make_sites_prediction_files(str(root), dataset, [basic], [acidic], pairs)
        pair_ds = load_mol_pair_dataset(root=str(root), filename=pairs, name_col="name", mol_col="ROMol",
                                        idx_col="idx", type_col="pka_type", mp=False)
        kept = [(int(r["idx"]), r["pka_type"]) for _, r in pair_ds.data.iterrows()]  # rows QupKake could pair
        values = predict_pka(pair_ds, pka_model).reshape(-1).tolist() if kept else []
        pka = dict(zip(kept, values))
    else:
        pka = {}

    out = []
    for s in sites:
        i, t = s["index"], s["type"]
        out.append({
            "index": i, "atom": names[i], "element": mol.GetAtomWithIdx(i).GetSymbol(), "type": t,
            "pka": round(pka[(i, t)], 2) if (i, t) in pka else None,
            "usedForProtonation": i in (used_basic if t == "basic" else used_acidic),
        })
    return {"id": code, "status": "ok", "smiles": Chem.MolToSmiles(mol), "sites": out}


def worker(codes, args, wid):
    import torch
    torch.set_num_threads(1)
    # with mp=False QupKake runs every xTB job with -P <all cores>; one thread per worker instead
    import qupkake.mol_dataset as md
    md.multiprocessing.cpu_count = lambda: 1
    from qupkake.predict import load_models
    models = load_models()
    root = args.out / "work" / f"w{wid}"
    root.mkdir(parents=True, exist_ok=True)
    os.chdir(root)  # xTB scratch files land here, not shared with other workers
    for code in codes:
        dest = args.out / "pka" / f"{code}.json"
        if dest.exists():
            continue
        t0 = time.time()
        try:
            rec = predict_one(code, args.cif_dir / f"{code}.cif", args.source_sdf / f"{code}.sdf", root, models)
        except Exception as e:  # noqa: BLE001
            rec = {"id": code, "status": "failed", "reason": f"{type(e).__name__}: {e}",
                   "traceback": traceback.format_exc()[-2000:]}
        rec["seconds"] = round(time.time() - t0, 1)
        dest.write_text(json.dumps(rec))
        print(f"[w{wid}] {code} {rec['status']} {rec.get('reason', '')[:80]} ({rec['seconds']}s)", flush=True)


def combine(out: Path):
    recs = [json.loads(p.read_text()) for p in sorted((out / "pka").glob("*.json"))]
    rows = [{"ligand": r["id"], **s} for r in recs if r["status"] == "ok" for s in r["sites"]]
    with (out / "qupkake_pka.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ligand", "index", "atom", "element", "type", "pka", "usedForProtonation"])
        w.writeheader()
        w.writerows(rows)
    status = {}
    for r in recs:
        status[r["status"]] = status.get(r["status"], 0) + 1
    print(f"{len(recs)} ligands {status}; {len(rows)} sites, "
          f"{sum(r['pka'] is not None for r in rows)} with a pKa -> {out / 'qupkake_pka.csv'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cif-dir", type=Path)
    ap.add_argument("--source-sdf", type=Path, help="source_sdf/ folder from the original protonate_pdbs.py run")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--codes", nargs="*", help="only these ligands (default: every source_sdf entry)")
    ap.add_argument("--combine", action="store_true", help="only write qupkake_pka.csv from the cached results")
    ap.add_argument("--_worker", type=int, help=argparse.SUPPRESS)
    ap.add_argument("--_of", type=int, help=argparse.SUPPRESS)
    args = ap.parse_args()
    args.out = args.out.resolve()
    if args.combine:
        return combine(args.out)
    args.cif_dir, args.source_sdf = args.cif_dir.resolve(), args.source_sdf.resolve()
    (args.out / "pka").mkdir(parents=True, exist_ok=True)
    codes = args.codes or sorted(p.stem for p in args.source_sdf.glob("*.sdf"))

    if args._worker is not None:  # child process: every _of-th ligand
        return worker(codes[args._worker::args._of], args, args._worker)

    todo = [c for c in codes if not (args.out / "pka" / f"{c}.json").exists()]
    print(f"{len(codes)} ligands, {len(todo)} to do, {args.workers} workers", flush=True)
    env = dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_STACKSIZE="1G")
    base = [sys.executable, str(Path(__file__).resolve()), "--cif-dir", str(args.cif_dir),
            "--source-sdf", str(args.source_sdf), "--out", str(args.out)] + (["--codes", *args.codes] if args.codes else [])
    procs = [subprocess.Popen(base + ["--_worker", str(i), "--_of", str(args.workers)], env=env)
             for i in range(args.workers)]
    for p in procs:
        p.wait()
    combine(args.out)


if __name__ == "__main__":
    main()
