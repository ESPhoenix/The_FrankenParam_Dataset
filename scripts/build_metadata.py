#!/usr/bin/env python
"""
Combine the harvested sources (scripts/harvest.py) into one metadata record per CCD code.

Nothing is calculated: names, counts, charges, organisms, descriptions and citations are copied
from wwPDB/RCSB, MONDE*T (+ iNClusive) and OpenAlex. Derived fields (functional groups, purpose
tags, natural/synthetic, publication ranking) come from explicit, documented rules applied to
those sources, and every record keeps the raw source text next to the derived value.

Outputs
  build_data/metadata.json     one record per code
  build_data/review.tsv        codes needing a person to look (failed CCD checks, missing sources)

Usage:
  python scripts/build_metadata.py --codes-from ~/FrankenParam_web/index.json
  python scripts/build_metadata.py --all
"""
import argparse
import ast
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ccd  # noqa: E402
import functional_groups  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "build_data" / "cache"
INPUTS = ROOT / ".FrankenParam_Dataset_Inputs"
OVERRIDES = ROOT / "data_curation"
csv.field_size_limit(sys.maxsize)


# --------------------------------------------------------------------------- loading
def load_json(path):
    return json.loads(path.read_text()) if path.exists() else None


def load_mondet():
    main = {r["ID"]: r for r in csv.DictReader(
        (CACHE / "mondet" / "mondet-2026-Nov-Waldherr-Freimann.csv").open(), delimiter="\t")}
    classes = {r["ID"]: r for r in csv.DictReader(
        (CACHE / "mondet" / "mondet-2026-Nov-Waldherr-Freimann-noncanonical-classes.csv").open(), delimiter=";")}
    synth = defaultdict(list)
    for r in csv.DictReader(
            (CACHE / "mondet" / "mondet-2026-Nov-Waldherr-Freimann-synthetases.csv").open(), delimiter=";"):
        if r.get("MONDE⋅T ID") not in (None, "", "None"):
            synth[r["MONDE⋅T ID"]].append(r)
    return main, classes, synth


def literal_list(s):
    try:
        v = ast.literal_eval(s) if s else []
        return v if isinstance(v, list) else [v]
    except (ValueError, SyntaxError):
        return []


def input_variants():
    """All drFrankenstein input runs per code, from the CONFIG.yaml files."""
    out = defaultdict(list)
    for cfg in INPUTS.rglob("*_CONFIG.yaml"):
        chem, backbone, size, batch = cfg.relative_to(INPUTS).parts[:4]
        code = cfg.name.replace("_CONFIG.yaml", "")
        mol = (yaml.safe_load(cfg.read_text()) or {}).get("moleculeInfo") or {}
        aliases = {n for names in (mol.get("backboneAliases") or {}).values() for n in (names or [])}
        out[code].append({"chemistry": chem, "backbone": backbone, "size": size, "batch": batch,
                          "charge": mol.get("charge"), "backboneAtoms": sorted(aliases)})
    return out


# --------------------------------------------------------------------------- names
PLACEHOLDERS = {"not available", "n/a", "na", "none", "-", "?", "unknown"}
AA3 = {"ALA", "ARG", "ASN", "ASP", "CYS", "GLN", "GLU", "GLY", "HIS", "ILE", "LEU", "LYS", "MET", "PHE",
       "PRO", "SER", "THR", "TRP", "TYR", "VAL", "SEC", "PYL"}
OPENEYE_STYLE = re.compile(r"azanyl|oxidanyl|sulfanyl\b|bromanyl|chloranyl|fluoranyl|iodanyl|~\{")


def tidy_case(name):
    """Turn ALL-CAPS CCD names into normal chemical case: 'S-[3-OXOPROPYL]-L-CYSTEINE' -> 'S-[3-oxopropyl]-L-cysteine'."""
    if name != name.upper():
        return name
    s = name.lower()
    s = re.sub(r"\(([\dRSEZrsez,]+)\)", lambda m: "(" + m.group(1).upper() + ")", s)      # (2S,3R), (E)
    s = re.sub(r"(^|[\s\-\[\(])([nos]),([nos])(?=-)", lambda m: m.group(1) + m.group(2).upper() + "," + m.group(3).upper(), s)  # N,N-
    s = re.sub(r"(^|[\s\-\[\(,])([dlnosc])(?=-)", lambda m: m.group(1) + m.group(2).upper(), s)  # L-, D-, N-, O-, S-
    # residue codes: 'cys-tyr-gly' -> 'Cys-Tyr-Gly'; codes containing digits ('f3y') stay upper case
    s = re.sub(r"(?<![a-z0-9])([a-z]{3})(?![a-z0-9])", lambda m: m.group(1).capitalize() if m.group(1).upper() in AA3 else m.group(1), s)
    s = re.sub(r"(?<![a-z0-9])([a-z0-9]{3})(?![a-z0-9])", lambda m: m.group(1).upper() if re.search(r"\d", m.group(1)) and re.search(r"[a-z]", m.group(1)) else m.group(1), s)
    return s


def human_name(code, chem, synth_rows, overrides):
    if code in overrides:
        return overrides[code], "manual override"
    for r in synth_rows:
        short = (r.get("ncAA short name(s)") or "").split(";")[0].strip()
        if short and len(short) < 60 and short.lower() not in PLACEHOLDERS:
            return short[0].upper() + short[1:], "iNClusive short name"
    cands = []
    preferred = (chem or {}).get("chem_comp", {}).get("name")
    for s in (chem or {}).get("rcsb_chem_comp_synonyms") or []:
        src, typ, n = s.get("provenance_source", ""), s.get("type", ""), s.get("name", "")
        if not n or OPENEYE_STYLE.search(n) or "OpenEye" in src:
            continue
        cands.append((n, f"{src} {typ}".strip()))
    if preferred and not OPENEYE_STYLE.search(preferred):
        cands.append((preferred, "PDB preferred name"))
    if not cands:
        return (preferred or code), "PDB preferred name"
    # prefer mixed-case over ALL-CAPS versions of the same name, then shortest
    lower_seen = {n.lower() for n, _ in cands if n != n.upper()}
    cands = [(n, s) for n, s in cands if n != n.upper() or n.lower() not in lower_seen]
    n, src = min(cands, key=lambda c: (len(c[0]), c[0] == c[0].upper()))
    n = tidy_case(n)
    return n[0].upper() + n[1:], src


# --------------------------------------------------------------------------- purpose / origin rules
PURPOSE_RULES = [
    # (tag, regex over MONDE*T descriptions + citation titles)
    ("Natural product / antibiotic", r"mycin|toxin|antibiotic|lantibiotic|nisin|depsipeptide|natural product|"
                                     r"sporin|cyclosporin|vancomycin|teixobactin|lasso peptide|thiopeptide|ribosomally synthesized|"
                                     r"phalloidin|amanitin|microcystin|nodularin|cyclopeptide|cyclotheonamide|bacitracin|"
                                     r"gramicidin|daptomycin|polymyxin|actinomycin|echinomycin|quinomycin|bleomycin"),
    ("Inhibitor / drug design", r"inhibitor|antagonist|agonist|\bdrug|macrocycl|peptidomimetic"),
    ("Therapeutic / hormone peptide", r"insulin|glucagon|glp-1|hormone|vaccine|antimicrobial peptide|defensin|oxytocin|vasopressin"),
    ("Protein design / foldamer", r"de novo|designed|foldamer|coiled[- ]coil|helical bundle|stapled|beta-peptide|β-peptide"),
    ("Chromophore / fluorescent protein", r"fluorescent protein|\bgfp\b|\brfp\b|\byfp\b|chromophore|mcherry|dronpa|kaede"),
    ("Enzyme mechanism / intermediate", r"reaction intermediate|catalytic intermediate|covalent intermediate|"
                                        r"acyl-enzyme|suicide inhibit|mechanism-based|covalent adduct"),
]
NATURAL_PRODUCT = re.compile(PURPOSE_RULES[0][1], re.I)


def purpose_tags(descs, titles, pcm, mondet_class, synth_rows, parent):
    """A keyword tag counts if it matches >= 20% of the code's distinct entity descriptions, or the
    title of a paper that names the ncAA itself. Common residues found in hundreds of unrelated
    proteins therefore don't collect every tag."""
    tags = set()
    descs = sorted(set(descs))
    for tag, rx in PURPOSE_RULES:
        hits = sum(bool(re.search(rx, d, re.I)) for d in descs)
        if (descs and hits >= max(1, 0.2 * len(descs))) or any(re.search(rx, t, re.I) for t in titles):
            tags.add(tag)
    if biological_ptm(pcm, parent):
        tags.add("Post-translational modification")
    for p in pcm:
        if "Chromophore" in (p.get("category") or ""):
            tags.add("Chromophore / fluorescent protein")
    if mondet_class == "chromophore":
        tags.add("Chromophore / fluorescent protein")
    if synth_rows:
        tags.add("Genetic code expansion")
    return sorted(tags)


# RCSB's modification annotation describes the chemistry relative to the parent residue, not whether
# it happens in nature (4-methyl-Phe is annotated "Methylation"). Only these are treated as biological
# PTMs, and only on the listed parents (None = any parent).
BIOLOGICAL_PTMS = {
    "Phosphorylation": {"SER", "THR", "TYR", "HIS", "ASP", "LYS", "ARG", "CYS"},
    "Methylation": {"LYS", "ARG", "HIS", "GLN", "GLU", "ASN", "CYS"},
    "Acetylation": {"LYS", "SER", "THR"},
    "Hydroxylation": {"PRO", "LYS", "ASN", "ASP", "TRP"},
    "Oxidation": {"MET", "CYS", "TRP", "TYR"},
    "Sulfation": {"TYR"},
    "Carboxylation": {"GLU", "LYS"},
    "Deimination": {"ARG"}, "Citrullination": {"ARG"},
    "Nitration": {"TYR", "TRP"},
    "Glycosylation": None, "Lipidation": None, "ADP-ribosylation": None, "Formylation": {"LYS", "MET"},
    "Crotonylation": {"LYS"}, "Succinylation": {"LYS"}, "Malonylation": {"LYS"}, "Hydroxybutyrylation": {"LYS"},
    "Sulfenylation": {"CYS"}, "Sulfinylation": {"CYS"}, "Sulfonylation": {"CYS"}, "S-nitrosylation": {"CYS"},
    "Amidation": None, "Pyrrolidone carboxylic acid": {"GLN", "GLU"},
}


def biological_ptm(pcm, parent):
    out = []
    for p in pcm:
        t = p.get("type")
        if p.get("category") == "Named protein modification" and t in BIOLOGICAL_PTMS:
            allowed = BIOLOGICAL_PTMS[t]
            parents = set(p.get("rcsb_modified_residue_id") or []) | set(parent or [])
            if allowed is None or parents & allowed:
                out.append(t)
    return sorted(set(out))


def origin(organisms, descs, pcm, synth_rows, parent, purpose):
    """Natural / synthetic / unclear, with the reason (rules in PLAN.md)."""
    orgs = {o.strip().lower() for o in organisms if o and o.strip()}
    ptm = biological_ptm(pcm, parent)
    if ptm:
        return "Natural", f"biological post-translational modification ({', '.join(ptm)} of {'/'.join(parent or []) or 'parent'}; RCSB)"
    if any("chromophore" in (p.get("category") or "").lower() for p in pcm):
        return "Natural", "protein-derived chromophore (RCSB)"
    natural_orgs = orgs - {"synthetic construct", "unidentified", "none", "nan", "n.f."}
    if natural_orgs and "Natural product / antibiotic" in purpose:
        return "Natural", "natural-product entity from a natural source organism (MONDE*T)"
    if synth_rows:
        return "Synthetic", "genetically encoded via an engineered aaRS (iNClusive)"
    if orgs and orgs <= {"synthetic construct"}:
        return "Synthetic", "only seen in synthetic constructs (MONDE*T)"
    return "Unclear", "sources do not say"


# --------------------------------------------------------------------------- publications
def abstract_text(inv):
    if not inv:
        return ""
    pos = sorted((p, w) for w, ps in inv.items() for p in ps)
    return " ".join(w for _, w in pos)


def publications(code, pdb_ids, names, synth_rows, limit=10):
    papers = {}
    for p in pdb_ids:
        e = load_json(CACHE / "rcsb_entry" / f"{p}.json")
        cit = (e or {}).get("rcsb_primary_citation") or {}
        pmid, doi = cit.get("pdbx_database_id_PubMed"), (cit.get("pdbx_database_id_DOI") or "").lower()
        key = f"pmid_{pmid}" if pmid else (f"doi_{doi.replace('/', '_')}" if doi else None)
        if not key:
            continue
        rec = papers.setdefault(key, {"pdb": [], "title": cit.get("title"), "year": cit.get("year"),
                                      "journal": cit.get("journal_abbrev"), "pmid": pmid, "doi": doi or None})
        rec["pdb"].append(p)
    for r in synth_rows:
        doi = (r.get("DOI") or "").replace("https://doi.org/", "").lower()
        if doi:
            papers.setdefault(f"doi_{doi.replace('/', '_')}", {"pdb": [], "title": None, "year": None,
                                                              "journal": None, "pmid": None, "doi": doi,
                                                              "inclusive": True})
    terms = {t.lower() for t in names if t and len(t) >= 4}
    code_rx = re.compile(rf"(?<![A-Za-z0-9]){re.escape(code)}(?![A-Za-z0-9])")  # case-sensitive: 'FOR' != 'for'
    out = []
    for key, rec in papers.items():
        w = load_json(CACHE / "openalex" / f"{key}.json")
        if w:
            rec["title"] = rec["title"] or w.get("title")
            rec["year"] = rec["year"] or w.get("publication_year")
            rec["doi"] = rec["doi"] or (w.get("doi") or "").replace("https://doi.org/", "") or None
            rec["citations"] = w.get("cited_by_count")
            raw = f"{w.get('title') or ''} {abstract_text(w.get('abstract_inverted_index'))}"
        else:
            rec["citations"] = None
            raw = rec["title"] or ""
        text = raw.lower()
        # "emphasis on the ncAA": the paper's title/abstract names it (by code, name or synonym)
        rec["mentionsNcAA"] = bool(rec.get("inclusive")) or bool(code_rx.search(raw)) or any(
            re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", text) for t in terms)
        out.append(rec)
    out.sort(key=lambda r: (not r["mentionsNcAA"], -(r["citations"] or 0)))
    return out[:limit], len(out)


# --------------------------------------------------------------------------- main
def build_record(code, variants, mondet, overrides, review):
    main, classes, synth = mondet
    chem = load_json(CACHE / "rcsb_chemcomp" / f"{code}.json")
    cif = CACHE / "ccd" / f"{code}.cif"
    rec = {"id": code, "sources": []}

    # --- CCD structure + validation
    mol = ccd.build(code, cif.read_text()) if cif.exists() else None
    if mol is None:
        review.append((code, "no CCD entry"))
    elif not mol.valid:
        review.append((code, "; ".join(mol.problems)))
    elif not mol.stereo_verified:
        review.append((code, "stereo not verified, drawn without stereo: " + "; ".join(mol.notes)))
    rec["ccdValid"] = bool(mol and mol.valid)
    rec["stereoVerified"] = bool(mol and mol.valid and mol.stereo_verified)

    # --- RCSB
    cc = (chem or {}).get("chem_comp") or {}
    info = (chem or {}).get("rcsb_chem_comp_info") or {}
    pcm = (chem or {}).get("pdbx_chem_comp_pcm") or []
    if chem:
        rec["sources"].append("RCSB")
    rec.update({
        "ccdName": cc.get("name"),
        "formula": cc.get("formula"),
        "formulaWeight": cc.get("formula_weight"),
        "ccdFormalCharge": cc.get("pdbx_formal_charge"),
        "ccdType": cc.get("type"),
        "parent": [x for x in (cc.get("mon_nstd_parent_comp_id") or []) if x] if isinstance(cc.get("mon_nstd_parent_comp_id"), list)
                  else [x.strip() for x in (cc.get("mon_nstd_parent_comp_id") or "").split(",") if x.strip()],
        "atomCount": info.get("atom_count"),
        "heavyAtomCount": info.get("atom_count_heavy"),
        "smiles": ((chem or {}).get("rcsb_chem_comp_descriptor") or {}).get("SMILES_stereo"),
        "inchikey": ((chem or {}).get("rcsb_chem_comp_descriptor") or {}).get("InChIKey"),
        "modifications": sorted({f"{p.get('type')}" for p in pcm if p.get("type") not in (None, "None")}),
        "synonyms": sorted({s["name"] for s in (chem or {}).get("rcsb_chem_comp_synonyms") or []
                            if s.get("name") and not OPENEYE_STYLE.search(s["name"])}),
    })

    # --- MONDE*T / iNClusive
    m = main.get(code)
    synth_rows = synth.get(code, [])
    descs = [d for d in literal_list(m["description"]) if isinstance(d, str)] if m else []
    orgs = [o for o in literal_list(m["source_organism"]) if isinstance(o, str)] if m else []
    if m:
        rec["sources"].append("MONDE*T")
    if synth_rows:
        rec["sources"].append("iNClusive")
    mclass = (classes.get(code) or {}).get("parent")
    rec.update({
        "mondetClass": mclass,
        "nStructures": int(m["structures"]) if m and m.get("structures", "").isdigit() else None,
        "descriptions": sorted(set(descs))[:40],
        "organisms": sorted(set(orgs))[:40],
        "aaRS": [{"aaRS": r.get("aaRS"), "organism": r.get("aaRS organism"), "application": r.get("Application"),
                  "doi": r.get("DOI")} for r in synth_rows][:20],
    })

    # --- names
    name, name_src = human_name(code, chem, synth_rows, overrides.get("names", {}))
    rec["name"], rec["nameSource"] = name, name_src

    # --- functional groups (SMARTS on the validated CCD molecule only)
    if mol and mol.valid:
        core = {n for v in variants for n in v["backboneAtoms"]}
        core |= {mol.atom_names[i] for i in mol.backbone | mol.leaving}
        mask = functional_groups.backbone_mask(mol.mol, core, mol.atom_names)
        rec["functionalGroups"] = functional_groups.find(mol.mol, mask)
    else:
        rec["functionalGroups"] = None

    # --- publications, purpose, origin
    pdb_ids = []
    if m:
        for e in literal_list(m["entity_IDs"]):
            pid = str(e).split("_")[0].upper()
            if pid not in pdb_ids:
                pdb_ids.append(pid)
    names_for_match = [name] + rec["synonyms"] + [(r.get("ncAA short name(s)") or "") for r in synth_rows] + \
                      [(r.get("ncAA abbreviation(s)") or "") for r in synth_rows]
    pubs, n_papers = publications(code, pdb_ids[:400], names_for_match, synth_rows)
    rec["publications"], rec["nPapers"] = pubs, n_papers
    rec["purpose"] = purpose_tags(descs, [p["title"] or "" for p in pubs if p["mentionsNcAA"]], pcm, mclass,
                                  synth_rows, rec["parent"])
    rec["origin"], rec["originReason"] = origin(orgs, descs, pcm, synth_rows, rec["parent"], rec["purpose"])
    for field in ("origin", "purpose"):  # hand corrections win
        if code in overrides.get(field, {}):
            rec[field] = overrides[field][code]
            if field == "origin":
                rec["originReason"] = "manual curation"

    # --- photophysics: no structured source exists; only flag candidates for manual curation
    apps = " ".join(r.get("Application") or "" for r in synth_rows).lower()
    rec["photophysicsCandidate"] = bool(mclass == "chromophore" or "Chromophore / fluorescent protein" in rec["purpose"]
                                        or re.search(r"fluoresc|photo|crosslink|caged|light", apps))
    rec["photophysics"] = overrides.get("photophysics", {}).get(code)  # curated values only

    # --- the drFrankenstein runs for this code (one tab per charge state on the card)
    rec["variants"] = sorted(variants, key=lambda v: (v["backbone"] != "alpha_amino_acids", v["charge"]))
    rec["chemistry"] = variants[0]["chemistry"] if variants else None
    if not m:
        review.append((code, "not in MONDE*T"))
    return rec


def load_overrides():
    out = {"names": {}, "photophysics": {}, "origin": {}, "purpose": {}}
    f = OVERRIDES / "names_override.tsv"
    if f.exists():
        for line in f.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                code, name = line.split("\t", 1)
                out["names"][code.strip()] = name.strip()
    f = OVERRIDES / "origin_override.tsv"   # CODE<TAB>Natural|Synthetic|Unclear
    if f.exists():
        for line in f.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                code, val = line.split("\t", 1)
                out["origin"][code.strip()] = val.strip()
    f = OVERRIDES / "purpose_override.tsv"  # CODE<TAB>tag; tag; tag
    if f.exists():
        for line in f.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                code, val = line.split("\t", 1)
                out["purpose"][code.strip()] = sorted(t.strip() for t in val.split(";") if t.strip())
    f = OVERRIDES / "photophysics.json"
    if f.exists():
        out["photophysics"] = json.loads(f.read_text())
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # --all: every code in the input folder; --codes-from: codes with collected runs. Both may be given.
    g = ap
    g.add_argument("--codes-from", type=Path)
    g.add_argument("--all", action="store_true")
    a = ap.parse_args()

    variants = input_variants()
    if not (a.all or a.codes_from):
        ap.error("give --all and/or --codes-from")
    codes = sorted((set(variants) if a.all else set())
                   | ({d["id"] for d in json.loads(a.codes_from.read_text())} if a.codes_from else set()))
    mondet = load_mondet()
    overrides = load_overrides()
    review, records = [], []
    for code in codes:
        records.append(build_record(code, variants.get(code, []), mondet, overrides, review))
    out = ROOT / "build_data"
    (out / "metadata.json").write_text(json.dumps(records, indent=1, ensure_ascii=False))
    (out / "review.tsv").write_text("code\tissue\n" + "".join(f"{c}\t{i}\n" for c, i in review))
    print(f"{len(records)} records, {len(review)} review items -> {out}")


if __name__ == "__main__":
    main()
