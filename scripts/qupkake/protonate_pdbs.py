#!/usr/bin/env python3
"""Predict protonation sites with QupKake and write protonated PDB files.

The companion CCD-style CIF files are the authoritative chemical input.  PDB
files do not preserve bond orders, so using them to reconstruct molecules can
turn a carboxylic acid into a geminal diol.  CIF atom/bond tables are therefore
converted directly into RDKit molecules before QupKake is called.  All
predicted basic sites are written: a molecule with multiple predicted sites
therefore produces multiple ``*_protonated_site<N>.pdb`` files. Predictions
are cached in the output directory, and renamed copies are placed in its
``renamed`` subdirectory.
"""

from __future__ import annotations

import argparse
import csv
import json
import shlex
import shutil
import traceback
from pathlib import Path
from typing import Union

import pandas as pd
import networkx as nx
from rdkit import Chem
from rdkit.Chem import PandasTools


DEFAULT_INPUT = Path(
    "/home/esp/FrankenParam_Dataset/01_input_files/02_ligand_pdb_files"
)
DEFAULT_CIF_INPUT = Path(
    "/home/esp/FrankenParam_Dataset/01_input_files/01_ligand_cif_files"
)
DEFAULT_OUTPUT = Path(
    "/home/esp/FrankenParam_Dataset/01_input_files/03_protonated_pdbs_qupkake"
)


def strip_protons(mol: Chem.Mol) -> Chem.Mol:
    """Remove explicit hydrogen atoms before QupKake processing."""
    return Chem.RemoveHs(mol, updateExplicitCount=True)


def _cif_loops(path: Path, prefix: str) -> list[dict[str, str]]:
    """Read simple whitespace/quote-delimited CIF loops."""
    lines = path.read_text(encoding="utf-8").splitlines()
    rows: list[dict[str, str]] = []
    i = 0
    while i < len(lines):
        if lines[i].strip().lower() != "loop_":
            i += 1
            continue
        i += 1
        headers: list[str] = []
        while i < len(lines) and lines[i].strip().startswith(prefix):
            headers.append(lines[i].strip())
            i += 1
        if not headers:
            continue
        tokens: list[str] = []
        while i < len(lines):
            line = lines[i].strip()
            if not line or line.startswith("#"):
                i += 1
                if line.startswith("#"):
                    break
                continue
            if line.lower() == "loop_" or line.startswith("_"):
                break
            tokens.extend(shlex.split(line, comments=False, posix=True))
            i += 1
        for start in range(0, len(tokens) - len(headers) + 1, len(headers)):
            values = tokens[start : start + len(headers)]
            rows.append(dict(zip(headers, values)))
    return rows


def _float_or_none(value: str | None) -> float | None:
    if value in (None, "", "?", "."):
        return None
    return float(value)


def read_cif(path: Path) -> Chem.Mol:
    """Build an RDKit molecule from CIF atoms and bond orders."""
    atom_rows = _cif_loops(path, "_chem_comp_atom.")
    bond_rows = _cif_loops(path, "_chem_comp_bond.")
    if not atom_rows:
        raise ValueError(f"CIF contains no _chem_comp_atom loop: {path}")

    mol = Chem.RWMol()
    atom_indices: dict[str, int] = {}
    coordinates: list[tuple[float, float, float]] = []
    for row in atom_rows:
        atom_id = row.get("_chem_comp_atom.atom_id")
        symbol = row.get("_chem_comp_atom.type_symbol", "").title()
        if not atom_id or not symbol:
            continue
        atom = Chem.Atom(symbol)
        charge = row.get("_chem_comp_atom.charge", "0")
        if charge not in ("", "?", "."):
            atom.SetFormalCharge(int(float(charge)))
        atom.SetIsAromatic(
            row.get("_chem_comp_atom.pdbx_aromatic_flag", "N").upper() == "Y"
        )
        info = Chem.AtomPDBResidueInfo()
        info.SetName(atom_id[:4].ljust(4))
        info.SetResidueName(path.stem[:3].upper())
        info.SetChainId("A")
        info.SetResidueNumber(1)
        info.SetIsHeteroAtom(True)
        atom.SetMonomerInfo(info)
        atom_indices[atom_id] = mol.AddAtom(atom)

        x = _float_or_none(row.get("_chem_comp_atom.pdbx_model_Cartn_x_ideal"))
        y = _float_or_none(row.get("_chem_comp_atom.pdbx_model_Cartn_y_ideal"))
        z = _float_or_none(row.get("_chem_comp_atom.pdbx_model_Cartn_z_ideal"))
        if x is None or y is None or z is None:
            x = _float_or_none(row.get("_chem_comp_atom.model_Cartn_x"))
            y = _float_or_none(row.get("_chem_comp_atom.model_Cartn_y"))
            z = _float_or_none(row.get("_chem_comp_atom.model_Cartn_z"))
        coordinates.append((x or 0.0, y or 0.0, z or 0.0))

    bond_types = {
        "SING": Chem.BondType.SINGLE,
        "DOUB": Chem.BondType.DOUBLE,
        "TRIP": Chem.BondType.TRIPLE,
        "AROM": Chem.BondType.AROMATIC,
    }
    for row in bond_rows:
        begin = atom_indices.get(row.get("_chem_comp_bond.atom_id_1", ""))
        end = atom_indices.get(row.get("_chem_comp_bond.atom_id_2", ""))
        order = row.get("_chem_comp_bond.value_order", "SING").upper()
        if begin is not None and end is not None and order in bond_types:
            mol.AddBond(begin, end, bond_types[order])

    result = mol.GetMol()
    conformer = Chem.Conformer(result.GetNumAtoms())
    for index, (x, y, z) in enumerate(coordinates):
        conformer.SetAtomPosition(index, (x, y, z))
    result.AddConformer(conformer, assignId=True)
    Chem.SanitizeMol(result)
    return strip_protons(result)


def pdb_without_protons(path: Path) -> str:
    """Return a PDB block with hydrogen ATOM/HETATM records removed.

    Removing the records before calling RDKit is important: sanitization can
    fail on an explicitly bonded hydrogen before ``Chem.RemoveHs`` gets a
    chance to remove it.
    """
    lines = []
    with path.open() as handle:
        for line in handle:
            if line.startswith(("ATOM  ", "HETATM")):
                element = line[76:78].strip().upper()
                if element == "H":
                    continue
            lines.append(line)
    return "".join(lines)


def read_pdb(path: Path) -> Chem.Mol:
    """Read a PDB as the proton-stripped molecule used by QupKake."""
    # Parse unsanitized because the source PDB may contain explicit protons
    # attached to atoms whose valence is invalid until those protons are gone.
    mol = Chem.MolFromPDBBlock(
        pdb_without_protons(path), removeHs=False, sanitize=False
    )
    if mol is None:
        raise ValueError(f"RDKit could not read {path}")
    # Some PDBs encode tetravalent boron without its formal negative charge.
    # RDKit rejects that representation during sanitization; [B-] is the
    # chemically valid valence model for this input form.
    for atom in mol.GetAtoms():
        if atom.GetAtomicNum() == 5 and atom.GetDegree() == 4:
            atom.SetFormalCharge(-1)
    try:
        Chem.SanitizeMol(mol)
    except Chem.AtomValenceException as exc:
        raise ValueError(f"RDKit could not sanitize {path}") from exc
    mol = strip_protons(mol)
    if mol.GetNumAtoms() == 0:
        raise ValueError(f"PDB contains no atoms: {path}")
    return mol


def protonate(mol: Chem.Mol, atom_index: int) -> Chem.Mol:
    """Add one proton to a predicted basic atom and return an H-containing mol."""
    protonated = Chem.RWMol(Chem.Mol(mol))
    atom = protonated.GetAtomWithIdx(atom_index)
    total_hydrogens = atom.GetTotalNumHs()
    atom.SetNoImplicit(True)
    atom.SetFormalCharge(atom.GetFormalCharge() + 1)
    atom.SetNumExplicitHs(total_hydrogens + 1)
    protonated = protonated.GetMol()
    protonated.UpdatePropertyCache(strict=True)
    return Chem.AddHs(protonated, addCoords=True)


def deprotonate(mol: Chem.Mol, atom_indices: list[int]) -> Chem.Mol:
    """Remove one proton from each QupKake-predicted acidic site."""
    deprotonated = Chem.RWMol(Chem.Mol(mol))
    for atom_index in atom_indices:
        atom = deprotonated.GetAtomWithIdx(atom_index)
        total_hydrogens = atom.GetTotalNumHs()
        if total_hydrogens < 1:
            continue
        atom.SetNoImplicit(True)
        atom.SetNumExplicitHs(total_hydrogens - 1)
        atom.SetFormalCharge(atom.GetFormalCharge() - 1)
    result = deprotonated.GetMol()
    result.UpdatePropertyCache(strict=True)
    return result


def filter_acidic_sites(mol: Chem.Mol, candidates: list[int]) -> list[int]:
    """Keep QupKake acidic predictions matching common strong-acid groups.

    The site model can flag neutral amines or alcohols as possible acidic
    sites.  At the target pH, the intended deterministic states here are
    carboxylates, sulfonates, and protonated phosphate oxygens.
    """
    patterns = [
        Chem.MolFromSmarts("[C](=[O])[O;H1;+0]"),
        Chem.MolFromSmarts("[S](=[O])(=[O])[O;H1;+0]"),
        Chem.MolFromSmarts("[P](=[O])[O;H1;+0]"),
    ]
    allowed: set[int] = set()
    for pattern in patterns:
        for match in mol.GetSubstructMatches(pattern):
            allowed.add(match[-1])
    return sorted(set(int(i) for i in candidates) & allowed)


def filter_basic_sites(mol: Chem.Mol, candidates: list[int]) -> list[int]:
    """Reject neutral oxygen/sulfur sites unlikely to protonate at pH 7.4."""
    valid: list[int] = []
    for index in candidates:
        atom = mol.GetAtomWithIdx(int(index))
        if atom.GetSymbol() == "N":
            valid.append(int(index))
        elif atom.GetSymbol() in {"O", "S"} and atom.GetFormalCharge() < 0:
            valid.append(int(index))
    return sorted(set(valid))


def molecule_graph(mol: Chem.Mol) -> nx.Graph:
    """Create a heavy-atom molecular graph for atom-name alignment."""
    graph = nx.Graph()
    for atom in mol.GetAtoms():
        if atom.GetAtomicNum() == 1:
            continue
        graph.add_node(
            atom.GetIdx(),
            element=atom.GetSymbol(),
            degree=sum(
                neighbour.GetAtomicNum() != 1 for neighbour in atom.GetNeighbors()
            ),
            aromatic=atom.GetIsAromatic(),
        )
    for bond in mol.GetBonds():
        begin, end = bond.GetBeginAtom(), bond.GetEndAtom()
        if begin.GetAtomicNum() != 1 and end.GetAtomicNum() != 1:
            graph.add_edge(
                begin.GetIdx(), end.GetIdx(), bond_type=str(bond.GetBondType())
            )
    return graph


def align_heavy_atoms(input_mol: Chem.Mol, protonated_mol: Chem.Mol) -> dict[int, int]:
    """Return a protonated-heavy-atom-index -> input-heavy-atom-index mapping."""
    input_graph = molecule_graph(input_mol)
    protonated_graph = molecule_graph(protonated_mol)
    node_match = nx.algorithms.isomorphism.categorical_node_match(
        ["element", "degree", "aromatic"], [None, None, None]
    )
    edge_match = nx.algorithms.isomorphism.categorical_edge_match(
        "bond_type", None
    )
    matcher = nx.algorithms.isomorphism.GraphMatcher(
        protonated_graph,
        input_graph,
        node_match=node_match,
        edge_match=edge_match,
    )
    try:
        return next(matcher.isomorphisms_iter())
    except StopIteration as exc:
        raise ValueError("Could not align input and protonated heavy-atom graphs") from exc


def unique_pdb_name(candidate: str, used: set[str], suffix: str = "") -> str:
    """Make a unique four-character PDB atom name."""
    candidate = candidate.strip()
    if suffix:
        candidate = f"{candidate}{suffix}"
        stem = candidate[:-len(suffix)]
        candidate = f"{stem[: max(1, 4 - len(suffix))]}{suffix}"
    else:
        candidate = candidate[:4]
    if candidate not in used:
        used.add(candidate)
        return candidate
    for number in range(1, 1000):
        fallback = f"H{number}"[:4]
        if fallback not in used:
            used.add(fallback)
            return fallback
    raise ValueError("Unable to create unique PDB atom names")


def copy_residue_info(source: Chem.Atom, target: Chem.Atom, name: str) -> None:
    """Copy residue metadata and set an atom's PDB name."""
    source_info = source.GetPDBResidueInfo()
    if source_info is None:
        info = Chem.AtomPDBResidueInfo()
    else:
        info = Chem.AtomPDBResidueInfo()
        info.SetResidueName(source_info.GetResidueName())
        info.SetChainId(source_info.GetChainId())
        info.SetResidueNumber(source_info.GetResidueNumber())
        info.SetAltLoc(source_info.GetAltLoc())
        info.SetInsertionCode(source_info.GetInsertionCode())
        info.SetOccupancy(source_info.GetOccupancy())
        info.SetTempFactor(source_info.GetTempFactor())
        info.SetIsHeteroAtom(source_info.GetIsHeteroAtom())
    info.SetName(name.ljust(4))
    target.SetMonomerInfo(info)


def assign_pdb_atom_names(input_mol: Chem.Mol, protonated_mol: Chem.Mol) -> None:
    """Transfer heavy names and assign parent-derived wwPDB-style H names."""
    mapping = align_heavy_atoms(input_mol, protonated_mol)
    used: set[str] = set()
    heavy_names: dict[int, str] = {}

    for new_idx, input_idx in mapping.items():
        input_atom = input_mol.GetAtomWithIdx(input_idx)
        input_info = input_atom.GetPDBResidueInfo()
        original_name = input_info.GetName().strip() if input_info else ""
        original_name = original_name or f"{input_atom.GetSymbol()}{input_idx + 1}"
        name = unique_pdb_name(original_name, used)
        heavy_names[new_idx] = name
        copy_residue_info(input_atom, protonated_mol.GetAtomWithIdx(new_idx), name)

    attached_hydrogens: dict[int, list[int]] = {}
    for atom in protonated_mol.GetAtoms():
        if atom.GetAtomicNum() != 1:
            continue
        heavy_neighbours = [n for n in atom.GetNeighbors() if n.GetAtomicNum() != 1]
        if heavy_neighbours:
            attached_hydrogens.setdefault(heavy_neighbours[0].GetIdx(), []).append(
                atom.GetIdx()
            )

    for heavy_idx, hydrogen_indices in attached_hydrogens.items():
        parent = protonated_mol.GetAtomWithIdx(heavy_idx)
        heavy_name = heavy_names.get(heavy_idx, f"{parent.GetSymbol()}{heavy_idx + 1}")
        hydrogen_indices = sorted(hydrogen_indices)
        count = len(hydrogen_indices)
        hydrogen_root = f"H{heavy_name[1:]}" if len(heavy_name) > 1 else "H"
        for ordinal, hydrogen_idx in enumerate(hydrogen_indices, start=1):
            if count == 1:
                hydrogen_name = hydrogen_root
            elif parent.GetSymbol() == "C" and count == 2:
                # PDB convention reserves 2/3 for a stereospecific methylene.
                hydrogen_name = f"{hydrogen_root}{ordinal + 1}"
            else:
                # Methyls and multi-H heteroatoms use 1/2/3.
                hydrogen_name = f"{hydrogen_root}{ordinal}"
            hydrogen_name = unique_pdb_name(hydrogen_name, used)
            copy_residue_info(
                parent,
                protonated_mol.GetAtomWithIdx(hydrogen_idx),
                hydrogen_name,
            )


def write_pdb(mol: Chem.Mol, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Chem.MolToPDBFile(mol, str(path))


def rename_pdb(input_mol: Chem.Mol, source_path: Path, renamed_path: Path) -> None:
    """Write a renamed copy without modifying the original protonated PDB."""
    if renamed_path.exists():
        return
    protonated = Chem.MolFromPDBFile(str(source_path), removeHs=False, sanitize=True)
    if protonated is None:
        raise ValueError(f"RDKit could not read generated PDB {source_path}")
    assign_pdb_atom_names(input_mol, protonated)
    write_pdb(protonated, renamed_path)


def load_manifest(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open() as handle:
        return json.load(handle)


def save_manifest(path: Path, manifest: dict) -> None:
    temporary = path.with_suffix(".tmp")
    with temporary.open("w") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
    temporary.replace(path)


def save_failure_report(path: Path, failures: list[dict]) -> None:
    """Write failures from the current run as a readable JSON report."""
    with path.open("w") as handle:
        json.dump(failures, handle, indent=2)


def save_charge_report(path: Path, rows: list[dict]) -> None:
    """Write RDKit formal charges for the generated protonated molecules."""
    fieldnames = ["ligand", "input_pdb", "output_pdb", "site", "formal_charge"]
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def cache_is_valid(
    entry: dict, pdb_file: Path, output_dir: Path, cif_file: Path | None = None
) -> bool:
    """Check that cached predictions match the input and outputs exist."""
    if not entry or "outputs" not in entry:
        return False
    if "basic_sites" not in entry and "sites" not in entry:
        return False
    stat = pdb_file.stat()
    if entry.get("size") != stat.st_size or entry.get("mtime_ns") != stat.st_mtime_ns:
        return False
    if cif_file is not None:
        cif_stat = cif_file.stat()
        if entry.get("cif_mtime_ns") != cif_stat.st_mtime_ns:
            return False
    return all((output_dir / filename).exists() for filename in entry["outputs"])


def run(
    input_dir: Path,
    output_dir: Path,
    mp: Union[int, bool] = False,
    cif_dir: Path = DEFAULT_CIF_INPUT,
) -> int:
    """Process every PDB in *input_dir* and return the number of outputs."""
    pdb_files = sorted(
        path for path in input_dir.iterdir()
        if path.is_file() and path.suffix.lower() == ".pdb"
    )
    if not pdb_files:
        raise FileNotFoundError(f"No PDB files found in {input_dir}")

    output_dir.mkdir(parents=True, exist_ok=True)
    renamed_dir = output_dir / "renamed"
    manifest_path = output_dir / ".qupkake_predictions.json"
    failure_report_path = output_dir / "qupkake_failures.json"
    charge_report_path = output_dir / "qupkake_charges.csv"
    failures: list[dict] = []

    def persist_failure_report() -> None:
        """Persist the current failures so a later crash cannot lose them."""
        try:
            save_failure_report(failure_report_path, failures)
        except Exception as exc:
            # Do not call record_failure here: a broken report path would
            # otherwise recurse forever while trying to report itself.
            print(
                f"FAILED [save_failure_report] {failure_report_path}: "
                f"{type(exc).__name__}: {exc}"
            )

    def record_failure(pdb_file: Path | None, stage: str, exc: Exception) -> None:
        failures.append(
            {
                "file": str(pdb_file) if pdb_file is not None else None,
                "stage": stage,
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
            }
        )
        location = pdb_file.name if pdb_file is not None else "batch"
        print(f"FAILED [{stage}] {location}: {exc}")
        persist_failure_report()

    # Start a fresh run report rather than leaving failures from an older run
    # visible while this run is in progress.
    persist_failure_report()

    try:
        manifest = load_manifest(manifest_path)
    except Exception as exc:
        record_failure(None, "load_manifest", exc)
        manifest = {}
    records = []
    molecules: dict[str, Chem.Mol] = {}
    pending_files = []
    site_predictions: dict[str, dict[str, list[int]]] = {}
    processable_files = []
    charge_rows: list[dict] = []
    for pdb_file in pdb_files:
        name = pdb_file.stem
        cif_file = cif_dir / f"{name}.cif"
        try:
            if cif_file.exists():
                mol = read_cif(cif_file)
            else:
                raise FileNotFoundError(f"Missing authoritative CIF: {cif_file}")
        except Exception as exc:
            record_failure(pdb_file, "read_cif", exc)
            continue
        molecules[name] = mol
        processable_files.append(pdb_file)
        try:
            entry = manifest.get(str(pdb_file), {})
            if cache_is_valid(entry, pdb_file, output_dir, cif_file):
                site_predictions[name] = {
                    "basic": [int(i) for i in entry.get("basic_sites", entry.get("sites", []))],
                    "acidic": [int(i) for i in entry.get("acidic_sites", [])],
                }
                print(f"Skipping QupKake for {pdb_file.name}: cached output exists")
            else:
                pending_files.append(pdb_file)
                records.append({"name": name, "ROMol": mol})
        except Exception as exc:
            record_failure(pdb_file, "cache_check", exc)

    if pending_files:
        # Process one ligand per QupKake dataset.  MolDataset can drop a row
        # during xTB/featurization, and a batch-level exception otherwise
        # makes every unrelated ligand look failed.  The cost is extra model
        # setup, but each ligand now has an independent failure boundary.
        try:
            from qupkake.mol_dataset import MolDataset
            from qupkake.predict import load_models, predict_sites
        except Exception as exc:
            for pdb_file in pending_files:
                record_failure(pdb_file, "qupkake_import", exc)
        else:
            try:
                # load_models returns (protonation, deprotonation, pKa).
                protonation_model, deprotonation_model, _ = load_models()
            except Exception as exc:
                for pdb_file in pending_files:
                    record_failure(pdb_file, "qupkake_load_models", exc)
            else:
                root = output_dir
                raw = root / "raw"
                source_sdf_dir = root / "source_sdf"
                raw.mkdir(parents=True, exist_ok=True)
                source_sdf_dir.mkdir(parents=True, exist_ok=True)
                records_by_name = {record["name"]: record for record in records}

                for pdb_file in pending_files:
                    name = pdb_file.stem
                    sdf_name = f"{name}.sdf"
                    sdf_path = raw / sdf_name
                    try:
                        PandasTools.WriteSDF(
                            pd.DataFrame([records_by_name[name]]),
                            str(sdf_path),
                            molColName="ROMol",
                            idName="name",
                        )
                        # QupKake rewrites raw_paths[0] after processing. Keep
                        # an untouched copy so failed featurization cannot
                        # make the generated input SDF appear empty/corrupt.
                        shutil.copy2(sdf_path, source_sdf_dir / sdf_name)
                        dataset = MolDataset(
                            root=str(root),
                            filename=sdf_name,
                            tautomerize=False,
                            name_col="name",
                            mol_col="ROMol",
                            mp=mp,
                        )
                        dataset_names = [str(item) for item in dataset.data["name"]]
                        if name not in dataset_names:
                            raise RuntimeError(
                                "QupKake dropped this molecule during xTB/"
                                "featurization; inspect QupKake's raw/log files "
                                f"under {root}"
                            )
                        basic_predictions = predict_sites(dataset, protonation_model)
                        acidic_predictions = predict_sites(dataset, deprotonation_model)
                        if len(basic_predictions) != 1 or len(acidic_predictions) != 1:
                            raise RuntimeError(
                                "QupKake returned an unexpected number of predictions "
                                f"for one-molecule dataset"
                            )
                        site_predictions[name] = {
                            "basic": [int(i) for i in basic_predictions[0]],
                            "acidic": [int(i) for i in acidic_predictions[0]],
                        }
                    except Exception as exc:
                        record_failure(pdb_file, "qupkake_prediction", exc)

    written = 0
    for pdb_file in processable_files:
        if pdb_file.stem not in site_predictions:
            continue
        mol = molecules[pdb_file.stem]
        try:
            predictions = site_predictions[pdb_file.stem]
            acidic_indices = filter_acidic_sites(mol, predictions["acidic"])
            valid_indices = [
                int(i)
                for i in filter_basic_sites(mol, predictions["basic"])
                if 0 <= int(i) < mol.GetNumAtoms() and int(i) not in acidic_indices
            ]
            base_mol = deprotonate(mol, acidic_indices)
            if not valid_indices:
                valid_indices = [-1]
            output_charges: dict[str, int] = {}
            for atom_index in valid_indices:
                if atom_index < 0:
                    output = output_dir / f"{pdb_file.stem}_deprotonated.pdb"
                    protonated_mol = Chem.AddHs(Chem.Mol(base_mol), addCoords=True)
                else:
                    atom_symbol = mol.GetAtomWithIdx(atom_index).GetSymbol()
                    output = output_dir / (
                        f"{pdb_file.stem}_protonated_site{atom_index}_{atom_symbol}.pdb"
                    )
                    protonated_mol = protonate(base_mol, atom_index)
                formal_charge = int(Chem.GetFormalCharge(protonated_mol))
                output_charges[output.name] = formal_charge
                if not output.exists():
                    write_pdb(protonated_mol, output)
                    written += 1
                charge_rows.append(
                    {
                        "ligand": pdb_file.stem,
                        "input_pdb": str(pdb_file),
                        "output_pdb": str(output),
                        "site": atom_index,
                        "formal_charge": formal_charge,
                    }
                )
            stat = pdb_file.stat()
            manifest[str(pdb_file)] = {
                "mtime_ns": stat.st_mtime_ns,
                "cif_mtime_ns": (cif_dir / f"{pdb_file.stem}.cif").stat().st_mtime_ns,
                "outputs": [
                    (
                        f"{pdb_file.stem}_deprotonated.pdb"
                        if atom_index < 0
                        else f"{pdb_file.stem}_protonated_site{atom_index}_"
                        f"{mol.GetAtomWithIdx(atom_index).GetSymbol()}.pdb"
                    )
                    for atom_index in valid_indices
                ],
                "size": stat.st_size,
                "basic_sites": [i for i in valid_indices if i >= 0],
                "acidic_sites": acidic_indices,
                "charges": output_charges,
            }
        except Exception as exc:
            record_failure(pdb_file, "protonate_or_write", exc)
    try:
        save_manifest(manifest_path, manifest)
    except Exception as exc:
        record_failure(None, "save_manifest", exc)

    try:
        save_charge_report(charge_report_path, charge_rows)
    except Exception as exc:
        record_failure(None, "save_charge_report", exc)

    renamed = 0
    for pdb_file in processable_files:
        try:
            for source_name in manifest.get(str(pdb_file), {}).get("outputs", []):
                source = output_dir / source_name
                destination = renamed_dir / source.name
                if not destination.exists():
                    rename_pdb(molecules[pdb_file.stem], source, destination)
                    renamed += 1
        except Exception as exc:
            record_failure(pdb_file, "rename_output", exc)

    try:
        save_failure_report(failure_report_path, failures)
    except Exception as exc:
        print(f"FAILED [save_failure_report] {failure_report_path}: {exc}")

    print(f"Wrote {written} new protonated PDB file(s) to {output_dir}")
    print(f"Wrote {renamed} new renamed PDB file(s) to {renamed_dir}")
    print(f"Wrote RDKit formal charges to {charge_report_path}")
    print(f"Failure report: {failure_report_path} ({len(failures)} failure(s))")
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input_dir", nargs="?", type=Path, default=DEFAULT_INPUT,
        help="Directory containing input PDB files.",
    )
    parser.add_argument(
        "-o", "--output-dir", type=Path, default=None,
        help=f"Output directory (default: {DEFAULT_OUTPUT}).",
    )
    parser.add_argument(
        "--cif-dir", type=Path, default=DEFAULT_CIF_INPUT,
        help=f"Directory containing authoritative CIF files (default: {DEFAULT_CIF_INPUT}).",
    )
    parser.add_argument(
        "-mp", "--multiprocessing", nargs="?", const=True, type=int, default=False,
        metavar="N", help="Use N worker processes while QupKake prepares molecules.",
    )
    args = parser.parse_args()
    output_dir = args.output_dir or DEFAULT_OUTPUT
    run(args.input_dir, output_dir, args.multiprocessing, args.cif_dir)


if __name__ == "__main__":
    main()
