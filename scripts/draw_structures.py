#!/usr/bin/env python
"""
Draw a ChemDraw-style (ACS 1996) SVG of each ncAA as it sits in a peptide chain.

  * starts from the CCD molecule built and checked in ccd.py (InChIKey/formula/charge match the CCD)
  * removes the CCD "leaving" atoms (OXT/HXT, the extra N-H) and puts in their place short stubs of
    the neighbouring residues (the previous residue's C=O on the N, the next residue's N-H on the C),
    ending in wavy bonds; the stubs are drawn thin and light grey so the ncAA stands out
  * checks the drawing: the final 2D molblock (coordinates + wedges) is read back in, the stubs are
    swapped back for the original leaving atoms, and the InChIKey must equal the CCD InChIKey. This
    catches wrong connectivity, wrong wedges/stereocentres and lost double-bond geometry.

A drawing that fails any check is NOT written; the code is listed in build_data/draw_review.tsv.

Usage:  python scripts/draw_structures.py --out public/data/structures [codes...]   (default: all cached)
"""
import argparse
import json
import re
import sys
from pathlib import Path

from rdkit import Chem
from rdkit.Chem import AllChem, rdDepictor
from rdkit.Chem.Draw import rdMolDraw2D

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ccd  # noqa: E402
from optimise_svg import optimise, verify  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "build_data" / "structures_raw"  # RDKit originals, before optimise_svg
CACHE = ROOT / "build_data" / "cache"
STUB_COLOUR = "#b0b0b0"
rdDepictor.SetPreferCoordGen(True)


def leaving_atoms(m: ccd.CCDMol, backbone_names):
    """CCD leaving atoms, plus any H on them (the CCD sometimes flags OXT but not its H).
    drFrankenstein's backbone atoms fill in a link the CCD doesn't flag: one H on a backbone N
    that has no leaving atom, and the OH on a backbone C that has none."""
    mol = m.mol
    leaving = set(m.leaving)
    added = False
    linked = {n.GetIdx() for i in leaving for n in mol.GetAtomWithIdx(i).GetNeighbors()}
    for i, name in enumerate(m.atom_names):
        if name not in backbone_names or i in linked or i in leaving:
            continue
        a = mol.GetAtomWithIdx(i)
        if a.GetSymbol() == "N":
            hs = [n.GetIdx() for n in a.GetNeighbors() if n.GetAtomicNum() == 1]
            if len(hs) >= 2:  # keep one N-H for the peptide bond
                leaving.add(hs[-1])
                added = True
        elif a.GetSymbol() == "C":
            for o in a.GetNeighbors():
                b = mol.GetBondBetweenAtoms(i, o.GetIdx())
                if o.GetSymbol() == "O" and b.GetBondType() == Chem.BondType.SINGLE and \
                        any(h.GetAtomicNum() == 1 for h in o.GetNeighbors()):
                    leaving.add(o.GetIdx())
                    added = True
                    break
    for i in list(leaving):
        leaving |= {n.GetIdx() for n in mol.GetAtomWithIdx(i).GetNeighbors() if n.GetAtomicNum() == 1}
    source = "CCD" if not added else ("CCD + drFrankenstein backbone atoms" if m.leaving else "drFrankenstein backbone atoms")
    return leaving, source


def standard_leaving(m: ccd.CCDMol, leaving):
    """True if the leaving atoms are only hydrogens and/or hydroxyl O's (OXT-like) on a carbon."""
    for i in leaving:
        a = m.mol.GetAtomWithIdx(i)
        if a.GetAtomicNum() == 1:
            continue
        heavy_nb = [n for n in a.GetNeighbors() if n.GetAtomicNum() > 1 and n.GetIdx() not in leaving]
        if not (a.GetSymbol() == "O" and len(heavy_nb) == 1 and heavy_nb[0].GetSymbol() == "C"):
            return False
    return True


def peptide_context(m: ccd.CCDMol, leaving):
    """Replace leaving atoms with neighbouring-residue stubs. Returns (mol, stub_atoms)."""
    mol = Chem.RWMol(m.mol)
    # connection points = non-leaving atoms bonded to a leaving atom
    links = {}
    for li in leaving:
        for nb in mol.GetAtomWithIdx(li).GetNeighbors():
            if nb.GetIdx() not in leaving:
                links.setdefault(nb.GetIdx(), []).append(li)
    stub_atoms = set()
    for anchor in links:
        a = mol.GetAtomWithIdx(anchor)
        if a.GetSymbol() == "N":          # previous residue: ~C(=O)-N
            c = mol.AddAtom(Chem.Atom(6)); o = mol.AddAtom(Chem.Atom(8)); d = mol.AddAtom(Chem.Atom(0))
            mol.AddBond(anchor, c, Chem.BondType.SINGLE); mol.AddBond(c, o, Chem.BondType.DOUBLE)
            mol.AddBond(c, d, Chem.BondType.SINGLE)
            stub_atoms |= {c, o, d}
        elif a.GetSymbol() == "C":        # next residue: C-N(H)~
            n = mol.AddAtom(Chem.Atom(7)); d = mol.AddAtom(Chem.Atom(0))
            mol.AddBond(anchor, n, Chem.BondType.SINGLE); mol.AddBond(n, d, Chem.BondType.SINGLE)
            stub_atoms |= {n, d}
        else:                             # any other link (S, O, ...): just an attachment point
            d = mol.AddAtom(Chem.Atom(0))
            mol.AddBond(anchor, d, Chem.BondType.SINGLE)
            stub_atoms.add(d)
    for li in sorted(leaving, reverse=True):
        mol.RemoveAtom(li)
    # indices shift after removals; map stub atoms (all added after the originals) accordingly
    shift = lambda i: i - sum(1 for li in leaving if li < i)  # noqa: E731
    stub_atoms = {shift(i) for i in stub_atoms}
    out = mol.GetMol()
    for at in out.GetAtoms():
        at.SetNoImplicit(False)
        at.SetNumExplicitHs(0)
    Chem.SanitizeMol(out)
    return out, stub_atoms


def core_key(mol, drop):
    """InChIKey of `mol` with atoms `drop` removed and open valences filled with H."""
    rw = Chem.RWMol(mol)
    anchors = {n.GetIdx() for i in drop for n in mol.GetAtomWithIdx(i).GetNeighbors()} - set(drop)
    for i in anchors:  # only atoms that lose a neighbour get their H refilled
        rw.GetAtomWithIdx(i).SetNoImplicit(False)
    for i in sorted(drop, reverse=True):
        rw.RemoveAtom(i)
    m = rw.GetMol()
    Chem.SanitizeMol(m)
    m.RemoveAllConformers()  # stereo from explicit tags only; InChI would otherwise re-read it from coordinates
    return Chem.MolToInchiKey(m)


def depict(mol, stub_atoms):
    """2D coordinates from scratch (stereo kept from the 3D perception), wedges, no explicit H."""
    mol = Chem.Mol(mol)
    mol.RemoveAllConformers()  # chiral tags / E-Z come from the CCD 3D perception in ccd.build()
    params = Chem.RemoveHsParameters()
    params.removeDefiningBondStereo = False
    mol = Chem.RemoveHs(mol, params, sanitize=True)
    rdDepictor.Compute2DCoords(mol)
    Chem.WedgeMolBonds(mol, mol.GetConformer())
    return mol


def check_drawing(drawn, reference_key):
    """Read the drawn molblock back (stereo from the 2D wedges), drop the stubs, and compare with the
    CCD molecule minus its leaving atoms (stereo from the CCD's 3D coordinates)."""
    block = Chem.MolToMolBlock(drawn)
    back = Chem.MolFromMolBlock(block, removeHs=False)  # stereo re-read from the 2D wedges
    if back is None:
        return False, "molblock did not read back"
    # atom properties don't survive a molblock, but atom order does: carry the marks by index
    stubs = {a.GetIdx() for a in drawn.GetAtoms() if a.HasProp("stub")}
    Chem.AssignChiralTypesFromBondDirs(back)
    Chem.AssignStereochemistry(back, cleanIt=True, force=True)
    try:
        key = core_key(back, stubs)
    except Exception as e:  # noqa: BLE001
        return False, f"drawn core failed sanitisation: {e}"
    if key != reference_key:
        return False, f"drawn core InChIKey {key} != CCD core {reference_key}"
    return True, ""


def svg_for(drawn, stub_atoms):
    # Prepare the molecule ourselves and stop RDKit re-preparing it: its own preparation can add
    # atoms/bonds and shift indices, which would grey the wrong parts of the drawing.
    prepared = rdMolDraw2D.PrepareMolForDrawing(drawn, kekulize=True, addChiralHs=False, wedgeBonds=False)
    if prepared.GetNumAtoms() != drawn.GetNumAtoms() or prepared.GetNumBonds() != drawn.GetNumBonds():
        raise RuntimeError("RDKit changed the atom/bond count while preparing the drawing")
    d = rdMolDraw2D.MolDraw2DSVG(-1, -1)  # size from bond length
    opts = d.drawOptions()
    rdMolDraw2D.SetACS1996Mode(opts, rdMolDraw2D.MeanBondLength(prepared) or 1.5)
    opts.prepareMolsBeforeDrawing = False
    opts.dummiesAreAttachments = True     # '*' drawn as a wavy attachment bond
    opts.clearBackground = False
    opts.addStereoAnnotation = False
    d.DrawMolecule(prepared)
    d.FinishDrawing()
    svg = d.GetDrawingText()
    # every bond path's class must name the same two atoms as our bond with that index
    for k, a1, a2 in re.findall(r"class='bond-(\d+) atom-(\d+) atom-(\d+)'", svg):
        b = prepared.GetBondWithIdx(int(k))
        if {b.GetBeginAtomIdx(), b.GetEndAtomIdx()} != {int(a1), int(a2)}:
            raise RuntimeError(f"SVG bond-{k} does not match molecule bond {k}")
    # grey + thin for stub bonds and atom labels, written into each element's own style attribute:
    # a <style> block would leak to every other SVG when several are inlined on one page
    stub_bonds = {b.GetIdx() for b in prepared.GetBonds()
                  if b.GetBeginAtomIdx() in stub_atoms or b.GetEndAtomIdx() in stub_atoms}

    def recolour(el):
        cls = re.search(r"class='([^']*)'", el)
        if not cls:
            return el
        names = cls.group(1).split()
        bond = next((int(n[5:]) for n in names if n.startswith("bond-")), None)
        atoms = [int(n[5:]) for n in names if n.startswith("atom-")]
        is_stub = bond in stub_bonds if bond is not None else (atoms and all(i in stub_atoms for i in atoms))
        if not is_stub:
            return el
        el = re.sub(r"stroke:#[0-9A-Fa-f]{6}", f"stroke:{STUB_COLOUR}", el)
        el = re.sub(r"fill:#[0-9A-Fa-f]{6}", f"fill:{STUB_COLOUR}", el)
        el = re.sub(r"fill='#[0-9A-Fa-f]{6}'", f"fill='{STUB_COLOUR}'", el)  # atom-label glyphs use the attribute
        return el

    svg = re.sub(r"<(path|text|ellipse|polygon)\b[^>]*>", lambda m: recolour(m.group(0)), svg)
    svg = re.sub(r"<\?xml[^>]*\?>\s*", "", svg)
    return svg


def draw(code, backbone_names=()):
    cif = CACHE / "ccd" / f"{code}.cif"
    if not cif.exists():
        return None, "no CCD file"
    m = ccd.build(code, cif.read_text())
    if not m.valid:
        return None, "CCD molecule failed validation: " + "; ".join(m.problems)
    leaving, source = leaving_atoms(m, set(backbone_names))
    if not leaving:
        return None, "no leaving atoms in the CCD and no usable backbone atoms, so connection points are unknown"
    if not standard_leaving(m, leaving):
        names = ", ".join(sorted(m.atom_names[i] for i in leaving if m.mol.GetAtomWithIdx(i).GetAtomicNum() > 1))
        return None, f"unusual leaving group ({names}); check how this residue links before drawing"
    ctx, stubs = peptide_context(m, leaving)
    for i in stubs:  # carry stub marks through H removal and depiction as atom properties
        ctx.GetAtomWithIdx(i).SetBoolProp("stub", True)
    drawn = depict(ctx, stubs)
    drawn_stubs = {a.GetIdx() for a in drawn.GetAtoms() if a.HasProp("stub")}
    ok, why = check_drawing(drawn, core_key(m.mol, leaving))
    if not ok:
        return None, why
    return svg_for(drawn, drawn_stubs), source


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "public" / "data" / "structures")
    ap.add_argument("codes", nargs="*")
    a = ap.parse_args()
    codes = a.codes or sorted(p.stem for p in (CACHE / "ccd").glob("*.cif"))
    a.out.mkdir(parents=True, exist_ok=True)
    meta = ROOT / "build_data" / "metadata.json"
    bb = {r["id"]: {n for v in r["variants"] for n in v["backboneAtoms"]} for r in json.loads(meta.read_text())} \
        if meta.exists() else {}
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    review, fallback = [], []
    for code in codes:
        try:
            svg, why = draw(code, bb.get(code, ()))
        except Exception as e:  # noqa: BLE001
            svg, why = None, f"exception: {e}"
        if svg:
            # the site gets a smaller copy; verify() checks it draws exactly the same paths
            (RAW_DIR / f"{code}.svg").write_text(svg)
            small = optimise(svg)
            problem = verify(svg, small)
            if problem:
                raise RuntimeError(f"{code}: optimised SVG differs ({problem})")
            (a.out / f"{code}.svg").write_text(small)
            if why != "CCD":
                fallback.append(code)
        else:
            review.append((code, why))
            (a.out / f"{code}.svg").unlink(missing_ok=True)
    (ROOT / "build_data" / "draw_review.tsv").write_text("code\tissue\n" + "".join(f"{c}\t{w}\n" for c, w in review))
    print(f"{len(codes) - len(review)}/{len(codes)} drawn ({len(fallback)} using drFrankenstein backbone atoms: "
          f"{' '.join(fallback)}); {len(review)} need review (build_data/draw_review.tsv)")


if __name__ == "__main__":
    main()
