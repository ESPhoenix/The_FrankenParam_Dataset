"""
Build RDKit molecules from wwPDB Chemical Component Dictionary (CCD) mmCIF files, and check them.

RDKit is only trusted when it agrees with the CCD itself. Each molecule is built from the CCD
atom/bond tables (not from the CCD SMILES strings, which are broken for some entries, e.g. 2AS)
and must reproduce the CCD's own InChIKey, molecular formula and net formal charge. If it doesn't,
the molecule is marked invalid and must not be used for pattern matching or drawing without a
person reviewing it.
"""
import re
import shlex
from dataclasses import dataclass, field

from rdkit import Chem, RDLogger
from rdkit.Chem import rdMolDescriptors
from rdkit.Geometry import Point3D

RDLogger.DisableLog("rdApp.*")

BOND_ORDERS = {"SING": Chem.BondType.SINGLE, "DOUB": Chem.BondType.DOUBLE,
               "TRIP": Chem.BondType.TRIPLE, "QUAD": Chem.BondType.QUADRUPLE,
               "AROM": Chem.BondType.AROMATIC}


def parse_cif(text):
    """Minimal mmCIF reader for a single CCD entry: returns {category: [rows as dicts]} and items."""
    tables, items = {}, {}
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line == "loop_":
            cols = []
            i += 1
            while i < len(lines) and lines[i].strip().startswith("_"):
                cols.append(lines[i].strip())
                i += 1
            cat = cols[0].split(".")[0]
            buf = []
            while i < len(lines) and not lines[i].strip().startswith(("loop_", "_", "#")):
                raw = lines[i]
                if raw.startswith(";"):  # multi-line text value
                    txt = [raw[1:]]
                    i += 1
                    while not lines[i].startswith(";"):
                        txt.append(lines[i])
                        i += 1
                    buf.append("\n".join(txt).strip())
                else:
                    buf += shlex.split(raw, posix=True)
                i += 1
            n = len(cols)
            tables[cat] = [dict(zip([c.split(".", 1)[1] for c in cols], buf[k:k + n]))
                           for k in range(0, len(buf) - n + 1, n)]
            continue
        if line.startswith("_") and "." in line:
            parts = shlex.split(line, posix=True)
            key = parts[0]
            if len(parts) > 1:
                items[key] = parts[1]
            elif i + 1 < len(lines) and lines[i + 1].startswith(";"):
                i += 1
                txt = [lines[i][1:]]
                i += 1
                while not lines[i].startswith(";"):
                    txt.append(lines[i])
                    i += 1
                items[key] = "\n".join(txt).strip()
            elif i + 1 < len(lines):
                i += 1
                items[key] = shlex.split(lines[i], posix=True)[0]
        i += 1
    return tables, items


@dataclass
class CCDMol:
    code: str
    mol: Chem.Mol = None                       # full component, explicit H, ideal 3D coords
    atom_names: list = field(default_factory=list)
    leaving: set = field(default_factory=set)  # atom indices that leave on polymerisation
    backbone: set = field(default_factory=set)  # CCD backbone-flagged atom indices
    valid: bool = False
    stereo_verified: bool = True               # False: connectivity matches the CCD, stereo/protonation doesn't
    problems: list = field(default_factory=list)
    notes: list = field(default_factory=list)   # differences tolerated in the stereo-unverified tier
    ccd: dict = field(default_factory=dict)    # descriptors / names straight from the CCD


def _value(v):
    return None if v in (None, "?", ".") else v


def build(code, cif_text):
    tables, items = parse_cif(cif_text)
    out = CCDMol(code)
    atoms = tables.get("_chem_comp_atom", [])
    bonds = tables.get("_chem_comp_bond", [])
    descs = tables.get("_pdbx_chem_comp_descriptor", [])
    out.ccd = {
        "name": _value(items.get("_chem_comp.name")),
        "formula": _value(items.get("_chem_comp.formula")),
        "formal_charge": (lambda v: int(v) if v is not None else None)(_value(items.get("_chem_comp.pdbx_formal_charge"))),
        "type": _value(items.get("_chem_comp.type")),
        "parent": _value(items.get("_chem_comp.mon_nstd_parent_comp_id")),
        "inchikey": next((d["descriptor"] for d in descs if d.get("type") == "InChIKey"), None),
        "inchi": next((d["descriptor"] for d in descs if d.get("type") == "InChI"), None),
    }
    if not atoms:
        out.problems.append("no atoms in CCD entry")
        return out

    rw = Chem.RWMol()
    idx = {}
    conf = Chem.Conformer(len(atoms))
    for k, a in enumerate(atoms):
        sym = a["type_symbol"].capitalize()
        atom = Chem.Atom(sym if sym != "D" else "H")
        atom.SetFormalCharge(int(_value(a.get("charge")) or 0))
        atom.SetNoImplicit(True)  # the CCD lists every hydrogen explicitly
        idx[a["atom_id"]] = rw.AddAtom(atom)
        out.atom_names.append(a["atom_id"])
        if a.get("pdbx_leaving_atom_flag") == "Y":
            out.leaving.add(k)
        if a.get("pdbx_backbone_atom_flag") == "Y":
            out.backbone.add(k)
        xyz = [a.get(f"pdbx_model_Cartn_{c}_ideal") for c in "xyz"]
        if any(_value(v) is None for v in xyz):
            xyz = [a.get(f"model_Cartn_{c}") for c in "xyz"]
        try:
            conf.SetAtomPosition(k, Point3D(*map(float, xyz)))
        except (TypeError, ValueError):
            out.problems.append(f"no coordinates for {a['atom_id']}")
    for b in bonds:
        order = BOND_ORDERS.get(b["value_order"].upper(), Chem.BondType.SINGLE)
        rw.AddBond(idx[b["atom_id_1"]], idx[b["atom_id_2"]], order)
    mol = rw.GetMol()
    mol.AddConformer(conf, assignId=True)
    try:
        Chem.SanitizeMol(mol)
    except Exception as e:  # noqa: BLE001
        out.problems.append(f"RDKit sanitisation failed: {e}")
        return out
    Chem.AssignStereochemistryFrom3D(mol)
    out.mol = mol

    # ---- cross-checks against the CCD's own records
    formula = rdMolDescriptors.CalcMolFormula(mol)
    if _hill(formula) != _hill(out.ccd["formula"] or ""):
        out.problems.append(f"formula mismatch: RDKit {formula} vs CCD {out.ccd['formula']}")
    if out.ccd["formal_charge"] is not None and Chem.GetFormalCharge(mol) != out.ccd["formal_charge"]:
        out.problems.append(f"charge mismatch: RDKit {Chem.GetFormalCharge(mol)} vs CCD {out.ccd['formal_charge']}")
    key = Chem.MolToInchiKey(mol)
    if not out.ccd["inchikey"]:
        out.problems.append("CCD has no InChIKey to check against")
    elif key != out.ccd["inchikey"]:
        if key.split("-")[0] == out.ccd["inchikey"].split("-")[0]:
            out.problems.append(f"stereo/protonation differs from CCD InChIKey ({key} vs {out.ccd['inchikey']})")
        else:
            out.problems.append(f"InChIKey mismatch: RDKit {key} vs CCD {out.ccd['inchikey']}")
    # Second tier: atoms, bonds, formula and charge agree with the CCD but stereo (or the InChI's
    # protonation layer) doesn't. Keep the molecule for stereo-independent uses (functional groups,
    # a drawing) but strip all stereo so nothing downstream shows stereo we couldn't confirm.
    if out.problems and all(p.startswith("stereo/protonation differs") for p in out.problems):
        Chem.RemoveStereochemistry(mol)
        Chem.FindPotentialStereoBonds(mol, cleanIt=True)  # stereogenic C=C become "either" (crossed) bonds
        out.stereo_verified = False
        out.notes, out.problems = out.problems, []
    out.valid = not out.problems
    return out


def _hill(formula):
    """Element counts from a formula string like 'C5 H9 N O4' or 'C5H9NO4' (charges ignored)."""
    counts = {}
    formula = re.sub(r"[+-]\d*$|\s[+-]?\d+$", "", formula.strip())  # drop a trailing net charge
    for el, n in re.findall(r"([A-Z][a-z]?)(\d*)", formula):
        counts[el] = counts.get(el, 0) + int(n or 1)
    return counts
