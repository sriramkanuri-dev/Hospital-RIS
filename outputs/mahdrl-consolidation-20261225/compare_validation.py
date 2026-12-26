"""Compare two final-validation JSON files field by field.

Usage: compare_validation.py REFERENCE CANDIDATE [--json OUT]
Rounded fields (as stored) must match exactly; unrounded float fields
(p-values, ledger residuals, unserved energy) are compared with the documented
tolerance: |a-b| <= 1e-9 * max(1, |a|, |b|) for p-values and <= 1e-12 J absolute
for energy residuals. Controller key 'mahdrl-ddm-v4' is treated as 'mahdrl-ddm'.
"""
import json
import math
import sys

UNROUNDED = {"p_value", "p_holm", "max_ledger_residual_j", "total_unserved_j"}
SKIP = {"elapsed_s", "eval_seeds"}


def norm(k):
    return k.replace("mahdrl-ddm-v4", "mahdrl-ddm")


def walk(a, b, path, out):
    if isinstance(a, dict):
        a2 = {norm(k): v for k, v in a.items()}
        b2 = {norm(k): v for k, v in b.items()}
        for k in sorted(set(a2) | set(b2)):
            if k in SKIP:
                continue
            if k not in a2 or k not in b2:
                out.append({"path": path + [k], "status": "missing", "ref": a2.get(k), "cand": b2.get(k)})
                continue
            walk(a2[k], b2[k], path + [k], out)
        return
    leaf = path[-1]
    if isinstance(a, float) or isinstance(b, float):
        if leaf in ("max_ledger_residual_j", "total_unserved_j"):
            ok = abs(a - b) <= 1e-12
            tol = "abs<=1e-12 J"
        elif leaf in UNROUNDED:
            ok = abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
            tol = "rel<=1e-9"
        else:
            ok = a == b
            tol = "exact (stored rounding)"
        out.append({"path": path, "status": "ok" if ok else "DIFF", "ref": a, "cand": b, "abs_diff": abs(a - b), "tolerance": tol})
    else:
        out.append({"path": path, "status": "ok" if a == b else "DIFF", "ref": a, "cand": b, "tolerance": "exact"})


ref = json.load(open(sys.argv[1]))
cand = json.load(open(sys.argv[2]))
rows = []
walk(ref, cand, [], rows)
bad = [r for r in rows if r["status"] != "ok"]
exact = sum(1 for r in rows if r["status"] == "ok" and r.get("abs_diff", 0) == 0)
summary = {"reference": sys.argv[1], "candidate": sys.argv[2], "fields_compared": len(rows),
           "fields_ok": len(rows) - len(bad), "fields_bitwise_identical": exact,
           "max_abs_diff_unrounded": max([r.get("abs_diff", 0) for r in rows if r["path"][-1] in UNROUNDED] or [0]),
           "differences": bad}
print(json.dumps({k: v for k, v in summary.items() if k != "differences"}, indent=2))
for r in bad[:40]:
    print("DIFF", "/".join(map(str, r["path"])), r["ref"], r["cand"])
if "--json" in sys.argv:
    json.dump(summary, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=2, default=str)
sys.exit(1 if bad else 0)
