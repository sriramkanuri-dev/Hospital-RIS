"""Apply the promotion rule fixed in advance (prompts/candidate_training.md, 2026-12-20 10:07 IST)
to dev/comparison.json. Rule: max ICU AoI < 500 ms (every seed), MAC final failures <= 1.1 x heuristic,
hospital PDR and ICU PDR >= heuristic (means over seeds 71001-71003)."""
import json, sys, pathlib
V = pathlib.Path(sys.argv[1]); c = json.load(open(V / "dev/comparison.json"))["arms"]
h = c["heuristic"]["mean"]; out = {"rule": __doc__.split("\n", 1)[1].strip(), "heuristic": h, "candidates": {}}
for arm in ('frozen', 'hybrid7', 'frozen-reset', 'geo-stable', 'geo-balanced', 'geo-sinr', 'ris-head'):
    m = c[arm]["mean"]; worst_icu = max(r["max_icu_peak_aoi_ms"] for r in c[arm]["runs"])
    checks = {"max_icu_aoi_below_500ms": worst_icu < 500,
              "mac_final_failures_within_110pct": m["mac_final_failures"] <= 1.1 * h["mac_final_failures"],
              "hospital_pdr_not_below_heuristic": m["hospital_pdr"] >= h["hospital_pdr"],
              "icu_pdr_not_below_heuristic": m["icu_pdr"] >= h["icu_pdr"]}
    out["candidates"][arm] = {"worst_seed_max_icu_aoi_ms": worst_icu, "mean": m, "checks": checks, "promoted": all(checks.values())}
    print(f"{arm:14s} promoted={all(checks.values())} ICUmax={worst_icu:.0f} ms macfail={m['mac_final_failures']:.0f} (limit {1.1*h['mac_final_failures']:.1f})", checks)
json.dump(out, open(V / "gate.json", "w"), indent=2)
