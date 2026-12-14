#!/usr/bin/env python
"""
Download (and cache) everything the site's metadata is built from. Nothing is calculated here.

Sources:
  MONDE*T  static CSV catalogue (CC BY 4.0)    https://mondet.tuebingen.mpg.de/static/data/...
  wwPDB    CCD definition per code (mmCIF)     https://files.rcsb.org/ligands/view/<CODE>.cif
  RCSB     chem-comp record per code (JSON)     https://data.rcsb.org/rest/v1/core/chemcomp/<CODE>
  RCSB     primary citation per PDB entry       https://data.rcsb.org/graphql (batched)
  OpenAlex citation count + abstract per paper  https://api.openalex.org/works (batched by PMID/DOI)

Everything lands in build_data/cache/; re-runs only fetch what's missing.

Usage:
  python scripts/harvest.py --codes-from ~/FrankenParam_web/index.json   # codes in a collected index
  python scripts/harvest.py --all                                        # every input CCD code
"""
import argparse
import ast
import csv
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "build_data" / "cache"
INPUTS = ROOT / ".FrankenParam_Dataset_Inputs"
MONDET = "https://mondet.tuebingen.mpg.de/static/data/"
MONDET_FILES = {
    "main": "mondet-2026-Nov-Waldherr-Freimann.csv",
    "classes": "mondet-2026-Nov-Waldherr-Freimann-noncanonical-classes.csv",
    "synthetases": "synthetases/mondet-2026-Nov-Waldherr-Freimann-synthetases.csv",
}
MAX_PDB_PER_CODE = 400   # most-cited papers are found well within this many entries
csv.field_size_limit(sys.maxsize)

session = requests.Session()
session.headers["User-Agent"] = "FrankenParam-Dataset-site/0.1 (academic, non-commercial)"


def get(url, retries=4, **kw):
    for attempt in range(retries):
        try:
            r = session.get(url, timeout=60, **kw)
            if r.status_code == 404:
                return None
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.HTTPError(r.status_code)
            r.raise_for_status()
            return r
        except (requests.RequestException, requests.HTTPError):
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)


def post(url, payload, retries=4):
    for attempt in range(retries):
        try:
            r = session.post(url, json=payload, timeout=120)
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)


def cached(path: Path, fetch):
    if path.exists():
        return path.read_text()
    text = fetch()
    if text is None:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return text


# --------------------------------------------------------------------------- steps
def fetch_mondet():
    out = {}
    for key, f in MONDET_FILES.items():
        text = cached(CACHE / "mondet" / Path(f).name, lambda f=f: get(MONDET + f).text)
        delim = "\t" if key == "main" else ";"
        out[key] = list(csv.DictReader(text.splitlines(), delimiter=delim))
    return out


def fetch_ccd(code):
    cached(CACHE / "ccd" / f"{code}.cif",
           lambda: (r.text if (r := get(f"https://files.rcsb.org/ligands/view/{code}.cif")) else None))
    cached(CACHE / "rcsb_chemcomp" / f"{code}.json",
           lambda: (r.text if (r := get(f"https://data.rcsb.org/rest/v1/core/chemcomp/{code}")) else None))


def pdb_ids_for(code, mondet_main):
    row = mondet_main.get(code)
    if not row:
        return []
    try:
        ents = ast.literal_eval(row["entity_IDs"])
    except (ValueError, SyntaxError):
        return []
    seen = []
    for e in ents:
        pid = e.split("_")[0].upper()
        if pid not in seen:
            seen.append(pid)
    return seen[:MAX_PDB_PER_CODE]


def fetch_entries(pdb_ids):
    todo = [p for p in pdb_ids if not (CACHE / "rcsb_entry" / f"{p}.json").exists()]
    q = "query($ids:[String!]!){entries(entry_ids:$ids){rcsb_id rcsb_accession_info{initial_release_date} " \
        "struct{title} rcsb_primary_citation{title year journal_abbrev pdbx_database_id_PubMed " \
        "pdbx_database_id_DOI rcsb_authors}}}"
    for k in range(0, len(todo), 100):
        batch = todo[k:k + 100]
        data = post("https://data.rcsb.org/graphql", {"query": q, "variables": {"ids": batch}})
        for e in (data.get("data") or {}).get("entries") or []:
            if e:
                p = CACHE / "rcsb_entry" / f"{e['rcsb_id']}.json"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(e))
        print(f"  entries {min(k + 100, len(todo))}/{len(todo)}", flush=True)


OPENALEX_SELECT = "id,doi,ids,title,publication_year,cited_by_count,abstract_inverted_index,primary_location"


def fetch_openalex(pmids, dois):
    """Batch-fetch works by PMID and DOI (50 per request, OpenAlex's OR-filter limit)."""
    def store(work, key):
        p = CACHE / "openalex" / f"{key}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(work))

    for kind, ids in (("pmid", pmids), ("doi", dois)):
        safe = (lambda i: i.replace("/", "_")) if kind == "doi" else str
        todo = sorted({i for i in ids if not (CACHE / "openalex" / f"{kind}_{safe(i)}.json").exists()})
        for k in range(0, len(todo), 50):
            batch = todo[k:k + 50]
            r = get("https://api.openalex.org/works", params={
                "filter": f"{kind}:" + "|".join(batch), "per-page": 50, "select": OPENALEX_SELECT})
            found = set()
            for w in (r.json().get("results") or []) if r else []:
                ext = w.get("ids") or {}
                key = (ext.get("pmid") or "").rsplit("/", 1)[-1] if kind == "pmid" else \
                      (w.get("doi") or "").lower().replace("https://doi.org/", "")
                for b in batch:
                    if b.lower() == key.lower():
                        store(w, f"{kind}_{safe(b)}")
                        found.add(b)
            for b in set(batch) - found:  # remember misses so we don't re-ask
                store(None, f"{kind}_{safe(b)}")
            print(f"  openalex {kind} {min(k + 50, len(todo))}/{len(todo)}", flush=True)
            time.sleep(0.15)


# --------------------------------------------------------------------------- main
def input_codes():
    return sorted({p.stem for p in INPUTS.rglob("*.pdb")})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # --all: every code in the input folder; --codes-from: codes with collected runs. Both may be given.
    g = ap
    g.add_argument("--codes-from", type=Path, help="index.json written by collect.py")
    g.add_argument("--all", action="store_true")
    a = ap.parse_args()

    if not (a.all or a.codes_from):
        ap.error("give --all and/or --codes-from")
    codes = sorted((set(input_codes()) if a.all else set())
                   | ({d["id"] for d in json.loads(a.codes_from.read_text())} if a.codes_from else set()))
    print(f"{len(codes)} codes")

    print("MONDE*T catalogue")
    mondet = fetch_mondet()
    main_rows = {r["ID"]: r for r in mondet["main"]}

    print("CCD + RCSB chem-comp records")
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(fetch_ccd, codes))

    print("RCSB primary citations")
    pdb_ids = sorted({p for c in codes for p in pdb_ids_for(c, main_rows)})
    fetch_entries(pdb_ids)

    print("OpenAlex")
    pmids, dois = set(), set()
    for p in pdb_ids:
        f = CACHE / "rcsb_entry" / f"{p}.json"
        if not f.exists():
            continue
        cit = json.loads(f.read_text()).get("rcsb_primary_citation") or {}
        if cit.get("pdbx_database_id_PubMed"):
            pmids.add(str(cit["pdbx_database_id_PubMed"]))
        elif cit.get("pdbx_database_id_DOI"):
            dois.add(cit["pdbx_database_id_DOI"].lower())
    for r in mondet["synthetases"]:
        if r.get("MONDE⋅T ID") in codes and r.get("DOI", "").startswith("https://doi.org/"):
            dois.add(r["DOI"].replace("https://doi.org/", "").lower())
    fetch_openalex(sorted(pmids), sorted(dois))
    print("done")


if __name__ == "__main__":
    main()
