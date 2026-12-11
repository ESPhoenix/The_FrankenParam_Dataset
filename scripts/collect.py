#!/usr/bin/env python
"""
Collect finished drFrankenstein runs into a slim, web-ready tree.

For each <CODE>_FrankenParams.tar.zst the archive is streamed once (no full extraction) and only
  drFrankenstein.yaml                         -> metadata for the index (read, never recalculated)
  07_final_creation/<CODE>.{frcmod,lib,mol2}  -> downloadable parameters (+ a zip of the three)
  08_Parameterisation_Report/                 -> the HTML report
are kept. The report is then slimmed without changing what it shows:
  1. the plotly.js bundle inlined in every torsion / charge HTML (~4.8 MB each) is replaced by a
     <script src> to the matching plotly CDN build (the main report already loads plotly that way)
  2. PNG  -> WebP (quality 85); references and the report's PNG click-to-enlarge code updated
  3. GIF  -> H.264 MP4 (looping, muted, autoplay <video>)
  4. the two theme JPGs are stored once in <out>/_shared/ instead of once per report

Output layout:
  <out>/compounds/<chemistry>/<backbone>/<size>/<CODE>/
        params/<CODE>.frcmod|lib|mol2, <CODE>_FrankenParams.zip, report/index.html, meta.json
  <out>/_shared/Lightning.jpg, Gothic_Cobble.jpg
  <out>/index.json        one entry per collected compound
  <out>/collect_log.tsv   status / size before & after per compound

Resumable: compounds with a .done marker are skipped.

Usage:
  python scripts/collect.py --src /mnt/scratch/FrankenParam_finished --out ~/FrankenParam_web \
         [--sample 100 --seed 1] [--jobs 8] [--ffmpeg /path/to/ffmpeg]
"""
import argparse
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import yaml
from PIL import Image

REPORT = "08_Parameterisation_Report"
FINAL = "07_final_creation"
THEME_JPGS = ("Lightning.jpg", "Gothic_Cobble.jpg")
PARAM_EXTS = ("frcmod", "lib", "mol2")

PLOTLY_INLINE = re.compile(r"<script[^>]*>\s*/\*\*\s*\*\s*plotly\.js v([\d.]+).*?</script>", re.S)
IMG_GIF = re.compile(r"<img\b([^>]*?)\bsrc=\"([^\"]+?)\.gif\"([^>]*)>", re.S)


# --------------------------------------------------------------------------- discovery
def find_archives(src: Path):
    out = []
    for root, _dirs, files in os.walk(src):
        out += [Path(root) / f for f in files if f.endswith("_FrankenParams.tar.zst")]
    return sorted(out)


def taxonomy(archive: Path, src: Path):
    rel = archive.relative_to(src).parts[:-1]  # chemistry/backbone/size/batch
    return dict(zip(("chemistry", "backbone", "size", "batch"), rel))


# --------------------------------------------------------------------------- extraction
def stream_extract(archive: Path, code: str, dest: Path, shared: Path):
    """Pull only the members we need out of the archive; stop reading once everything is seen."""
    got_yaml, got_params, report_files = False, set(), 0
    report_left = final_left = False
    in_report = in_final = False

    proc = subprocess.Popen(["zstd", "-dcq", str(archive)], stdout=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
            for m in tar:
                parts = m.name.split("/")
                try:
                    rel = "/".join(parts[parts.index(f"{code}_FrankenParams") + 1:])
                except ValueError:
                    continue
                now_report, now_final = rel.startswith(REPORT + "/"), rel.startswith(FINAL + "/")
                report_left |= in_report and not now_report
                final_left |= in_final and not now_final
                in_report, in_final = now_report, now_final

                if m.isfile():
                    target = None
                    if rel == "drFrankenstein.yaml":
                        target, got_yaml = dest / "drFrankenstein.yaml", True
                    elif now_final and rel.count("/") == 1 and rel.rsplit(".", 1)[-1] in PARAM_EXTS:
                        # usually <CODE>.ext, but 5-char codes use the 3-char residue name (A1H45 -> A1H.*)
                        target = dest / "params" / Path(rel).name
                        got_params.add(rel)
                    elif now_report:
                        sub = rel[len(REPORT) + 1:]
                        if Path(sub).name in THEME_JPGS:
                            if not (shared / Path(sub).name).exists():
                                target = shared / Path(sub).name
                        else:
                            target = dest / "report" / sub
                            report_files += 1
                    if target is not None:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with tar.extractfile(m) as fh, open(target, "wb") as out:
                            shutil.copyfileobj(fh, out)

                if got_yaml and report_left and final_left:
                    break  # everything we need has gone past
    finally:
        proc.kill()
        proc.wait()
    return got_yaml, report_files, {Path(p).name for p in got_params}


# --------------------------------------------------------------------------- slimming
def slim_report(report: Path, shared: Path, ffmpeg: str):
    # PNG -> WebP
    for png in report.rglob("*.png"):
        with Image.open(png) as im:
            im.save(png.with_suffix(".webp"), "WEBP", quality=85, method=4)
        png.unlink()
    # GIF -> MP4 (dimensions must be even for yuv420p)
    for gif in report.rglob("*.gif"):
        mp4 = gif.with_suffix(".mp4")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(gif), "-movflags", "+faststart",
                        "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                        "-c:v", "libx264", "-crf", "28", "-preset", "slow", str(mp4)], check=True)
        gif.unlink()

    shared_rel = os.path.relpath(shared, report).replace(os.sep, "/")
    for html in report.rglob("*.html"):
        t = html.read_text(errors="ignore")
        new = PLOTLY_INLINE.sub(
            lambda m: f'<script src="https://cdn.plot.ly/plotly-{m.group(1)}.min.js" charset="utf-8"></script>', t)
        new = re.sub(r"(Images/[^\"'\s)]+?)\.png\b", r"\1.webp", new)
        new = IMG_GIF.sub(
            lambda m: f'<video{m.group(1)}src="{m.group(2)}.mp4"{m.group(3).replace("alt=", "aria-label=")} '
                      f'autoplay loop muted playsinline style="max-width:100%;height:auto"></video>', new)
        # the report's click-to-enlarge only recognises .png
        new = new.replace(r"/\.png(?:$|[?#])/i", r"/\.(?:png|webp)(?:$|[?#])/i")
        if html.name == "drFrankenstein_report.html":
            for jpg in THEME_JPGS:
                new = new.replace(f"Images/{jpg}", f"{shared_rel}/{jpg}")
        if new != t:
            html.write_text(new)
    (report / "drFrankenstein_report.html").rename(report / "index.html")


# --------------------------------------------------------------------------- metadata
def mol2_counts(mol2: Path):
    lines = mol2.read_text().splitlines()
    i = lines.index("@<TRIPOS>MOLECULE")
    return int(lines[i + 2].split()[0])


def metadata(dest: Path, code: str, tax: dict, params: set):
    cfg = yaml.safe_load((dest / "drFrankenstein.yaml").read_text())
    rt = cfg.get("runtimeInfo") or {}
    stitch = rt.get("madeByStitching") or {}
    mol = cfg.get("moleculeInfo") or {}
    fit = stitch.get("finalFitScores") or {}
    have = {p.rsplit(".", 1)[-1] for p in params}
    missing = [e for e in PARAM_EXTS if e not in have]
    residue = sorted({p.rsplit(".", 1)[0] for p in params})
    return {
        "id": code,
        **tax,
        "path": f"compounds/{tax['chemistry']}/{tax['backbone']}/{tax['size']}/{code}",
        "residueName": residue[0] if len(residue) == 1 else (residue or None),
        "status": "complete" if not missing else "incomplete",
        "missing": missing,
        "charge": mol.get("charge"),
        "multiplicity": mol.get("multiplicity"),
        "nAtoms": mol2_counts(next((dest / "params").glob("*.mol2"))) if "mol2" not in missing else None,
        "forceField": (cfg.get("parameterFittingInfo") or {}).get("forceField"),
        "chargeProtocol": (cfg.get("chargeFittingInfo") or {}).get("chargeFittingProtocol"),
        "nConformers": (rt.get("madeByConformers") or {}).get("nConformersGenerated"),
        "nRotatableBonds": (rt.get("madeByTwisting") or {}).get("nRotatableBonds"),
        "nTorsionsFitted": len(fit),
        "nTorsionsConverged": len(stitch.get("convergedTags") or []),
        "wallHours": round(sum((v or {}).get("executionTime", 0) for v in (rt.get("timeInfo") or {}).values()) / 3600, 2),
    }


def dir_size(p: Path):
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


# --------------------------------------------------------------------------- worker
def collect_one(archive: str, src: str, out: str, ffmpeg: str):
    archive, src, out = Path(archive), Path(src), Path(out)
    code = archive.name.replace("_FrankenParams.tar.zst", "")
    tax = taxonomy(archive, src)
    dest = out / "compounds" / tax["chemistry"] / tax["backbone"] / tax["size"] / code
    if (dest / ".done").exists():
        return json.loads((dest / "meta.json").read_text()), "skipped", 0, 0
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    shared = out / "_shared"
    shared.mkdir(exist_ok=True)

    t0 = time.time()
    got_yaml, n_report, params = stream_extract(archive, code, dest, shared)
    if not got_yaml or not n_report:
        raise RuntimeError(f"missing {'yaml' if not got_yaml else REPORT}")
    before = dir_size(dest)
    slim_report(dest / "report", shared, ffmpeg)

    meta = metadata(dest, code, tax, params)
    (dest / "drFrankenstein.yaml").unlink()
    zip_path = dest / f"{code}_FrankenParams.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted((dest / "params").glob("*")):
            zf.write(f, f"{code}/{f.name}")
    meta["files"] = [{"name": f.name, "bytes": f.stat().st_size} for f in sorted((dest / "params").glob("*"))]
    meta["seconds"] = round(time.time() - t0, 1)
    (dest / "meta.json").write_text(json.dumps(meta, indent=1))
    (dest / ".done").touch()
    return meta, "ok", before, dir_size(dest)


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--sample", type=int, help="random subset size (default: all)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    a = ap.parse_args()

    a.out.mkdir(parents=True, exist_ok=True)
    archives = find_archives(a.src)
    print(f"{len(archives)} archives under {a.src}")
    if a.sample:
        archives = sorted(random.Random(a.seed).sample(archives, min(a.sample, len(archives))))
    (a.out / "selection.txt").write_text("".join(f"{p}\n" for p in archives))

    log = open(a.out / "collect_log.tsv", "a")
    if log.tell() == 0:
        log.write("archive\tstatus\tbytes_raw\tbytes_slim\tdetail\n")
    done = 0
    with ProcessPoolExecutor(a.jobs) as pool:
        futs = {pool.submit(collect_one, str(p), str(a.src), str(a.out), a.ffmpeg): p for p in archives}
        for fut in as_completed(futs):
            p = futs[fut]
            done += 1
            try:
                meta, status, b0, b1 = fut.result()
                detail = meta["status"] + (f" missing={','.join(meta['missing'])}" if meta["missing"] else "")
                if status == "ok":
                    log.write(f"{p}\tok\t{b0}\t{b1}\t{detail}\n")
                print(f"[{done}/{len(archives)}] {status:7s} {meta['id']:5s} {b0/1e6:7.1f} -> {b1/1e6:5.1f} MB  {detail}")
            except Exception as e:  # noqa: BLE001
                log.write(f"{p}\tFAIL\t\t\t{e}\n")
                print(f"[{done}/{len(archives)}] FAIL    {p.name}: {e}", file=sys.stderr)
            log.flush()

    index = [json.loads(m.read_text()) for m in sorted((a.out / "compounds").rglob("meta.json"))]
    (a.out / "index.json").write_text(json.dumps(index, indent=1))
    print(f"index.json: {len(index)} compounds "
          f"({sum(m['status'] == 'complete' for m in index)} complete); total {dir_size(a.out)/1e9:.2f} GB")


if __name__ == "__main__":
    main()
