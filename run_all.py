"""Single entry point: raw data -> extraction -> validation -> models -> report."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from audit.explore import write_missingness_report  # noqa: E402


def step(name: str) -> None:
    """Print a visible step header."""
    print(f"\n=== {name} ===", flush=True)


def main() -> int:
    """Run every pipeline step in order; stop at the first failure."""
    step("1. Download eICU-CRD Demo (checksum-verified)")
    if subprocess.run([sys.executable, str(ROOT / "scripts" / "download_data.py")]).returncode:
        return 1

    step("2. Candidate feature missingness (pre-cohort)")
    print(write_missingness_report().to_string(index=False))

    # Later checkpoints add: extraction, validation (pytest), models, evaluation, report.
    return 0


if __name__ == "__main__":
    sys.exit(main())
