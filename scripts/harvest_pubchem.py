"""PubChem data for every ncAA, matched on the CCD's full InChIKey (exact structure incl. stereo).

Per code, cached in build_data/cache/pubchem/CODE.json:
  cid, title             PubChem compound for the free amino acid
  cas                    CAS registry numbers listed by PubChem (check digit validated)
  pka                    experimental dissociation constants, as written, with their source
  synthesis              synthesis references, as written
  vendors                chemical vendors (name + product URL) listing this exact compound
  protected.Fmoc/.Boc    the Nα-Fmoc/Boc building block, if PubChem has that exact structure, + vendors

Nothing is calculated: values are PubChem's; protected structures are only search keys
(scripts/protecting_groups.py). Usage: python scripts/harvest_pubchem.py [--force] [CODE ...]
"""
import argparse
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import ccd  # noqa: E402
import protecting_groups  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "build_data" / "cache"
OUT = CACHE / "pubchem"
API = "https://pubchem.ncbi.nlm.nih.gov/rest"
UA = {"User-Agent": "FrankenParam-Dataset-site/0.1 (academic, non-commercial)"}
RATE = 4.0  # requests per second, below PubChem's limit of 5

_lock = threading.Lock()
_last = [0.0]
_session = threading.local()


def get(url):
    """GET with a global rate limit and retries on PubChem's 503 'server busy'."""
    s = getattr(_session, "s", None)
    if s is None:
        s = _session.s = requests.Session()
        s.headers.update(UA)
    for attempt in range(6):
        with _lock:
            wait = _last[0] + 1 / RATE - time.time()
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
        try:
            r = s.get(url, timeout=60)
        except requests.RequestException:
            time.sleep(2 ** attempt)
            continue
        if r.status_code in (503, 429, 500, 502, 504):
            time.sleep(2 ** attempt)
            continue
        return r
    raise RuntimeError(f"PubChem kept failing: {url}")


def cid_for(inchikey):
    r = get(f"{API}/pug/compound/inchikey/{inchikey}/cids/JSON")
    if r.status_code == 404:
        return None
    r.raise_for_status()
    cids = r.json().get("IdentifierList", {}).get("CID", [])
    return cids[0] if cids and cids[0] else None


def sections(record):
    out = {}

    def walk(x):
        for s in x.get("Section", []):
            out.setdefault(s.get("TOCHeading"), []).append(s)
            walk(s)

    walk(record)
    return out


def values(section):
    """(text, source) for each Information item in a PubChem section."""
    out = []
    for info in section.get("Information", []):
        v = info.get("Value", {})
        texts = [m.get("String", "") for m in v.get("StringWithMarkup", [])]
        if not texts and "Number" in v:
            texts = [" ".join(str(n) for n in v["Number"]) + (f" {v['Unit']}" if v.get("Unit") else "")]
        ref = (info.get("Reference") or [None])[0] or info.get("Name")
        for t in texts:
            if t.strip():
                out.append({"text": t.strip(), "source": ref})
    return out


def cas_ok(cas):
    m = re.fullmatch(r"(\d{2,7})-(\d{2})-(\d)", cas)
    if not m:
        return False
    digits = (m.group(1) + m.group(2))[::-1]
    return sum((i + 1) * int(d) for i, d in enumerate(digits)) % 10 == int(m.group(3))


def vendors_for(cid):
    r = get(f"{API}/pug_view/categories/compound/{cid}/JSON")
    if r.status_code != 200:
        return []
    seen, out = set(), []
    for cat in r.json().get("SourceCategories", {}).get("Categories", []):
        if "Vendor" not in cat.get("Category", ""):
            continue
        for s in cat.get("Sources", []):
            name = s.get("SourceName")
            if name and name not in seen:
                seen.add(name)
                out.append({"name": name, "url": s.get("SourceRecordURL") or s.get("SID_URL")})
    return out


def title_for(cid):
    r = get(f"{API}/pug/compound/cid/{cid}/property/Title/JSON")
    if r.status_code != 200:
        return None
    return r.json()["PropertyTable"]["Properties"][0].get("Title")


def harvest(code, inchikey, backbone_names):
    rec = {"id": code, "inchikey": inchikey, "cid": None}
    cid = cid_for(inchikey)
    if cid:
        rec["cid"] = cid
        r = get(f"{API}/pug_view/data/compound/{cid}/JSON")
        r.raise_for_status()
        record = r.json()["Record"]
        rec["title"] = record.get("RecordTitle")
        secs = sections(record)
        cas = [v["text"] for s in secs.get("CAS", []) for v in values(s)]
        rec["cas"] = sorted({c for c in cas if cas_ok(c)}, key=cas.count, reverse=True)
        rec["casRejected"] = sorted({c for c in cas if not cas_ok(c)})
        rec["pka"] = [v for s in secs.get("Dissociation Constants", []) for v in values(s)]
        rec["synthesis"] = [v for h in ("Synthesis References", "Methods of Manufacturing")
                            for s in secs.get(h, []) for v in values(s)]
        rec["vendors"] = vendors_for(cid)
    # Nα-protected building blocks
    cif = CACHE / "ccd" / f"{code}.cif"
    rec["protected"] = {}
    if cif.exists():
        m = ccd.build(code, cif.read_text())
        if m.valid and m.stereo_verified:  # stereo must be right for an exact match to mean anything
            for group, key in protecting_groups.protected_keys(m, backbone_names).items():
                pcid = cid_for(key)
                rec["protected"][group] = (
                    {"cid": pcid, "inchikey": key, "title": title_for(pcid), "vendors": vendors_for(pcid)}
                    if pcid else {"cid": None, "inchikey": key})
    return rec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("codes", nargs="*")
    ap.add_argument("--force", action="store_true", help="refetch cached codes")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {m["id"]: m for m in json.loads((ROOT / "build_data" / "metadata.json").read_text())}
    codes = a.codes or sorted(meta)
    todo = [c for c in codes if meta.get(c, {}).get("inchikey") and (a.force or not (OUT / f"{c}.json").exists())]
    print(f"{len(todo)} codes to fetch ({len(codes) - len(todo)} cached or without an InChIKey)")
    done = [0]

    def one(code):
        m = meta[code]
        names = {n for v in m.get("variants", []) for n in v.get("backboneAtoms", [])}
        try:
            rec = harvest(code, m["inchikey"], names)
            (OUT / f"{code}.json").write_text(json.dumps(rec, ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            print(f"  {code}: FAILED {e}", flush=True)
        done[0] += 1
        if done[0] % 50 == 0:
            print(f"  {done[0]}/{len(todo)}", flush=True)

    with ThreadPoolExecutor(a.jobs) as ex:
        list(ex.map(one, todo))
    recs = [json.loads(p.read_text()) for p in OUT.glob("*.json")]
    print(f"done: {len(recs)} cached; CID {sum(bool(r['cid']) for r in recs)}, "
          f"CAS {sum(bool(r.get('cas')) for r in recs)}, pKa {sum(bool(r.get('pka')) for r in recs)}, "
          f"vendors {sum(bool(r.get('vendors')) for r in recs)}, "
          f"Fmoc {sum(bool(r['protected'].get('Fmoc', {}).get('cid')) for r in recs)}, "
          f"Boc {sum(bool(r['protected'].get('Boc', {}).get('cid')) for r in recs)}")


if __name__ == "__main__":
    main()
