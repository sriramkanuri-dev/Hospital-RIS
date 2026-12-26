"""Re-run the frozen final validation protocol unchanged, writing only into a new folder.

Imports outputs/mahdrl-final-gap0093-20261225/run_final_100801.py as-is (no edits) and
redirects its single output path. Used before and after consolidation for equivalence.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "outputs/mahdrl-final-gap0093-20261225"
sys.path.insert(0, str(FROZEN))
import run_final_100801 as frozen  # noqa: E402

if __name__ == "__main__":
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    assert out != FROZEN.resolve(), "refusing to write into the frozen evidence folder"
    frozen.OUT = out
    frozen.main()
