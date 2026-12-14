"""
Side-chain functional groups by SMARTS pattern matching on the CCD-deposited structure.

This only looks for substructures in the deposited molecule (built and checked in ccd.py); no
properties are calculated. A match only counts if it involves at least one atom that is not
part of the peptide backbone: the pattern's first ("anchor") atom must lie outside the backbone.
So an amino acid's own backbone amine and carboxylic acid are not reported as side-chain groups,
and neither is a backbone N that happens to sit in a ring (Pro) or carry a methyl group.

Run `python scripts/functional_groups.py` to run the self-test on molecules whose groups are known.
"""
from rdkit import Chem

# (name, SMARTS). Explicit hydrogens are present (the CCD lists them), so H counts in SMARTS are exact.
GROUPS = [
    # nitrogen
    ("Primary amine", "[NX3;H2;!$(N[#6]=[#7,#8,#16]);!$(N-a);!$(N-[#7,#8])]"),
    ("Secondary amine", "[NX3;H1;!$(N[#6]=[#7,#8,#16]);!$(N-a);!$(N-[#7,#8]);!$(N-[SX4])]([#6])[#6]"),
    ("Tertiary amine", "[NX3;H0;!$(N[#6]=[#7,#8,#16]);!$(N-a);!$(N-[#7,#8]);!$(N-[SX4])]([#6])([#6])[#6]"),
    ("Ammonium", "[NX4+]"),
    ("Aniline / aryl amine", "[NX3;+0;!$(N[#6]=[#7,#8,#16])]-a"),
    ("Amide", "[NX3][CX3](=[OX1])[#6]"),
    ("Carbamate", "[NX3][CX3](=[OX1])[OX2]"),
    ("Urea", "[NX3][CX3](=[OX1])[NX3]"),
    ("Guanidine / guanidinium", "[NX3][CX3](=[NX2,NX3+])[NX3]"),
    ("Amidine", "[NX3;!$(NC(=N)N)][CX3;!$(C(N)(N)=N)](=[NX2,NX3+])[#6]"),
    ("Imine", "[CX3;!$(C(N)=N);!$(C(=N)N)]=[NX2;!$(N-[OX2])][#6,#1]"),
    ("Oxime", "[CX3]=[NX2][OX2]"),
    ("Hydrazine / hydrazide", "[NX3][NX3]"),
    ("Hydroxylamine", "[NX3;!$(N=*)][OX2H]"),
    ("Azide", "[NX2]=[NX2+]=[NX1-]"),
    ("Azo", "[#6][NX2]=[NX2][#6]"),
    ("Diazirine", "[#6]1[NX2]=[NX2]1"),
    ("Nitro", "[NX3+](=O)[O-]"),
    ("Nitrile", "[CX2]#[NX1]"),
    ("Isothiocyanate / thiourea", "[NX2]=C=S"),
    # oxygen
    ("Carboxylic acid / carboxylate", "[CX3](=[OX1])[OX2H1,OX1-]"),
    ("Ester", "[#6][CX3](=[OX1])[OX2][#6]"),
    ("Alcohol", "[OX2H][CX4]"),
    ("Phenol", "[OX2H]c"),
    ("Enol / hemiacetal-like OH", "[OX2H][CX3]=[CX3]"),
    ("Ether", "[OX2;!$(O[#6]=[#8,#7,#16]);!$(O-[!#6;!#1])]([#6])[#6]"),
    ("Aldehyde", "[CX3H1](=[OX1])[#6]"),
    ("Ketone", "[#6][CX3](=[OX1])[#6]"),
    ("Epoxide", "C1OC1"),
    ("Peroxide", "[OX2][OX2]"),
    # sulfur / selenium / phosphorus / boron
    ("Thiol", "[SX2H]"),
    ("Thioether", "[SX2;!$(S-[SX2])]([#6])[#6]"),
    ("Disulfide", "[SX2][SX2]"),
    ("Thioester", "[#6][CX3](=[OX1])[SX2]"),
    ("Sulfoxide", "[SX3](=[OX1])([#6])[#6]"),
    ("Sulfone", "[SX4](=[OX1])(=[OX1])([#6])[#6]"),
    ("Sulfonamide", "[SX4](=[OX1])(=[OX1])[NX3]"),
    ("Sulfonic acid / sulfonate", "[SX4](=[OX1])(=[OX1])([#6])[OX2H1,OX1-]"),
    ("Sulfate ester", "[OX2]([#6])[SX4](=[OX1])(=[OX1])[OX2,OX1-]"),
    ("Selenium", "[Se]"),
    ("Phosphate / phosphonate", "[PX4](=[OX1])([OX2,OX1-])[OX2,OX1-]"),
    ("Boronic acid / ester", "[BX3]([OX2])[OX2]"),
    # carbon frameworks
    ("Alkene", "[CX3;!a]=[CX3;!a]"),
    ("Alkyne", "[CX2]#[CX2]"),
    ("Benzene ring", "c1ccccc1"),
    ("Indole", "c1ccc2c(c1)cc[nX3]2"),
    ("Imidazole", "c1c[nX3]c[nX2]1"),
    ("Pyridine", "[nX2]1ccccc1"),
    ("Five-membered heteroaromatic ring", "[a;r5;!#6]"),
    ("Heteroaromatic ring", "[a;!#6]"),
    ("Small carbocycle (3-4)", "[C;$(C1CC1),$(C1CCC1)]"),
    ("Aziridine / azetidine ring", "[C;$(C1CN1),$(C1CCN1),$(C1CNC1)]"),
    ("Trifluoromethyl", "C(F)(F)F"),
    # halogens
    ("Fluoro", "[F]"),
    ("Chloro", "[Cl]"),
    ("Bromo", "[Br]"),
    ("Iodo", "[I]"),
    # elements outside C/H/N/O/S/P/halogens
    ("Metal / metalloid", "[!#1;!#5;!#6;!#7;!#8;!#9;!#14;!#15;!#16;!#17;!#34;!#35;!#53]"),
    ("Silicon", "[Si]"),
]
PATTERNS = []
for name, smarts in GROUPS:
    patt = Chem.MolFromSmarts(smarts)
    if patt is None:
        raise ValueError(f"bad SMARTS for {name}: {smarts}")
    PATTERNS.append((name, patt))

# backbone N-alkylation is reported separately: the N is backbone, but the alkyl carbon is not
N_METHYL = Chem.MolFromSmarts("[NX3;H0,H1]-[CH3]")


def backbone_mask(mol, core_names, atom_names):
    """Backbone = named core atoms (N, CA, C, ...) plus the O/H/leaving atoms hanging off them."""
    core = {i for i, n in enumerate(atom_names) if n in core_names}
    mask = set(core)
    for i in core:
        a = mol.GetAtomWithIdx(i)
        if a.GetSymbol() in ("C", "N"):
            for nb in a.GetNeighbors():
                if nb.GetSymbol() in ("O", "H"):
                    mask.add(nb.GetIdx())
                    mask.update(h.GetIdx() for h in nb.GetNeighbors() if h.GetSymbol() == "H")
    return mask


def find(mol, backbone=frozenset()):
    """Return the sorted side-chain functional group names present in `mol` (explicit H)."""
    found = []
    for name, patt in PATTERNS:
        for match in mol.GetSubstructMatches(patt):
            if match[0] not in backbone:
                found.append(name)
                break
    if backbone:
        for n_idx, c_idx in mol.GetSubstructMatches(N_METHYL):
            if n_idx in backbone and c_idx not in backbone:
                found.append("Backbone N-methylation")
                break
    return sorted(set(found))


# --------------------------------------------------------------------------- self-test
ALPHA_BACKBONE = Chem.MolFromSmarts("[NX3,NX4+]-[CX4]-[CX3](=O)[OX2H1,OX1-]")

TESTS = {
    # name: (SMILES of free amino acid, expected side-chain groups)
    "Gly": ("NCC(=O)O", []),
    "Ala": ("N[C@@H](C)C(=O)O", []),
    "Aib": ("NC(C)(C)C(=O)O", []),
    "Ser": ("N[C@@H](CO)C(=O)O", ["Alcohol"]),
    "Cys": ("N[C@@H](CS)C(=O)O", ["Thiol"]),
    "Met": ("N[C@@H](CCSC)C(=O)O", ["Thioether"]),
    "SeMet": ("N[C@@H](CC[Se]C)C(=O)O", ["Selenium"]),
    "Asp": ("N[C@@H](CC(=O)O)C(=O)O", ["Carboxylic acid / carboxylate"]),
    "Asn": ("N[C@@H](CC(N)=O)C(=O)O", ["Amide"]),
    "Lys": ("NCCCC[C@H](N)C(=O)O", ["Primary amine"]),
    "Arg": ("NC(=N)NCCC[C@H](N)C(=O)O", ["Guanidine / guanidinium"]),
    "Citrulline": ("NC(=O)NCCC[C@H](N)C(=O)O", ["Urea"]),
    "Phe": ("N[C@@H](Cc1ccccc1)C(=O)O", ["Benzene ring"]),
    "Tyr": ("N[C@@H](Cc1ccc(O)cc1)C(=O)O", ["Benzene ring", "Phenol"]),
    "Trp": ("N[C@@H](Cc1c[nH]c2ccccc12)C(=O)O",
            ["Benzene ring", "Five-membered heteroaromatic ring", "Heteroaromatic ring", "Indole"]),
    "His": ("N[C@@H](Cc1c[nH]cn1)C(=O)O",
            ["Five-membered heteroaromatic ring", "Heteroaromatic ring", "Imidazole"]),
    "Pro": ("N1CCC[C@H]1C(=O)O", []),
    "Hyp": ("N1C[C@H](O)C[C@H]1C(=O)O", ["Alcohol"]),
    "4F-Phe": ("N[C@@H](Cc1ccc(F)cc1)C(=O)O", ["Benzene ring", "Fluoro"]),
    "pAzF": ("N[C@@H](Cc1ccc(N=[N+]=[N-])cc1)C(=O)O", ["Azide", "Benzene ring"]),
    "3-nitro-Tyr": ("N[C@@H](Cc1ccc(O)c([N+](=O)[O-])c1)C(=O)O", ["Benzene ring", "Nitro", "Phenol"]),
    "pSer": ("N[C@@H](COP(=O)(O)O)C(=O)O", ["Phosphate / phosphonate"]),
    "sTyr": ("N[C@@H](Cc1ccc(OS(=O)(=O)O)cc1)C(=O)O", ["Benzene ring", "Sulfate ester"]),
    "PrK": ("C#CCOC(=O)NCCCC[C@H](N)C(=O)O", ["Alkyne", "Carbamate"]),
    "DiAzK-like": ("CC1(CCC(=O)NCCCC[C@H](N)C(=O)O)N=N1", ["Amide", "Diazirine"]),
    "allylGly": ("N[C@@H](CC=C)C(=O)O", ["Alkene"]),
    "pAcF": ("N[C@@H](Cc1ccc(C(C)=O)cc1)C(=O)O", ["Benzene ring", "Ketone"]),
    "N-Me-Ala": ("CN[C@@H](C)C(=O)O", ["Backbone N-methylation"]),
    "Cystine half (disulfide)": ("N[C@@H](CSSC)C(=O)O", ["Disulfide"]),
    "Methionine sulfoxide": ("N[C@@H](CCS(C)=O)C(=O)O", ["Sulfoxide"]),
    "Cyclopropyl-Gly": ("N[C@@H](C1CC1)C(=O)O", ["Small carbocycle (3-4)"]),
    "Azetidine-2-carboxylic acid (02A)": ("N1CC[C@H]1C(=O)O", ["Aziridine / azetidine ring"]),
    "N-Me-Lys side chain": ("CNCCCC[C@H](N)C(=O)O", ["Secondary amine"]),
    "Trimethyl-Lys": ("C[N+](C)(C)CCCC[C@H](N)C(=O)O", ["Ammonium"]),
    "Ornithine (charged)": ("[NH3+]CCC[C@H](N)C(=O)O", ["Ammonium"]),
    "O-methyl-Tyr": ("N[C@@H](Cc1ccc(OC)cc1)C(=O)O", ["Benzene ring", "Ether"]),
    "Glu methyl ester": ("N[C@@H](CCC(=O)OC)C(=O)O", ["Ester"]),
    "Pyridylalanine": ("N[C@@H](Cc1ccncc1)C(=O)O", ["Heteroaromatic ring", "Pyridine"]),
    "Boronophenylalanine": ("N[C@@H](Cc1ccc(B(O)O)cc1)C(=O)O", ["Benzene ring", "Boronic acid / ester"]),
}


def _selftest():
    failures = 0
    for name, (smi, expected) in TESTS.items():
        mol = Chem.AddHs(Chem.MolFromSmiles(smi))
        hits = mol.GetSubstructMatches(ALPHA_BACKBONE)
        assert hits, f"{name}: test molecule has no alpha backbone"
        n, ca, c, o1, o2 = hits[0]
        core = {n, ca, c}
        names = [str(i) for i in range(mol.GetNumAtoms())]
        mask = backbone_mask(mol, {str(i) for i in core}, names)
        got = find(mol, mask)
        status = "ok " if got == sorted(expected) else "FAIL"
        failures += status == "FAIL"
        if status == "FAIL":
            print(f"{status} {name:28s} got {got}\n{'':33s}expected {sorted(expected)}")
    print(f"{len(TESTS) - failures}/{len(TESTS)} self-tests passed")
    return failures


if __name__ == "__main__":
    raise SystemExit(_selftest())
