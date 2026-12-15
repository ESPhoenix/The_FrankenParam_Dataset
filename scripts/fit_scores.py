#!/usr/bin/env python3
"""Average torsion-fitting score of every parameter set, read from its drFrankenstein report.

For every fitted torsion the report gives the final torsion score, the final total score and their
mean ("Mean Score: X (tol T)"), and colours the torsion by that mean against the run's tolerance
(drFrankenstein Protocol_8_Reporter/Reporting_Monster.py, _score_border_color):

    green  mean < tol        orange  mean < 2 tol        red  otherwise

The parameter set's score is the mean of its torsions' mean scores, i.e. the mean of all its final
torsion and total scores, and is graded with the same rule and the run's own tolerance. Each
torsion's reported mean is checked against (torsion + total) / 2; mismatches are reported, not used.

  python fit_scores.py --collected ~/FrankenParam_web      # -> build_data/fit_scores.json
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FIELD = r"<strong>{}:</strong>\s*([^<]*)"


def grade(score, tol):
    """drFrankenstein's colour rule for a mean fit score."""
    if score is None or tol is None:
        return None
    return "good" if score < tol else ("fair" if score < 2 * tol else "poor")


def _num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def parse_report(text):
    """[{atoms, types, torsion, total, mean, tol}] for each torsion panel in a report."""
    out = []
    # one "Torsion Information" panel per fitted torsion
    for block in text.split("<h3>Torsion Information</h3>")[1:]:
        block = block[:4000]
        get = lambda name: (m.group(1).strip() if (m := re.search(FIELD.format(name), block)) else None)  # noqa: E731
        mean_field = get("Mean Score") or ""
        m = re.match(r"([-\d.eE+]+)\s*\(tol\s*([-\d.eE+]+)\)", mean_field)
        out.append({
            "atoms": html.unescape(get("Atoms") or ""), "types": html.unescape(get("Types") or ""),
            "torsion": _num(get("Final Torsion Score")), "total": _num(get("Final Total Score")),
            "mean": _num(m.group(1)) if m else None, "tol": _num(m.group(2)) if m else None,
        })
    return out


def score_run(report: Path):
    if not report.exists():
        return {"status": "no report"}
    tors = parse_report(report.read_text(errors="replace"))
    if not tors:
        return {"status": "no torsion scores in report"}
    used, problems = [], []
    for t in tors:
        if None in (t["torsion"], t["total"], t["mean"], t["tol"]):
            problems.append(f"{t['atoms'] or '?'}: score missing")
        elif abs((t["torsion"] + t["total"]) / 2 - t["mean"]) > 0.0015:  # report rounds to 3 dp
            problems.append(f"{t['atoms']}: mean {t['mean']} != ({t['torsion']} + {t['total']}) / 2")
        else:
            used.append(t)
    if not used:
        return {"status": "no usable torsion scores", "problems": problems}
    tols = {t["tol"] for t in used}
    if len(tols) > 1:
        return {"status": f"several tolerances in one report: {sorted(tols)}", "problems": problems}
    tol = tols.pop()
    score = sum(t["mean"] for t in used) / len(used)
    grades = [grade(t["mean"], tol) for t in used]
    return {
        "status": "ok", "score": round(score, 3), "tol": tol, "grade": grade(score, tol),
        "nTorsions": len(used), "nGood": grades.count("good"), "nFair": grades.count("fair"),
        "nPoor": grades.count("poor"), "problems": problems,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--collected", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "build_data" / "fit_scores.json")
    a = ap.parse_args()
    runs = json.loads((a.collected / "index.json").read_text())
    res = {r["path"]: score_run(a.collected / r["path"] / "report" / "index.html") for r in runs}
    a.out.write_text(json.dumps(res, indent=1))
    ok = [v for v in res.values() if v["status"] == "ok"]
    st = {}
    for v in res.values():
        st[v["status"]] = st.get(v["status"], 0) + 1
    g = {k: sum(v["grade"] == k for v in ok) for k in ("good", "fair", "poor")}
    print(f"{len(res)} runs {st}; graded {g}; "
          f"{sum(bool(v.get('problems')) for v in res.values())} with skipped torsions -> {a.out}")


if __name__ == "__main__":
    main()
