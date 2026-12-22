"""Isolated 10,000-episode MAHDRL training package.

The package lives beside the research repository, not inside it, so the
historical code, configurations and artifacts stay untouched.  It imports the
shared hospital simulator from ``wardrl.hospital`` and adds only the pieces a
long CPU run needs: a bounded geometry prior, independent validation seeds,
explicit episode accounting and operational recovery.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

__version__ = "1.0.0"

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROJECT = Path(os.environ.get("HOSPITAL_PROJECT", "/home/ideapad/Documents/CNNP/PROJECT"))


def project_root() -> Path:
    """Return the research repository root used for simulator imports."""
    root = Path(os.environ.get("HOSPITAL_PROJECT", DEFAULT_PROJECT)).resolve()
    if not (root / "wardrl" / "hospital" / "sim.py").is_file():
        raise RuntimeError(f"HOSPITAL_PROJECT does not contain wardrl/hospital: {root}")
    return root


def bootstrap() -> Path:
    """Make ``wardrl`` importable and return the repository root."""
    root = project_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return root


def output_directory(override: str | Path | None = None) -> Path:
    """Resolve the experiment output directory, never inside the package."""
    if override is not None:
        return Path(override).expanduser().resolve()
    return project_root() / "outputs" / "guided-experiments-10000"
