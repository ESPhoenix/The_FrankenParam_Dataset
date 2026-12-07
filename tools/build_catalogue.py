#!/usr/bin/env python3
"""Build docs/data/molecules.json from the Eddie manifest + archive ledger.
Usage: python3 tools/build_catalogue.py build_data/manifest.tsv build_data/archive_ledger.csv docs/data/molecules.json
"""
import csv, json, sys, datetime

manifest, ledger, out = sys.argv[1:4]

done = {}
with open(ledger) as f:
    for r in csv.DictReader(f):
        if r["note"] == "ok":
            done[r["run_path"]] = r  # last ok row wins

rows = []
with open(manifest) as f:
    for line in f:
        idx, rel, mol, size, _ = line.rstrip("\n").split("\t")
        parts = rel.split("/")
        run_path = f"{rel}/{mol}_FrankenParams"
        r = done.get(run_path)
        rows.append({
            "id": mol,
            "origin": parts[0],                  # organic / non_organic
            "family": parts[1],                  # alpha_amino_acids / non_alpha_amino_acids
            "size": size,                        # small / medium / large / monstrous
            "batch": parts[3].replace("batch_", ""),
            "status": "complete" if r else "in_progress",
            "archive_mb": round(int(r["arc_bytes"]) / 1e6, 1) if r else None,
            "files": int(r["n_files"]) if r else None,
            "completed": r["ts"][:10] if r else None,
        })

rows.sort(key=lambda x: x["id"])
meta = {
    "generated": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"),
    "total": len(rows),
    "complete": sum(x["status"] == "complete" for x in rows),
}
json.dump({"meta": meta, "molecules": rows}, open(out, "w"), separators=(",", ":"))
print(meta)
