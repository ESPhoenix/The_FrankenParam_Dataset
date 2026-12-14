"""Nα-protected forms (Fmoc, Boc) of a CCD amino acid, for exact-structure lookup in PubChem.

Nothing here is a property of the ncAA: the protected structure is only a search key. Whether such a
building block exists (and who sells it) comes from PubChem, matched on the full InChIKey.

Only the backbone N is protected, and only when it can be identified unambiguously (one N named "N"
in the CCD, else exactly one N among drFrankenstein's backbone atoms) and carries an H. Side-chain
protection (e.g. Fmoc-Orn(Boc)-OH) is not attempted.

Self-test: python scripts/protecting_groups.py
"""
from rdkit import Chem

PG = {
    "Fmoc": Chem.MolFromSmiles("O=C(OCC1c2ccccc2-c2ccccc21)[*]"),
    "Boc": Chem.MolFromSmiles("O=C(OC(C)(C)C)[*]"),
}


def backbone_n(m, backbone_names=()):
    """Index of the backbone N, or None if it can't be identified unambiguously."""
    named = [i for i, n in enumerate(m.atom_names) if n == "N" and m.mol.GetAtomWithIdx(i).GetSymbol() == "N"]
    if len(named) == 1:
        return named[0]
    cfg = [i for i, n in enumerate(m.atom_names) if n in backbone_names and m.mol.GetAtomWithIdx(i).GetSymbol() == "N"]
    return cfg[0] if len(cfg) == 1 else None


def protect(mol, n_idx, group):
    """Copy of `mol` (explicit H) with one H on atom n_idx replaced by the protecting group."""
    hs = [a.GetIdx() for a in mol.GetAtomWithIdx(n_idx).GetNeighbors() if a.GetAtomicNum() == 1]
    if not hs:
        return None
    rw = Chem.RWMol(mol)
    rw.RemoveAtom(hs[0])
    n = n_idx if hs[0] > n_idx else n_idx - 1
    combo = Chem.RWMol(Chem.CombineMols(rw.GetMol(), PG[group]))
    star = next(a.GetIdx() for a in combo.GetAtoms() if a.GetAtomicNum() == 0)
    carbonyl = combo.GetAtomWithIdx(star).GetNeighbors()[0].GetIdx()
    combo.AddBond(n, carbonyl, Chem.BondType.SINGLE)
    combo.RemoveAtom(star)
    out = combo.GetMol()
    Chem.SanitizeMol(out)
    # the original part must be unchanged: same atoms minus one H, plus the group's atoms
    assert out.GetNumAtoms() == mol.GetNumAtoms() - 1 + PG[group].GetNumAtoms() - 1
    return out


def protected_keys(m, backbone_names=()):
    """{group: InChIKey} for the Nα-protected forms of a validated ccd.CCDMol (empty if not possible)."""
    if not m.valid:
        return {}
    n = backbone_n(m, backbone_names)
    if n is None:
        return {}
    out = {}
    for g in PG:
        p = protect(m.mol, n, g)
        if p is not None:
            p.RemoveAllConformers()  # stereo from tags only
            out[g] = Chem.MolToInchiKey(p)
    return out


if __name__ == "__main__":
    from types import SimpleNamespace

    def ccd_like(smiles, n_name_idx):
        mol = Chem.AddHs(Chem.MolFromSmiles(smiles))
        names = [f"X{i}" for i in range(mol.GetNumAtoms())]
        names[n_name_idx] = "N"
        return SimpleNamespace(mol=mol, atom_names=names, valid=True)

    cases = [  # (amino acid, index of backbone N in SMILES, known Fmoc form, known Boc form)
        ("CC(C)(N)C(=O)O", 3, "CC(C)(NC(=O)OCC1c2ccccc2-c2ccccc21)C(=O)O", "CC(C)(C)OC(=O)NC(C)(C)C(=O)O"),  # Aib
        ("CCCC[C@H](N)C(=O)O", 5, "CCCC[C@H](NC(=O)OCC1c2ccccc2-c2ccccc21)C(=O)O", "CCCC[C@H](NC(=O)OC(C)(C)C)C(=O)O"),  # Nle
        ("O=C(O)[C@@H]1C[C@@H](O)CN1", 8, "O=C(O)[C@@H]1C[C@@H](O)CN1C(=O)OCC1c2ccccc2-c2ccccc21", None),  # Hyp (secondary N)
        ("NCCCC[C@H](N)C(=O)O", 6, "NCCCC[C@H](NC(=O)OCC1c2ccccc2-c2ccccc21)C(=O)O", None),  # Lys: only Nα, not Nε
    ]
    for smi, n_idx, fmoc, boc in cases:
        keys = protected_keys(ccd_like(smi, n_idx))
        assert keys["Fmoc"] == Chem.MolToInchiKey(Chem.MolFromSmiles(fmoc)), smi
        if boc:
            assert keys["Boc"] == Chem.MolToInchiKey(Chem.MolFromSmiles(boc)), smi
    # negative controls: a wrong site (Lys Nε) and a missing stereo centre must give different keys
    lys = protected_keys(ccd_like("NCCCC[C@H](N)C(=O)O", 6))["Fmoc"]
    assert lys != Chem.MolToInchiKey(Chem.MolFromSmiles("O=C(NCCCC[C@H](N)C(=O)O)OCC1c2ccccc2-c2ccccc21"))
    assert lys != Chem.MolToInchiKey(Chem.MolFromSmiles("NCCCCC(NC(=O)OCC1c2ccccc2-c2ccccc21)C(=O)O"))
    # ambiguous: two N named N -> refuse
    amb = ccd_like("NCC(N)C(=O)O", 0); amb.atom_names[3] = "N"
    assert protected_keys(amb) == {}
    print("protecting_groups self-test: all passed")
