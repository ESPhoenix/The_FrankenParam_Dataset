#!/usr/bin/env python3
"""Shrink RDKit structure SVGs without changing what they draw.

RDKit writes every bond as its own <path> with a long inline style, plus class names and a header
comment the site never uses. This rewrites a drawing as:
  * repeated styles -> one <style> block with short class names;
  * consecutive stroke-only paths (fill:none) with the same style -> one path (same pixels: opaque
    strokes, no fill);
  * path data with redundant spaces/commas removed (numbers untouched);
  * no RDKit class names, header comment, or unused namespaces.

verify(original, optimised) expands the result again and checks that every path's geometry and
resolved style, in paint order, match the original. --check runs that over a folder.

  python optimise_svg.py public/data/structures            # optimise in place (idempotent)
  python optimise_svg.py public/data/structures --check    # verify only against build_data/structures_raw
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

PATH_RE = re.compile(r"<path\b([^>]*?)/>", re.S)
ATTR_RE = re.compile(r"""(\w[\w:-]*)=(?:'([^']*)'|"([^"]*)")""")
SVG_RE = re.compile(r"<svg\b([^>]*)>", re.S)


def _attrs(s):
    return {m.group(1): m.group(2) if m.group(2) is not None else m.group(3) for m in ATTR_RE.finditer(s)}


def _style(s):
    """Canonical style: declarations in order, no empty ones, no trailing ';'."""
    return ";".join(d.strip() for d in s.split(";") if d.strip())


def _compact_d(d):
    d = re.sub(r"\s*,\s*", " ", d.strip())
    d = re.sub(r"\s*([MLQCZHVAmlqczhva])\s*", r"\1", d)
    return re.sub(r"\s+", " ", d)


def _tokens(d):
    """Path data as (command, numbers) pairs: the geometry, independent of spacing."""
    return re.findall(r"([A-Za-z])|(-?\d*\.?\d+(?:e-?\d+)?)", d)


def parse(svg):
    """(svg attributes, [(d, style)]) of an SVG made only of <path> elements."""
    m = SVG_RE.search(svg)
    if not m:
        raise ValueError("no <svg> element")
    classes = dict(re.findall(r"\.(\w+)\{([^}]*)\}", svg[svg.find("<style"):svg.find("</style>")] if "<style" in svg else ""))
    paths = []
    for pm in PATH_RE.finditer(svg):
        a = _attrs(pm.group(1))
        style = a.get("style")
        if style is None:
            style = classes.get(a.get("class", ""), "")
        paths.append((a.get("d", ""), _style(style)))
    body = PATH_RE.sub("", svg[m.end():])
    body = re.sub(r"<style>.*?</style>|<!--.*?-->|</svg>|\s", "", body, flags=re.S)
    if body:
        raise ValueError(f"unexpected content: {body[:80]}")
    return _attrs(m.group(1)), paths


def optimise(svg):
    attrs, paths = parse(svg)
    merged = []  # consecutive stroke-only paths with one style become one path
    for d, style in paths:
        d = _compact_d(d)
        fill_none = "fill:none" in style.split(";")
        if merged and fill_none and merged[-1][1] == style and merged[-1][2]:
            merged[-1][0] += d
        else:
            merged.append([d, style, fill_none])
    names = {}
    for _, style, _ in merged:
        names.setdefault(style, f"s{len(names)}")
    css = "".join(f".{n}{{{s}}}" for s, n in names.items())
    head = " ".join(f"{k}='{attrs[k]}'" for k in ("width", "height", "viewBox") if k in attrs)
    out = [f"<svg xmlns='http://www.w3.org/2000/svg' {head}><style>{css}</style>"]
    out += [f"<path class='{names[s]}' d='{d}'/>" for d, s, _ in merged]
    out.append("</svg>")
    return "".join(out)


def _expanded(paths):
    """Paths with merged stroke-only runs split back into single subpaths, as token lists."""
    out = []
    for d, style in paths:
        toks = _tokens(d)
        if "fill:none" in style.split(";"):
            sub = []
            for t in toks:
                if t[0] in ("M", "m") and sub:
                    out.append((tuple(sub), style))
                    sub = []
                sub.append(t)
            if sub:
                out.append((tuple(sub), style))
        else:
            out.append((tuple(toks), style))
    return out


def verify(original, optimised):
    """None if `optimised` draws exactly what `original` does, else what differs."""
    a_attrs, a = parse(original)
    b_attrs, b = parse(optimised)
    for k in ("width", "height", "viewBox"):
        if a_attrs.get(k) != b_attrs.get(k):
            return f"{k} differs"
    ea, eb = _expanded(a), _expanded(b)
    if len(ea) != len(eb):
        return f"{len(ea)} vs {len(eb)} subpaths"
    for i, (x, y) in enumerate(zip(ea, eb)):
        if x != y:
            return f"subpath {i} differs"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--raw", type=Path, default=Path(__file__).resolve().parent.parent / "build_data" / "structures_raw",
                    help="where the unoptimised originals are kept (copied there on first run)")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    a.raw.mkdir(parents=True, exist_ok=True)
    before = after = bad = 0
    for f in sorted(a.folder.glob("*.svg")):
        raw = a.raw / f.name
        text = f.read_text()
        if "<!-- END OF HEADER -->" in text:  # an RDKit original: keep it, then optimise from it
            shutil.copy2(f, raw)
        if not raw.exists():
            print(f"{f.name}: no original in {a.raw}", file=sys.stderr)
            bad += 1
            continue
        orig = raw.read_text()
        new = text if a.check else optimise(orig)
        problem = verify(orig, new)
        if problem:
            print(f"{f.name}: {problem}", file=sys.stderr)
            bad += 1
            continue
        if not a.check:
            f.write_text(new)
        before += len(orig)
        after += len(new)
    print(f"{before / 1e6:.1f} MB -> {after / 1e6:.1f} MB, {bad} problem(s)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
