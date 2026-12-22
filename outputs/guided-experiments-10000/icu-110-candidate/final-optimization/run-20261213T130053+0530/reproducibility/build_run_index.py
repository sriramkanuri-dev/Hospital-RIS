#!/usr/bin/env python3
"""Index every artifact in this final-acceptance run without changing evidence."""
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parents[1]
FILES=sorted(p for p in ROOT.rglob("*") if p.is_file() and p.name not in {"FILE_INDEX.md","FILE_INDEX.json"})
items=[]
for p in FILES:
    rel=p.relative_to(ROOT).as_posix()
    first=rel.split("/",1)[0]
    descriptions={
      "baseline":"Frozen selected configuration and prior matched baseline evidence.",
      "controller-comparisons":"Raw persistent ns-3 controller outputs, packet traces, patient traces and logs.",
      "corrections":"Targeted correction experiment and before/after source behavior evidence.",
      "energy-validation":"Normal-operation RF energy ledger and separation from outage operation.",
      "graphs":"Measured-data PNG figures; generated at 300 DPI.",
      "ns3-validation":"Persistent full-scale ns-3 results, continuous tick trace, live snapshot and interim battery series.",
      "patient-diagnostics":"ICU packet-loss and per-patient diagnostic reconstructions.",
      "preservation-audit":"Before/after checkpoint and configuration SHA-256 preservation records.",
      "regression-tests":"Captured test and verification outputs.",
      "reproducibility":"Commands and scripts that regenerate summaries, plots and run indexing.",
      "statistics":"Per-run CSV, seed-cluster statistics and held-out matrix state.",
      "website-validation":"Isolated web API/control result and headless browser screenshots.",
    }
    desc=descriptions.get(first,"Run-level acceptance report or metadata.")
    if p.suffix==".png": desc += " Image evidence; PNG only."
    if p.name.endswith(".log"): desc += " Execution log."
    items.append({"path":str(p.resolve()),"relative_path":rel,"size_bytes":p.stat().st_size,"description":desc})
payload={"run_id":ROOT.name,"decision":"INCOMPLETE OR FAIL — IEEE DOCX NOT CREATED","artifacts":items}
(ROOT/"FILE_INDEX.json").write_text(json.dumps(payload,indent=2)+"\n")
lines=[f"# File index — {ROOT.name}","", "Every listed path was checked to exist when this index was generated. Evidence is separated by folder; the long-run ns-3 outage simulation is still active and its result is not final.","", f"**Absolute run directory:** `{ROOT.resolve()}`", "", "## Reproduction commands", "", "```bash", f"cd {ROOT.parents[4]}", f".venv/bin/python {ROOT.relative_to(ROOT.parents[4])}/reproducibility/summarize_heldout.py", f".venv/bin/python {ROOT.relative_to(ROOT.parents[4])}/reproducibility/plot_six_hour_progress.py", f"tmux attach -t ris-sixhour-95101", "```", "", "## Artifacts", "", "| Relative path | Bytes | Description |", "|---|---:|---|"]
for x in items: lines.append(f"| `{x['relative_path']}` | {x['size_bytes']} | {x['description']} |")
(ROOT/"FILE_INDEX.md").write_text("\n".join(lines)+"\n")
print(f"indexed {len(items)} files")
